// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// The bridge's own key, ack and calibration code (cut out of ../bridge/jlbridge.c by run.sh) against a model of the ROM, in
// virtual time. The model follows docs/FINDINGS.md and what the DM-36's BR23 did; it isn't JieLi's code.
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdarg.h>
typedef unsigned uint;
#define GPIO_OUT true
#define GPIO_IN false
static uint64_t now_ns; static bool quiet;
static bool out_[2], val_[2];                    // [0] D- (20), [1] D+ (21), the bridge's side
static volatile uint8_t g_arm_secs, g_arm_state, g_arm_acks; static volatile bool g_arm_stop;
enum { ARM_IDLE = 0, ARM_KEYING, ARM_UP, ARM_GAVE_UP };
// ---- the chip ----
enum { OFF, LISTEN, ACK, WAIT_SOF, DOWN, UP };
static int st; static uint64_t boot_ns, t_st, stop_ns; static uint16_t sh; static bool last_clk; static uint32_t edges; static int fail_cal, acks, boots_left;
static uint64_t last_edge; static int bad_edges, key_after_ack;
static bool line(int i) {                        // what a pin reads
    if (out_[i]) return val_[i];
    if (st == ACK || st == OFF) return false;
    if (st == LISTEN) return i ? last_clk : false;          // the line's capacitance holds it for the 250 ns
    if (st == WAIT_SOF || st == UP) return i == 1;
    return false;
}
static void chip(void) {
    uint64_t dt = now_ns - t_st;
    if (st == OFF && boots_left && now_ns >= boot_ns) { st = LISTEN; t_st = now_ns; sh = 0; boots_left--; }
    else if (st == LISTEN && dt > 200000000ull) { st = OFF; boot_ns = now_ns + 1000000000ull; }     // no key: on to flash, back in 1 s
    else if (st == ACK && dt > 1500000) { st = WAIT_SOF; t_st = now_ns; edges = 0; last_edge = 0; }
    else if (st == WAIT_SOF && (edges >= 40 || dt > 900000000ull)) {
        if (fail_cal > 0) { fail_cal--; st = OFF; boot_ns = now_ns + 500000000ull; }
        else { st = DOWN; t_st = now_ns; }
    }
    else if (st == DOWN && dt > 20000000) { st = UP; t_st = now_ns; }
}
static void clk(bool c) {
    if (st == LISTEN && c && !last_clk) { sh = (uint16_t)(sh << 1 | (out_[0] && val_[0])); if (sh == 0x16EF) { st = ACK; t_st = now_ns; acks++; } }
    if (st == WAIT_SOF && !c && last_clk) {
        if (last_edge && (now_ns - last_edge < 900000 || now_ns - last_edge > 1100000)) bad_edges++;
        if (last_edge && now_ns - last_edge < 100000) key_after_ack++;
        last_edge = now_ns; edges++;
    }
    last_clk = c;
}
static void adv(uint64_t ns) { while (ns) { uint64_t k = ns > 1000 ? 1000 : ns; now_ns += k; ns -= k; chip(); if (stop_ns && now_ns >= stop_ns) g_arm_stop = true; } }
static uint64_t time_us_64(void) { adv(200); return now_ns / 1000; }
static void busy_wait_us(uint32_t u) { adv(u * 1000ull); }
static void busy_wait_at_least_cycles(uint32_t c) { adv(c * 25 / 3); }
static void upd(void) { if (out_[1]) { if (val_[1] != last_clk) clk(val_[1]); } else if (st == WAIT_SOF && !last_clk) last_clk = true; }
static void gpio_init(uint p) { out_[p - 20] = val_[p - 20] = false; upd(); }
static void gpio_put(uint p, bool v) { val_[p - 20] = v; upd(); adv(20); }
static void gpio_set_dir(uint p, bool d) { out_[p - 20] = d; upd(); adv(20); }
static void gpio_set_pulls(uint p, bool u, bool d) { (void)p; (void)u; (void)d; }
static bool gpio_get(uint p) { adv(20); return line(p - 20); }
static void jlb_dbg_printf(const char *f, ...) { if (quiet) return; va_list a; va_start(a, f); printf("    "); vprintf(f, a); va_end(a); }
#include "key_code.inc"
static int run(const char *name, uint32_t secs, double boot_s, int boots, int fails, double stop_s, bool want, int want_acks) {
    now_ns = 0; st = OFF; t_st = 0; boot_ns = (uint64_t)(boot_s * 1e9); boots_left = boots; fail_cal = fails; stop_ns = (uint64_t)(stop_s * 1e9);
    acks = bad_edges = key_after_ack = 0; g_arm_stop = false; last_clk = false; out_[0] = out_[1] = false;
    if (!quiet) printf("%s\n", name);
    bool r = arm(secs); double t = now_ns / 1e9, lim = stop_s ? stop_s + 0.1 : secs + 5.0;
    bool ok = r == want && acks == want_acks && g_arm_acks == want_acks && !key_after_ack && !bad_edges && t <= lim
              && !out_[0] && !out_[1] && (r ? st == UP : g_arm_state == ARM_GAVE_UP);
    if (!quiet) printf("  %s: result %d, acks %d, %.1f s, bad pulses %d\n", ok ? "ok" : "FAILED", r, acks, t, bad_edges);
    return !ok;
}
int main(void) {
    int f = 0;
    f += run("chip restarts after 4 s", 20, 4, 1, 0, 0, true, 1);
    f += run("chip restarts after 19 s of 20", 20, 19, 1, 0, 0, true, 1);
    f += run("first calibration fails, chip restarts again", 20, 3, 9, 1, 0, true, 2);
    f += run("chip never restarts", 8, 0, 0, 0, 0, false, 0);
    f += run("stopped by the host at 2 s", 60, 0, 0, 0, 2, false, 0);
    int miss = 0;                                // the chip may start listening at any point in a key word (about 320 us)
    quiet = true;
    for (int us = 0; us < 640; us += 2) miss += run("", 3, 1 + us * 1e-6, 1, 0, 0, true, 1);
    quiet = false;
    printf("start of listening swept over two key words\n  %s: %d of 320 missed\n", miss ? "FAILED" : "ok", miss); f += miss;
    puts(f ? "KEY TESTS FAILED" : "key tests passed"); return f != 0;
}
