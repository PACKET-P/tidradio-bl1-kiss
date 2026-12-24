// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// The BL-1 on JieLi's AC63 SDK: Bluetooth on one side, the radio's serial port on the other.
#include "system/app_core.h"
#include "system/includes.h"
#include "app_config.h"
#include "app_action.h"
#include "app_main.h"
#include "app_comm_bt.h"
#include "app_power_manage.h"
#include "asm/power_interface.h"
#include "asm/uart_dev.h"
#include "bt_common.h"
#include "btcontroller_config.h"
#include "btcontroller_modules.h"
#include "btstack/bluetooth.h"
#include "btstack/btstack_event.h"
#include "btstack/btstack_task.h"
#include "gatt_common/le_gatt_common.h"
#include "le_common.h"
#include "user_cfg.h"
#include "bl1_core.h"
#include "bl1_profile.h"

#define PIN_BUTTON IO_PORTA_00          // low = pressed
#define PIN_LED IO_PORTA_02             // the blue LED
#define PIN_TX IO_PORTA_07
#define PIN_RX IO_PORTA_08
#define CFG_ID_BAUD 5                   // both ids are the stock firmware's, so its settings carry over
#define CFG_ID_NAME CFG_BT_NAME         // 101
#define CFG_ID_KISS_BAUD 40             // ours, and the next
#define CFG_ID_AUTO_OFF 41
#define MTU 512
#define SEND_BUF (2 * (ATT_PACKET_HEAD_SIZE + MTU))
#define RX_RING 4096                    // a power of two; 0.35 s at 115200

extern void norflash_origin_read(u8 *buf, u32 offset, u16 len);    // raw, not decrypted; its result means nothing

static struct bl1_cfg cfg;
static u32 radio_baud;                  // the stock rate, fixed at start-up: AT+BAUD= needs a reset, as on the stock firmware
static const uart_bus_t *uart;
static u8 rx_ring[RX_RING] __attribute__((aligned(4)));
static volatile u16 con;                // connection handle, 0 = none
static volatile u16 payload = 20;       // bytes that fit in one notification
static volatile u8 want_page;           // AT+KISSREAD= waits for radio_task
static volatile u8 kiss;                // a KISS app is using the radio
static volatile u32 idle_since;         // when the last connection ended, or the start
static u8 asked;                        // connection timing asked for
static u8 off;                          // switching off
static u8 adv_data[BL1_ADV_MAX], rsp_data[BL1_ADV_MAX];
static adv_cfg_t adv;

static void kiss_mode(u8 on)
{
    if (kiss == on) return;
    kiss = on;
    if (uart) uart->set_baud(on ? cfg.kiss_baud : radio_baud);
}

static void to_radio(u8 *p, u16 n)      // waits until it is sent, which also holds back a fast sender
{
    if (uart && p && n) uart->write(p, n);
}

/* ---- radio to Bluetooth, button and LED ---- */

static u16 rx_handle(void)              // where bytes from the radio go now, 0 = nowhere
{
    u16 c = con;
    if (!c) return 0;
    if (kiss) return ble_gatt_server_characteristic_ccc_get(c, H_KISS_RX_CCC) ? H_KISS_RX : 0;
    return ble_gatt_server_characteristic_ccc_get(c, H_FF01_CCC) ? H_FF01 : 0;
}

static void send_page(void)             // AT+KISSREAD=: 4 KiB of the flash as it is on the chip, then its CRC16
{
    static u8 buf[MTU];
    u16 crc = 0, got, end = BL1_PAGE + 2;
    for (u16 at = 0; at < end; at += got) {
        got = MIN(payload, end - at);
        u16 data = at >= BL1_PAGE ? 0 : MIN(got, BL1_PAGE - at), tries = 0;
        if (data) norflash_origin_read(buf, cfg.read_at + at, data);
        crc = bl1_crc16(crc, buf, data);
        for (u16 i = data; i < got; i++) buf[i] = at + i == BL1_PAGE ? crc : crc >> 8;
        while (!ble_comm_att_check_send(con, got) || ble_comm_att_send_data(con, H_FF21, buf, got, ATT_OP_AUTO_READ_CCC)) {
            if (!con || ++tries > 200) return;
            os_time_dly(1);
        }
    }
}

static void from_radio(u8 *p, u16 n)
{
    for (u32 tries = 0; tries < 200;) { // up to 2 s without room, then the link isn't moving: drop it
        u16 h = rx_handle();
        if (!h) return;
        if (ble_comm_att_check_send(con, n) && !ble_comm_att_send_data(con, h, p, n, ATT_OP_AUTO_READ_CCC)) return;
        os_time_dly(1);
        tries++;
    }
}

static void soft_poweroff(void)
{
    if (off) return;
    off = 1;
    gpio_write(PIN_LED, 0);
    btstack_ble_exit(0);
    sys_timeout_add(NULL, power_set_soft_poweroff, WAIT_DISCONN_TIME_MS);
}

static void button_poll(void)           // off when it is let go, and only once it has been up since the start
{
    static u8 armed;
    static u32 up, down;
    if (gpio_read(PIN_BUTTON)) {
        if (armed && down && jiffies - down >= 5) sys_event_notify(&(struct sys_event) {
            .type = SYS_DEVICE_EVENT, .arg = (void *)DEVICE_EVENT_FROM_POWER, .u.dev.event = POWER_EVENT_POWER_SOFTOFF
        });
        down = 0;
        if (!up) up = jiffies | 1;
        if (jiffies - up >= 50) armed = 1;
    } else {
        up = 0;
        if (!down) down = jiffies | 1;
    }
}

static void idle_poll(void)             // off after a while without a connection; quiet apps count as connected
{
    static u8 done;
    if (con) idle_since = jiffies;
    else if (!done && bl1_idle_over(jiffies_to_msecs(jiffies - idle_since), cfg.auto_off)) {
        done = 1;
        sys_event_notify(&(struct sys_event) {      // as the button does
            .type = SYS_DEVICE_EVENT, .arg = (void *)DEVICE_EVENT_FROM_POWER, .u.dev.event = POWER_EVENT_POWER_SOFTOFF
        });
    }
}

static void led_poll(u8 data)           // lit, and 0.1 s dark when the radio sends, as on the stock firmware
{
    static u8 busy;
    static u32 since;
    if (data && !busy) {
        busy = 1;
        since = jiffies;
    }
    if (busy && jiffies - since >= 15) busy = 0;
    gpio_write(PIN_LED, !off && !(busy && jiffies - since < 10));
}

static void radio_task(void *unused)
{
    static u8 buf[MTU];
    while (1) {
        u32 n = uart ? uart->read(buf, payload, 20) : 0;
        if (!uart) os_time_dly(2);
        if (n > sizeof buf) n = 0;
        if (n) from_radio(buf, n);
        if (want_page) {
            send_page();
            want_page = 0;
        }
        led_poll(n != 0);
        button_poll();
        idle_poll();
    }
}

static void radio_open(void)
{
    struct uart_platform_data_t u = {0};
    u.tx_pin = PIN_TX;
    u.rx_pin = PIN_RX;
    u.rx_cbuf = rx_ring;
    u.rx_cbuf_size = sizeof rx_ring;
    u.frame_length = 256;
    u.rx_timeout = 10;
    u.baud = radio_baud;
    // the SDK hands out the first free port and its debug output is hard-wired to UART0, so step past that one
    JL_UART0->CON0 |= BIT(0);
    uart = uart_dev_open(&u);
    JL_UART0->CON0 &= ~BIT(0);
    gpio_set_pull_down(PIN_RX, 0);      // idle high when no radio is plugged in
    gpio_set_pull_up(PIN_RX, 1);
}

/* ---- Bluetooth ---- */

static void do_reset(void *unused)
{
    cpu_reset();
}

static void at_command(u8 *p, u16 n)
{
    static u8 out[BL1_REPLY_MAX];
    unsigned todo;
    cfg.battery = get_vbat_percent();
    u16 len = bl1_at(&cfg, p, n, out, &todo);
    if (todo & BL1_SAVE_BAUD) syscfg_write(CFG_ID_BAUD, &cfg.baud_code, 1);
    if (todo & BL1_SAVE_NAME) syscfg_write(CFG_ID_NAME, cfg.new_name, 32);
    if (todo & BL1_SAVE_KISS) {
        syscfg_write(CFG_ID_KISS_BAUD, &cfg.kiss_baud, sizeof cfg.kiss_baud);
        if (kiss && uart) uart->set_baud(cfg.kiss_baud);
    }
    if (todo & BL1_SAVE_AUTO_OFF) syscfg_write(CFG_ID_AUTO_OFF, &cfg.auto_off, 1);
    if (todo & BL1_READ) want_page = 1;
    for (u16 i = 0; i < len; i += payload)
        ble_comm_att_send_data(con, H_FF21, out + i, MIN(payload, len - i), ATT_OP_AUTO_READ_CCC);
    if (todo & BL1_RESET) sys_timeout_add(NULL, do_reset, 50);  // lets the write be answered first
}

static uint16_t att_read(hci_con_handle_t c, uint16_t h, uint16_t offset, uint8_t *buf, uint16_t size)
{
    u8 ccc[2] = {0};
    const void *v;
    u16 n;
    switch (h) {
    case H_NAME:
        v = ble_comm_get_gap_name();
        n = strlen(v);
        break;
    case H_BATT_CCC:
    case H_FF01_CCC:
    case H_FF21_CCC:
    case H_KISS_RX_CCC:
    case H_AE02_CCC:
        ccc[0] = ble_gatt_server_characteristic_ccc_get(c, h);
        v = ccc;
        n = 2;
        break;
    default:
        return 0;
    }
    if (!buf) return n;
    if (offset >= n) return 0;
    n = MIN(n - offset, size);
    memcpy(buf, (const u8 *)v + offset, n);
    return n;
}

static void ask_interval(u16 c)         // faster than most phones start with; once, when an app subscribes, as on the stock firmware
{
    static const struct conn_update_param_t want[] = {{12, 24, 0, 600}, {16, 24, 10, 600}, {8, 20, 10, 600}};
    if (!asked && !ble_gatt_server_connetion_update_request(c, want, ARRAY_SIZE(want))) asked = 1;
}

static int att_write(hci_con_handle_t c, uint16_t h, uint16_t mode, uint16_t offset, uint8_t *buf, uint16_t size)
{
    if (!buf || !size) return 0;
    switch (h) {
    case H_AE02_CCC:
        ble_op_latency_skip(c, 0xffff);
        ble_gatt_server_set_update_send(c, H_AE02, ATT_OP_AUTO_READ_CCC);
    // fall through
    case H_BATT_CCC:
    case H_FF01_CCC:
    case H_FF21_CCC:
    case H_KISS_RX_CCC:
        ask_interval(c);
        ble_gatt_server_characteristic_ccc_set(c, h, buf[0]);
        if (h == H_KISS_RX_CCC) kiss_mode(buf[0] != 0);
        break;
    case H_FF02:                        // the last one to write decides: a PC may keep the link when one app follows another
        kiss_mode(0);
        to_radio(buf, size);
        break;
    case H_FF22:
        at_command(buf, size);
        break;
    case H_KISS_TX:
        kiss_mode(1);
        to_radio(buf, size);
        break;
    case H_AE01:
        ble_gatt_server_receive_update_data(NULL, buf, size);
        break;
    }
    return 0;
}

static int gatt_event(int event, u8 *p, u16 size, u8 *ext)
{
    switch (event) {
    case GATT_COMM_EVENT_CONNECTION_COMPLETE:
        payload = 20;
        con = little_endian_read_16(p, 0);
        asked = 0;
        break;
    case GATT_COMM_EVENT_MTU_EXCHANGE_COMPLETE:
        payload = MIN(little_endian_read_16(p, 2), MTU) - 3;
        break;
    case GATT_COMM_EVENT_DISCONNECT_COMPLETE:
        if (con == little_endian_read_16(p, 0)) {
            idle_since = jiffies;       // before con: idle_poll runs in another task
            con = 0;
            kiss_mode(0);
        }
        break;
    }
    return 0;
}

static const gatt_server_cfg_t server = {.att_read_cb = att_read, .att_write_cb = att_write, .event_packet_handler = gatt_event};
static const sm_cfg_t security = {
    .io_capabilities = IO_CAPABILITY_NO_INPUT_NO_OUTPUT, .authentication_req_flags = SM_AUTHREQ_BONDING,
    .min_key_size = 7, .max_key_size = 16,
};
static const gatt_ctrl_t gatt = {
    .mtu_size = MTU, .cbuffer_size = SEND_BUF, .server_config = (gatt_server_cfg_t *) &server,
    .sm_config = CONFIG_BT_SM_SUPPORT_ENABLE ? (sm_cfg_t *) &security : NULL,
};

void bt_ble_before_start_init(void)     // the SDK calls these five by name
{
    ble_comm_init(&gatt);
}

void ble_module_enable(u8 en)
{
    ble_comm_module_enable(en);
}

void bt_ble_init(void)
{
    u8 mac[6];
    ble_comm_set_config_name(cfg.name, 0);
    ble_gatt_server_set_profile(bl1_profile, sizeof bl1_profile);
    le_controller_get_mac(mac);
    adv.adv_data = adv_data;
    adv.adv_data_len = bl1_adv(adv_data);
    adv.rsp_data = rsp_data;
    adv.rsp_data_len = bl1_scan_rsp(rsp_data, mac, cfg.name);
    adv.adv_interval = 320;             // 200 ms, as on the stock firmware
    adv.adv_auto_do = 1;
    adv.adv_type = ADV_IND;
    adv.adv_channel = ADV_CHANNEL_ALL;
    ble_gatt_server_set_adv_config(&adv);
    ble_module_enable(1);
}

void bt_ble_exit(void)
{
    ble_module_enable(0);
    ble_comm_exit();
}

void ble_server_send_test_key_num(u8 key_num)
{
}

/* ---- start-up and events ---- */

static void load_settings(void)
{
    u32 k;
    const char *n = bt_get_local_name();        // setting 101, or the default from cfg_tool.bin
    if (syscfg_read(CFG_ID_BAUD, &cfg.baud_code, 1) != 1) cfg.baud_code = BL1_DEFAULT_CODE;
    if (syscfg_read(CFG_ID_KISS_BAUD, &k, sizeof k) != sizeof k || !bl1_kiss_baud_ok(k)) k = BL1_DEFAULT_KISS_BAUD;
    cfg.kiss_baud = k;
    if (syscfg_read(CFG_ID_AUTO_OFF, &cfg.auto_off, 1) != 1 || !bl1_auto_off_ok(cfg.auto_off)) cfg.auto_off = BL1_DEFAULT_AUTO_OFF;
    idle_since = jiffies;
    radio_baud = bl1_baud(cfg.baud_code);
    if (!n[0] || !strncmp(n, "AC632N_", 7)) n = BL1_DEFAULT_NAME;
    strncpy(cfg.name, n, 29);                   // the SDK's limit
}

static void app_start(void)
{
    static const ble_init_cfg_t ble = {0};
    load_settings();
    gpio_direction_output(PIN_LED, 1);
    radio_open();
    task_create(radio_task, NULL, "radio");
    clk_set("sys", BT_NORMAL_HZ);
    bt_pll_para(TCFG_CLOCK_OSC_HZ, clk_get("sys"), 0, 0);
    btstack_ble_start_before_init(&ble, 0);
    btstack_init();
}

static int state_machine(struct application *app, enum app_state state, struct intent *it)
{
    if (state == APP_STA_START && it && it->action == ACTION_SPPLE_MAIN) app_start();
    return 0;
}

static int event_handler(struct application *app, struct sys_event *e)
{
    if (e->type == SYS_BT_EVENT) {
        if ((u32)e->arg == SYS_BT_EVENT_TYPE_CON_STATUS) bt_comm_ble_status_event_handler(&e->u.bt);
        else if ((u32)e->arg == SYS_BT_EVENT_TYPE_HCI_STATUS) bt_comm_ble_hci_event_handler(&e->u.bt);
    } else if (e->type == SYS_DEVICE_EVENT && (u32)e->arg == DEVICE_EVENT_FROM_POWER) {
        return app_power_event_handler(&e->u.dev, soft_poweroff);
    }
    return 0;
}

static const struct application_operation ops = {.state_machine = state_machine, .event_handler = event_handler};
REGISTER_APPLICATION(app_bl1) = {
    .name = "spp_le", .action = ACTION_SPPLE_MAIN, .ops = &ops, .state = APP_STA_DESTROY,
};
