// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
//
// JieLi USB bridge for an RP2350-PiZero. PC <-> native-USB CDC serial; board is the USB host to the JieLi chip
// (AC6956A / BR23) over PIO-USB on GP21 (D+) / GP20 (D-). Sends JieLi's USB_KEY, feeds the chip SOF pulses to lock its
// PLL, enumerates it as USB mass-storage, and relays raw SCSI from the PC. The PC runs jl-uboot-tool over the serial.
//
// Serial protocol (little-endian):
//   'P'                    -> 'J','L','B','2' (ping)
//   'K'                    -> restart host, USB_KEY until the ROM acks, SOF-calibrate, start host (power the module during this). 1 byte 0.
//   'A' secs[1]            -> arm: USB_KEY until the ROM acks, for up to secs seconds, then calibrate and start the host. The
//                             host starts only after an ack, so it can be armed again without a reboot. 1 byte 0 at once.
//   'a'                    -> state[1] of 'A' (0 idle, 1 sending the key, 2 acked and host started, 3 gave up), acks[1]
//   'x'                    -> stop 'A'. 1 byte 0.
//   'r'                    -> reboot the bridge (the host starts only once per boot). 1 byte 0 first.
//   'k'                    -> blast USB_KEY only, release lines. 1 byte 0.
//   'H'                    -> start host (no key). 1 byte 0.
//   'D'                    -> 10 diag bytes: host_started, gen_addr, vid_lo,vid_hi, pid_lo,pid_hi, class, msc_addr, mounts, connected
//   'M'                    -> MSC mounted? 1 byte (0 none else addr)
//   'S' cdb[16] dir len[4] -> SCSI (dir 0/1/2; dir2 -> len bytes follow). Reply status[1] rlen[4] (+ rlen bytes if dir1)
//   'G' / 'g'              -> dump / clear the debug log
//   'U' baud[4]            -> be the module's UART peer: GP20 = our TX, GP21 = our RX (again: change the rate). 1 byte 0.
//                             Changes on GP21 are recorded all the while ('X' reads them: (us << 2) | (level << 1))
//   'T' len[2] data        -> send. 1 byte 0 when it has all left.
//   'R'                    -> len[2] + the bytes received since the last 'R'
//   'u'                    -> UART off, both lines released. 1 byte 0.
//   'B'                    -> reboot to BOOTSEL
#include <string.h>
#include <stdarg.h>
#include <stdio.h>
#include "pico/stdlib.h"
#include "pico/multicore.h"
#include "pico/bootrom.h"
#include "hardware/gpio.h"
#include "hardware/clocks.h"
#include "hardware/pio.h"
#include "hardware/uart.h"
#include "hardware/irq.h"
#include "hardware/watchdog.h"
#include "hardware/structs/sysinfo.h"
#include "hardware/structs/m33.h"
#include "hardware/structs/pads_bank0.h"
#include "pio_usb.h"
#include "tusb.h"
#include "host/hcd.h"

#define PIN_LOW     20          // the lower of the two lines' pins, for the recorders (GP20 = D-, GP21 = D+)
#define PIO_PIN_DP  21          // USBDP = the PTA13 pad = GP21 (datasheet: the only line with a 1.5k pull-up)
#define PIO_PINOUT  PIO_USB_PINOUT_DMDP   // D- = GP20
#define USB_KEY     0x16EFu
#define KEY_MS      500u
#define SOF_COUNT   3000u
#define SCSI_BUFSZ  4096u

// ---- debug log ring (first 16 KB) ----
static char dbg_buf[16384];
static volatile uint32_t dbg_len;
int jlb_dbg_printf(const char *fmt, ...) {
    if (dbg_len >= sizeof(dbg_buf)) return 0;
    char tmp[160]; va_list ap; va_start(ap, fmt);
    int n = vsnprintf(tmp, sizeof(tmp), fmt, ap); va_end(ap);
    if (n < 0) return 0;
    if (n > (int)sizeof(tmp)) n = sizeof(tmp);
    for (int i = 0; i < n && dbg_len < sizeof(dbg_buf); i++) dbg_buf[dbg_len++] = tmp[i];
    return n;
}

// ---- cross-core state ----
static volatile uint8_t  g_pio_dp = PIO_PIN_DP;
static volatile uint8_t  g_pio_pinout = PIO_PINOUT;
static volatile uint8_t  g_cmd;            // one-shot: 'K','k','H' from core0, cleared by core1
static volatile bool     g_host_started;
static volatile uint8_t  g_arm_secs, g_arm_state, g_arm_acks;     // 'A'
static volatile bool     g_arm_stop;
enum { ARM_IDLE = 0, ARM_KEYING, ARM_UP, ARM_GAVE_UP };
static volatile uint8_t  g_dev_addr, g_gen_addr, g_class, g_mounts, g_connected;
static volatile uint16_t g_vid, g_pid;

// SCSI mailbox
enum { MB_IDLE = 0, MB_REQ, MB_BUSY, MB_DONE };
static volatile uint8_t  mb_state, mb_dir, mb_status;
static volatile uint8_t  mb_cdb[16];
static volatile uint32_t mb_len, mb_rlen;
static uint8_t           mb_buf[SCSI_BUFSZ];

// ================= core1: host =================

#define KEY_CLK  21   // module TX line (PTA13 on the radio): the line the working radio-side key clocked on
#define KEY_DAT  20
static void blast_usb_key(void) {
    gpio_init(KEY_CLK); gpio_set_dir(KEY_CLK, GPIO_OUT);
    gpio_init(KEY_DAT); gpio_set_dir(KEY_DAT, GPIO_OUT);
    gpio_put(KEY_CLK, 1); gpio_put(KEY_DAT, 1);
    absolute_time_t end = make_timeout_time_ms(KEY_MS);
    while (!time_reached(end)) {
        for (int i = 15; i >= 0; i--) {
            gpio_put(KEY_DAT, (USB_KEY >> i) & 1);
            gpio_put(KEY_CLK, 0); busy_wait_us(10);
            gpio_put(KEY_CLK, 1); busy_wait_us(10);
        }
    }
    gpio_set_dir(KEY_CLK, GPIO_IN); gpio_set_pulls(KEY_CLK, false, false);
    gpio_set_dir(KEY_DAT, GPIO_IN); gpio_set_pulls(KEY_DAT, false, false);
}

// After the key the ROM pulls D+ up and times the falling edges on D+ (normally SOFs, exactly 1 ms apart) to calibrate
// its PLL; when done it lets D+ fall, brings up its USB controller and re-attaches (kagaimiq/jielie isp/usb). Emulate
// SOFs: a ~2 us low pulse on D+ (GP21) every 1.000 ms, D- (GP20) held low, until D+ stays low after a pulse.
static volatile uint32_t g_sof_n;   // pulses sent before D+ came down (0 = timed out)
static void fake_sofs(void) {
    gpio_init(KEY_DAT); gpio_set_dir(KEY_DAT, GPIO_OUT); gpio_put(KEY_DAT, 0);          // D- low
    gpio_init(KEY_CLK); gpio_set_dir(KEY_CLK, GPIO_IN); gpio_set_pulls(KEY_CLK, false, false);
    g_sof_n = 0;
    uint64_t t = time_us_64() + 1000;
    for (uint32_t i = 1; i <= SOF_COUNT; i++) {
        while (time_us_64() < t) tight_loop_contents();
        t += 1000;
        gpio_put(KEY_CLK, 0); gpio_set_dir(KEY_CLK, GPIO_OUT);                             // falling edge on D+
        busy_wait_us(2);
        gpio_set_dir(KEY_CLK, GPIO_IN);                                                    // release: 1.5k pulls it up
        busy_wait_us(20);
        if (i > 20 && !gpio_get(KEY_CLK)) { g_sof_n = i; jlb_dbg_printf("sof: D+ down after %u\n", i); break; }
    }
    if (!g_sof_n) jlb_dbg_printf("sof: D+ never came down (%u pulses)\n", SOF_COUNT);
    gpio_set_dir(KEY_DAT, GPIO_IN); gpio_set_pulls(KEY_DAT, false, false);
}

// ---- the key done properly: stop at the ROM's acknowledge ----
// The ROM acks by pulling both lines low for 1-2 ms, then pulls D+ up and times falling edges on it. A key still running
// at that point (50 kHz) is measured in place of the 1 ms SOFs and the USB clock comes out wrong, so the key must stop
// at the ack. Sensing: after each rising clock edge, let go of the clock for 250 ns and sample. The line's capacitance
// holds it high against the chip's 15k pull-down, but not against the ack's active low.
static volatile bool g_ack;        // set at the ack: core0 starts its capture here
static bool wait_level(uint pin, bool level, uint32_t max_us) {      // stable for 20 us
    uint64_t end = time_us_64() + max_us;
    while (time_us_64() < end) {
        if (gpio_get(pin) == level) { busy_wait_us(20); if (gpio_get(pin) == level) return true; }
    }
    return false;
}
static void lines_release(void) {
    gpio_set_dir(KEY_CLK, GPIO_IN); gpio_set_pulls(KEY_CLK, false, false);
    gpio_set_dir(KEY_DAT, GPIO_IN); gpio_set_pulls(KEY_DAT, false, false);
}
static bool key_until_ack(uint32_t max_ms) {
    gpio_init(KEY_CLK); gpio_init(KEY_DAT);
    gpio_put(KEY_CLK, 1); gpio_put(KEY_DAT, 1);
    gpio_set_dir(KEY_CLK, GPIO_OUT); gpio_set_dir(KEY_DAT, GPIO_OUT);
    uint64_t t0 = time_us_64(), end = t0 + max_ms * 1000ull;
    uint32_t highs = 0, lows = 0, tries = 0;
    while (time_us_64() < end && !g_arm_stop) {
        for (int i = 15; i >= 0; i--) {
            gpio_put(KEY_DAT, (USB_KEY >> i) & 1);
            gpio_put(KEY_CLK, 0); busy_wait_us(10);
            gpio_put(KEY_CLK, 1); busy_wait_us(5);
            gpio_set_dir(KEY_CLK, GPIO_IN);
            busy_wait_at_least_cycles(30);
            bool hi = gpio_get(KEY_CLK);
            gpio_set_dir(KEY_CLK, GPIO_OUT);
            busy_wait_us(4);
            if (hi) { if (highs < 1000) highs++; lows = 0; } else lows++;
            if (highs >= 8 && lows >= 3) {                           // held low for 60 us, on a line that held high before
                lines_release();
                uint32_t at = (uint32_t)(time_us_64() - t0); tries++;
                if (wait_level(KEY_CLK, true, 10000)) {              // D+ pull-up: the ROM is waiting for SOFs
                    g_ack = true;
                    jlb_dbg_printf("ack: at %u us, D+ up %u us later (try %u)\n", at,
                                   (uint32_t)(time_us_64() - t0) - at, tries);
                    return true;
                }
                highs = lows = 0;                                    // not an ack: carry on with the key
                gpio_put(KEY_CLK, 1); gpio_put(KEY_DAT, 1);
                gpio_set_dir(KEY_CLK, GPIO_OUT); gpio_set_dir(KEY_DAT, GPIO_OUT);
            }
        }
    }
    lines_release();
    jlb_dbg_printf("ack: none in %u ms (false starts %u, last run highs=%u lows=%u)\n", max_ms, tries, highs, lows);
    g_ack = true;
    return false;
}

// 1 ms pulses on D+ while the ROM holds it up. A drop within ~100 pulses = calibrated; a drop after ~0.9 s = the ROM gave
// up on this try, and it tries again, so go again with a wider pulse.
static bool calibrate(void) {
    static const uint8_t width[3] = { 2, 5, 20 };
    for (int a = 0; a < 3; a++) {
        if (!wait_level(KEY_CLK, true, 1500000)) { jlb_dbg_printf("cal %d: D+ not up\n", a); return false; }
        gpio_put(KEY_DAT, 0); gpio_set_dir(KEY_DAT, GPIO_OUT);                       // D- low
        gpio_put(KEY_CLK, 0);
        uint64_t t0 = time_us_64(), t = t0 + 1000;
        uint32_t n = 0; bool down = false;
        while (n < 3000) {
            while (time_us_64() < t) {
                if (!gpio_get(KEY_CLK)) { busy_wait_us(20); if (!gpio_get(KEY_CLK)) { down = true; break; } }
            }
            if (down) break;
            t += 1000;
            gpio_set_dir(KEY_CLK, GPIO_OUT); busy_wait_us(width[a]); gpio_set_dir(KEY_CLK, GPIO_IN);
            busy_wait_us(5); n++;
        }
        uint32_t us = (uint32_t)(time_us_64() - t0);
        gpio_set_dir(KEY_DAT, GPIO_IN);
        jlb_dbg_printf("cal %d: width %u us, %u pulses, D+ %s after %u us\n", a, width[a], n, down ? "down" : "still up", us);
        if (!down) return false;
        if (n <= 100) {
            uint64_t t1 = time_us_64();
            bool up = wait_level(KEY_CLK, true, 1000000);
            jlb_dbg_printf("cal: re-attach %s after %u us\n", up ? "seen" : "NOT seen", (uint32_t)(time_us_64() - t1));
            return up;
        }
    }
    return false;
}

// 'A': nobody switches the chip's supply for us, so keep the key going until it restarts, however that comes about. An
// ack that doesn't lead to a calibrated re-attach goes back to the key. True: start the host.
static bool arm(uint32_t secs) {
    uint64_t end = time_us_64() + secs * 1000000ull;
    g_arm_acks = 0; g_arm_state = ARM_KEYING;
    while (!g_arm_stop) {
        uint64_t now = time_us_64();
        if (now >= end) break;
        if (!key_until_ack((uint32_t)((end - now + 999) / 1000))) break;
        if (g_arm_acks < 255) g_arm_acks++;
        if (calibrate()) return true;
        lines_release();
    }
    lines_release(); g_arm_state = ARM_GAVE_UP;
    return false;
}

// Bus capture during enumeration (core0): every change on GP20/GP21 with a 120 MHz cycle-count timestamp.
#define CAP_MAX 60000u
static uint32_t cap_buf[CAP_MAX];          // (cycles & 0x3FFFFFFF) << 2 | gp21 << 1 | gp20
static volatile uint32_t cap_n;
static void capture_bus(uint32_t ms) {
    m33_hw->demcr |= M33_DEMCR_TRCENA_BITS;
    m33_hw->dwt_ctrl |= M33_DWT_CTRL_CYCCNTENA_BITS;
    uint32_t mask = (1u << 20) | (1u << 21), last = 0xFFFFFFFF, n = 0;
    uint32_t c0 = m33_hw->dwt_cyccnt, limit = ms * 120000u;
    while (n < CAP_MAX) {
        uint32_t v = sio_hw->gpio_in & mask;
        uint32_t c = m33_hw->dwt_cyccnt - c0;
        if (c > limit) break;
        if (v != last) { cap_buf[n++] = ((c & 0x3FFFFFFFu) << 2) | ((v >> 20) & 3u); last = v; }
    }
    cap_n = n;
}


// ---- real full-speed SOF packets on PIO2: D+ = GP21, D- = GP20 (the ROM's calibration orientation) ----
// One PIO instruction "out pins, 2" at 12 MHz: each 2-bit symbol is (D+<<1)|D- on GP20..21 -> bit0 = GP20 = D-,
// bit1 = GP21 = D+. J = D+ high = 0b10, K = 0b01, SE0 = 0b00.
#define SYM_J 2u
#define SYM_K 1u
#define SYM_0 0u
static uint32_t sof_words[8];
static int sof_build(uint16_t frame) {
    uint8_t bits[64]; int nb = 0;
    for (int i = 0; i < 8; i++) bits[nb++] = (0x80 >> i) & 1 ? 1 : 0;           // SYNC 00000001 (LSB first of 0x80)
    for (int i = 0; i < 8; i++) bits[nb++] = (0xA5 >> i) & 1;                   // PID SOF
    uint8_t crc = 0x1F;
    for (int i = 0; i < 11; i++) {
        uint8_t b = (frame >> i) & 1; bits[nb++] = b;
        uint8_t fb = ((crc >> 4) & 1) ^ b;
        crc = (uint8_t)((crc << 1) & 0x1F); if (fb) crc ^= 0x05;
    }
    crc = (uint8_t)(~crc & 0x1F);
    for (int i = 4; i >= 0; i--) bits[nb++] = (crc >> i) & 1;                   // CRC5, MSb first
    uint8_t sym[96]; int ns = 0; uint8_t lvl = SYM_J; int ones = 0;
    for (int i = 0; i < nb; i++) {
        if (bits[i] == 0) { lvl = (lvl == SYM_J) ? SYM_K : SYM_J; ones = 0; }
        else if (++ones == 6) { sym[ns++] = lvl; lvl = (lvl == SYM_J) ? SYM_K : SYM_J; ones = 0; continue; }
        sym[ns++] = lvl;
    }
    sym[ns++] = SYM_0; sym[ns++] = SYM_0; sym[ns++] = SYM_J;                    // EOP
    int nw = (ns + 15) / 16;
    for (int w = 0; w < nw; w++) {
        uint32_t v = 0;
        for (int k = 0; k < 16; k++) { int i = w * 16 + k; v |= (uint32_t)(i < ns ? sym[i] : SYM_J) << (2 * k); }
        sof_words[w] = v;
    }
    return nw;
}

static volatile uint32_t g_rsof_n;
static void real_sofs(uint32_t max) {
    static const uint16_t ins[] = { 0x6002 };                                    // out pins, 2
    static const pio_program_t prog = { .instructions = ins, .length = 1, .origin = -1 };
    PIO pio = pio2;
    uint off = pio_add_program(pio, &prog);
    uint sm = pio_claim_unused_sm(pio, true);
    pio_sm_config c = pio_get_default_sm_config();
    sm_config_set_wrap(&c, off, off);
    sm_config_set_out_pins(&c, 20, 2);
    sm_config_set_out_shift(&c, true, true, 32);
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);
    sm_config_set_clkdiv(&c, (float)clock_get_hz(clk_sys) / 12000000.0f);
    pio_gpio_init(pio, 20); pio_gpio_init(pio, 21);
    gpio_set_pulls(20, false, false); gpio_set_pulls(21, false, false);
    pio_sm_init(pio, sm, off, &c);
    pio_sm_set_pins_with_mask(pio, sm, (uint32_t)SYM_J << 20, 3u << 20);
    pio_sm_set_pindirs_with_mask(pio, sm, 0, 3u << 20);                          // released between packets
    pio_sm_set_enabled(pio, sm, true);
    g_rsof_n = 0;
    uint64_t t = time_us_64() + 1000;
    uint16_t frame = 0;
    for (uint32_t i = 1; i <= max; i++) {
        int nw = sof_build(frame); frame = (frame + 1) & 0x7FF;
        while (time_us_64() < t) tight_loop_contents();
        t += 1000;
        pio_sm_set_pins_with_mask(pio, sm, (uint32_t)SYM_J << 20, 3u << 20);
        pio_sm_set_pindirs_with_mask(pio, sm, 3u << 20, 3u << 20);              // drive
        for (int w = 0; w < nw; w++) pio_sm_put_blocking(pio, sm, sof_words[w]);
        while (!pio_sm_is_tx_fifo_empty(pio, sm)) tight_loop_contents();
        busy_wait_us(3);                                                         // last word out (16 symbols = 1.3 us)
        pio_sm_set_pindirs_with_mask(pio, sm, 0, 3u << 20);                      // release: chip pull-up holds J
        busy_wait_us(50);
        if (i > 20 && !gpio_get(21)) { g_rsof_n = i; jlb_dbg_printf("rsof: D+ down after %u\n", i); break; }
    }
    if (!g_rsof_n) jlb_dbg_printf("rsof: D+ never came down (%u)\n", max);
    pio_sm_set_enabled(pio, sm, false);
    pio_sm_unclaim(pio, sm);
    pio_remove_program(pio, &prog, off);
    gpio_init(20); gpio_init(21);
}

// Edge recorder: after an optional key, log every change on D-/D+ (GP20/GP21) with a microsecond timestamp.
#define EDGE_MAX 4096u
static uint32_t edge_buf[EDGE_MAX];          // (t_us << 2) | (gp21 << 1) | gp20
static volatile uint32_t edge_n;
static void record_edges(uint32_t ms) {
    gpio_init(PIN_LOW);     gpio_set_dir(PIN_LOW, GPIO_IN);     gpio_set_pulls(PIN_LOW, false, false);
    gpio_init(PIN_LOW + 1); gpio_set_dir(PIN_LOW + 1, GPIO_IN); gpio_set_pulls(PIN_LOW + 1, false, false);
    uint32_t mask = (1u << PIN_LOW) | (1u << (PIN_LOW + 1));
    uint32_t t0 = time_us_32(), last = 0xFFFFFFFF, n = 0;
    while ((time_us_32() - t0) < ms * 1000u && n < EDGE_MAX) {
        uint32_t v = sio_hw->gpio_in & mask;
        if (v != last) {
            uint32_t gp20 = (v >> PIN_LOW) & 1, gp21 = (v >> (PIN_LOW + 1)) & 1;
            edge_buf[n++] = ((time_us_32() - t0) << 2) | (gp21 << 1) | gp20;
            last = v;
        }
    }
    edge_n = n;
}

// ---- the module's UART peer ----
static volatile bool u_on;                   // core1 records while set
static uint8_t u_ring[8192];
static volatile uint32_t u_wr; static uint32_t u_rd;
static void u_irq(void) { while (uart_is_readable(uart1)) u_ring[u_wr++ % sizeof(u_ring)] = (uint8_t)uart_getc(uart1); }
static void u_record(void) {
    uint32_t t0 = time_us_32(), n = 0, last = 2;
    while (u_on && n < CAP_MAX) {
        uint32_t v = (sio_hw->gpio_in >> 21) & 1u;
        if (v != last) { cap_buf[n++] = ((time_us_32() - t0) << 2) | (v << 1); last = v; cap_n = n; }
    }
}
static void u_start(uint32_t baud) {
    if (!u_on) {
        u_wr = u_rd = 0; cap_n = 0;
        uart_init(uart1, baud);
        irq_set_exclusive_handler(UART1_IRQ, u_irq); irq_set_enabled(UART1_IRQ, true);
        uart_set_irq_enables(uart1, true, false);
        gpio_set_pulls(21, true, false); gpio_set_function(21, GPIO_FUNC_UART); gpio_set_function(20, GPIO_FUNC_UART);
        u_on = true; g_cmd = 'U';
    } else uart_set_baudrate(uart1, baud);
}
static void u_stop(void) {
    if (!u_on) return;
    u_on = false; irq_set_enabled(UART1_IRQ, false); uart_deinit(uart1);
    gpio_init(20); gpio_init(21); gpio_set_pulls(20, false, false); gpio_set_pulls(21, false, false);
}

static void host_up(void) {
    gpio_set_dir(PIN_LOW, GPIO_IN);     gpio_set_pulls(PIN_LOW, false, false);
    gpio_set_dir(PIN_LOW + 1, GPIO_IN); gpio_set_pulls(PIN_LOW + 1, false, false);
    sleep_ms(2);
    pio_usb_configuration_t pc = PIO_USB_DEFAULT_CONFIG;
    pc.pin_dp = g_pio_dp;
    pc.pinout = g_pio_pinout;
    jlb_dbg_printf("host pins: dp=%u pinout=%u\n", g_pio_dp, g_pio_pinout);
    tuh_configure(1, TUH_CFGID_RPI_PIO_USB_CONFIGURATION, &pc);
    tuh_init(1);
    g_host_started = true;
    jlb_dbg_printf("host up\n");
}

void tuh_mount_cb(uint8_t addr) {
    g_gen_addr = addr; g_mounts++;
    tusb_desc_device_t d;
    if (tuh_descriptor_get_device_sync(addr, &d, sizeof(d)) == XFER_RESULT_SUCCESS) {
        g_vid = d.idVendor; g_pid = d.idProduct; g_class = d.bDeviceClass;
    }
}
void tuh_umount_cb(uint8_t addr) { if (g_gen_addr == addr) g_gen_addr = 0; }
void tuh_msc_mount_cb(uint8_t addr)  { g_dev_addr = addr; }
void tuh_msc_umount_cb(uint8_t addr) { if (g_dev_addr == addr) g_dev_addr = 0; }

static volatile bool s_done, s_ok; static volatile uint32_t s_rlen;
static bool scsi_cb(uint8_t a, tuh_msc_complete_data_t const *cb) {
    (void)a; s_ok = (cb->csw->status == 0); s_rlen = cb->cbw->total_bytes;   // not less the residue: the loader may report all of it for data it did send
    if (cb->csw->status || cb->csw->data_residue) jlb_dbg_printf("scsi %02x%02x: status %u residue %u of %u\n", cb->cbw->command[0],
        cb->cbw->command[1], cb->csw->status, (unsigned)cb->csw->data_residue, (unsigned)cb->cbw->total_bytes);
    s_done = true; return true;
}
static void run_scsi(void) {
    // JieLi's UBOOT answers Test Unit Ready with "medium not present", so TinyUSB configures the interface but never
    // calls tuh_msc_mount_cb(): use the enumerated address (tuh_msc_scsi_command() only needs it configured)
    uint8_t addr = g_dev_addr ? g_dev_addr : g_gen_addr;
    if (!addr) { mb_status = 2; mb_rlen = 0; return; }
    msc_cbw_t cbw; memset(&cbw, 0, sizeof(cbw));
    cbw.signature = 0x43425355; cbw.tag = 0x4A4C4253; cbw.total_bytes = mb_len; cbw.lun = 0;
    cbw.dir = (mb_dir == 1) ? TUSB_DIR_IN_MASK : 0; cbw.cmd_len = 16;
    memcpy(cbw.command, (const void *)mb_cdb, 16);
    s_done = false; s_ok = false; s_rlen = 0;
    static uint8_t fill;                          // a new filler each command: bytes that never arrived differ between reads
    if (mb_dir == 1) memset(mb_buf, fill += 0x35, mb_len);
    void *data = (mb_len && mb_dir) ? mb_buf : NULL;
    if (!tuh_msc_scsi_command(addr, &cbw, data, scsi_cb, 0)) { mb_status = 1; mb_rlen = 0; return; }
    absolute_time_t to = make_timeout_time_ms(5000);
    while (!s_done) {
        tuh_task_ext(0, false);
        if (time_reached(to)) { mb_status = 3; mb_rlen = 0; return; }
    }
    mb_status = s_ok ? 0 : 1; mb_rlen = (mb_dir == 1) ? s_rlen : 0;
}

static void core1_main(void) {
    sleep_ms(10);
    uint8_t last_conn = 0xFF;
    for (;;) {
        uint8_t c = g_cmd;
        if (c) {
            g_cmd = 0;
            if (c == 'K') {
                if (g_host_started) { tuh_deinit(1); g_host_started = false; }
                g_gen_addr = g_dev_addr = g_connected = 0; last_conn = 0xFF;
                g_pio_dp = PIO_PIN_DP; g_pio_pinout = PIO_PINOUT;   // JieLi lines, not J2
                g_arm_stop = false;
                jlb_dbg_printf("K: key\n");
                if (key_until_ack(3000)) calibrate();
                host_up();
            } else if (c == 'A') {
                if (g_host_started) { jlb_dbg_printf("A: the host has run, reboot the bridge\n"); g_arm_state = ARM_GAVE_UP; }
                else {
                    g_gen_addr = g_dev_addr = g_connected = 0; last_conn = 0xFF;
                    g_pio_dp = PIO_PIN_DP; g_pio_pinout = PIO_PINOUT;
                    jlb_dbg_printf("A: key for up to %u s\n", g_arm_secs);
                    if (arm(g_arm_secs)) { host_up(); g_arm_state = ARM_UP; }
                }
            } else if (c == 'k') {
                blast_usb_key();
            } else if (c == 'W') {          // key, then record the lines
                if (g_host_started) { tuh_deinit(1); g_host_started = false; }
                blast_usb_key();
                record_edges(3000);
            } else if (c == 'w') {          // no key, just record (baseline)
                if (g_host_started) { tuh_deinit(1); g_host_started = false; }
                record_edges(1500);
            } else if (c == 'U') {
                u_record();
            } else if (c == 'H') {
                if (!g_host_started) host_up();
            } else if (c == 'L') {          // key + SOFs, no host: histogram of (GP20, GP21) with no pulls, then pull-downs
                if (g_host_started) { tuh_deinit(1); g_host_started = false; }
                blast_usb_key();
                fake_sofs();
                gpio_init(20); gpio_set_dir(20, GPIO_IN); gpio_set_pulls(20, false, true);
                gpio_init(21); gpio_set_dir(21, GPIO_IN); gpio_set_pulls(21, false, true);
                for (int win = 0; win < 10; win++) {              // 10 x 500 ms after calibration, pull-downs on
                    uint32_t h[4] = {0, 0, 0, 0};
                    for (int i = 0; i < 5000; i++) {
                        hw_clear_bits(&pads_bank0_hw->io[20], PADS_BANK0_GPIO0_IE_BITS);
                        hw_clear_bits(&pads_bank0_hw->io[21], PADS_BANK0_GPIO0_IE_BITS);
                        busy_wait_us(1);
                        hw_set_bits(&pads_bank0_hw->io[20], PADS_BANK0_GPIO0_IE_BITS);
                        hw_set_bits(&pads_bank0_hw->io[21], PADS_BANK0_GPIO0_IE_BITS);
                        h[(sio_hw->gpio_in >> 20) & 3u]++;
                        busy_wait_us(99);
                    }
                    jlb_dbg_printf("L t=%u-%ums: SE0:%u GP20hi:%u GP21hi:%u both:%u\n",
                                   win * 500, win * 500 + 500, h[0], h[1], h[2], h[3]);
                }
            } else if (c == 'Q') {
                if (g_host_started) { tuh_deinit(1); g_host_started = false; }
                blast_usb_key();
                real_sofs(5000);
                gpio_init(20); gpio_set_dir(20, GPIO_IN); gpio_set_pulls(20, false, true);
                gpio_init(21); gpio_set_dir(21, GPIO_IN); gpio_set_pulls(21, false, true);
                for (int win = 0; win < 10; win++) {
                    uint32_t h[4] = {0, 0, 0, 0};
                    for (int i = 0; i < 5000; i++) {
                        hw_clear_bits(&pads_bank0_hw->io[20], PADS_BANK0_GPIO0_IE_BITS);
                        hw_clear_bits(&pads_bank0_hw->io[21], PADS_BANK0_GPIO0_IE_BITS);
                        busy_wait_us(1);
                        hw_set_bits(&pads_bank0_hw->io[20], PADS_BANK0_GPIO0_IE_BITS);
                        hw_set_bits(&pads_bank0_hw->io[21], PADS_BANK0_GPIO0_IE_BITS);
                        h[(sio_hw->gpio_in >> 20) & 3u]++;
                        busy_wait_us(99);
                    }
                    jlb_dbg_printf("Q t=%u-%ums: SE0:%u GP20hi:%u GP21hi:%u both:%u\n",
                                   win * 500, win * 500 + 500, h[0], h[1], h[2], h[3]);
                }
            } else if (c == 'Z') {          // drain: host off, both lines driven low (no parasitic power) for a reset
                if (g_host_started) { tuh_deinit(1); g_host_started = false; }
                g_gen_addr = g_dev_addr = g_connected = 0; last_conn = 0xFF;
                gpio_init(20); gpio_set_dir(20, GPIO_OUT); gpio_put(20, 0);
                gpio_init(21); gpio_set_dir(21, GPIO_OUT); gpio_put(21, 0);
                jlb_dbg_printf("Z: lines low\n");
            } else if (c == 'J') {          // host on the board's own PIO-USB port J2 (GPIO28 D+, GPIO29 D-): known-good test
                if (g_host_started) { tuh_deinit(1); g_host_started = false; }
                g_gen_addr = g_dev_addr = g_connected = 0; last_conn = 0xFF;
                g_pio_dp = 28; g_pio_pinout = PIO_USB_PINOUT_DPDM;
                host_up();
            }
        }
        if (g_host_started) {
            tuh_task();
            uint8_t cc = hcd_port_connect_status(1) ? 1 : 0;
            g_connected = cc;
            if (cc != last_conn) { jlb_dbg_printf("connect=%u\n", cc); last_conn = cc; }
            if (mb_state == MB_REQ) { mb_state = MB_BUSY; run_scsi(); mb_state = MB_DONE; }
        }
    }
}

// ================= core0: CDC =================

static void w(const void *p, uint32_t n) {
    const uint8_t *b = p;
    while (n) { uint32_t k = tud_cdc_write(b, n); b += k; n -= k; tud_cdc_write_flush(); tud_task(); }
}
static uint8_t rb(void) { for (;;) { tud_task(); uint8_t c; if (tud_cdc_available() && tud_cdc_read(&c, 1) == 1) return c; } }
static void ra(void *p, uint32_t n) { uint8_t *b = p; while (n) { tud_task(); uint32_t a = tud_cdc_available(); if (a) { if (a > n) a = n; uint32_t k = tud_cdc_read(b, a); b += k; n -= k; } } }

static void handle(uint8_t op) {
    uint8_t z = 0;
    if (op == 'P') w("JLB2", 4);
    else if (op == 'C') {   // run K (key + SOFs + host) on core1 and capture the bus once the host is up
        cap_n = 0; g_ack = false; g_cmd = 'K'; w(&z, 1);
        absolute_time_t to = make_timeout_time_ms(4000);
        while (!g_ack && !time_reached(to)) tud_task();
        capture_bus(4000);
    }
    else if (op == 'X') { uint32_t n = cap_n; w(&n, 4); if (n) w(cap_buf, n * 4); }
    else if (op == 'V') {   // chip id: revision in bits 31:28 (A2 = 2, A4 = 4)
        uint32_t id = *((io_ro_32 *)(SYSINFO_BASE + SYSINFO_CHIP_ID_OFFSET)); w(&id, 4);
    }
    else if (g_arm_state == ARM_KEYING && strchr("KkHWwJZLQU", op)) return;       // core 1 is busy with 'A'
    else if (op == 'K' || op == 'k' || op == 'H' || op == 'W' || op == 'w' || op == 'J' || op == 'Z' || op == 'L' || op == 'Q') { edge_n = 0; g_cmd = op; w(&z, 1); }
    else if (op == 'A') { uint8_t n = rb(); if (g_arm_state == ARM_KEYING) z = 1; else { dbg_len = 0; g_arm_secs = n; g_arm_stop = false; g_arm_state = ARM_KEYING; g_cmd = 'A'; } w(&z, 1); }
    else if (op == 'a') { uint8_t a[2] = { g_arm_state, g_arm_acks }; w(a, 2); }
    else if (op == 'x') { if (g_arm_state == ARM_KEYING) g_arm_stop = true; w(&z, 1); }
    else if (op == 'r') { w(&z, 1); for (int i = 0; i < 20; i++) { tud_task(); sleep_ms(1); } watchdog_reboot(0, 0, 10); for (;;) tight_loop_contents(); }
    else if (op == 'E') { uint32_t n = edge_n; w(&n, 4); if (n) w(edge_buf, n * 4); }
    else if (op == 'M') { uint8_t a = g_dev_addr; w(&a, 1); }
    else if (op == 'D') {
        uint8_t d[10] = { g_host_started, g_gen_addr, (uint8_t)g_vid, (uint8_t)(g_vid >> 8),
                          (uint8_t)g_pid, (uint8_t)(g_pid >> 8), g_class, g_dev_addr, g_mounts, g_connected };
        w(d, 10);
    }
    else if (op == 'G') { uint32_t n = dbg_len; w(&n, 4); if (n) w(dbg_buf, n); }
    else if (op == 'g') { dbg_len = 0; w(&z, 1); }
    else if (op == 'U') { uint32_t b; ra(&b, 4); if (g_host_started || b < 1200 || b > 1000000) z = 1; else u_start(b); w(&z, 1); }
    else if (op == 'T') {
        static uint8_t t[1024]; uint16_t n; ra(&n, 2);
        if (n > sizeof(t)) return;
        ra(t, n);
        if (u_on) { uart_write_blocking(uart1, t, n); uart_tx_wait_blocking(uart1); } else z = 1;
        w(&z, 1);
    }
    else if (op == 'R') {
        uint32_t e = u_wr; uint16_t n = (uint16_t)(e - u_rd > sizeof(u_ring) ? 0 : e - u_rd); w(&n, 2);
        uint32_t o = u_rd % sizeof(u_ring), k = sizeof(u_ring) - o; if (k > n) k = n;
        if (k) w(u_ring + o, k);
        if (n > k) w(u_ring, n - k);
        u_rd = e;
    }
    else if (op == 'u') { u_stop(); w(&z, 1); }
    else if (op == 'B') { sleep_ms(50); reset_usb_boot(0, 0); }
    else if (op == 'S') {
        uint8_t cdb[16]; ra(cdb, 16);
        uint8_t dir = rb(); uint32_t len; ra(&len, 4);
        if (len > SCSI_BUFSZ) len = SCSI_BUFSZ;
        if (dir == 2 && len) ra(mb_buf, len);
        memcpy((void *)mb_cdb, cdb, 16); mb_dir = dir; mb_len = len; mb_state = MB_REQ;
        while (mb_state != MB_DONE) tud_task();
        mb_state = MB_IDLE;
        uint8_t st = mb_status; uint32_t rl = mb_rlen;
        w(&st, 1); w(&rl, 4);
        if (dir == 1 && rl) w(mb_buf, rl);
    }
}

int main(void) {
    set_sys_clock_khz(120000, true);
    sleep_ms(10);
    tud_init(0);
    multicore_reset_core1();
    multicore_launch_core1(core1_main);
    for (;;) handle(rb());
}
