// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
#include "bl1_core.h"
#include <string.h>
#include "bl1_profile.h"

uint32_t bl1_baud(uint8_t code)         // the stock firmware's table
{
    return code == 5 ? 38400 : code == 6 ? 57600 : code == 7 ? 115200 : 9600;
}

int bl1_kiss_baud_ok(uint32_t b)
{
    static const uint32_t ok[] = {1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200};
    for (size_t i = 0; i < sizeof ok / sizeof *ok; i++) if (ok[i] == b) return 1;
    return 0;
}

int bl1_auto_off_ok(uint32_t m)
{
    return m == 0 || m == 10 || m == 30 || m == 60 || m == 120;
}

int bl1_idle_over(uint32_t idle_ms, uint8_t minutes)
{
    return minutes && idle_ms >= minutes * 60000u;
}

uint16_t bl1_crc16(uint16_t crc, const uint8_t *p, size_t n)
{
    while (n--) {
        crc ^= (uint16_t)(*p++ << 8);
        for (int i = 0; i < 8; i++) crc = (uint16_t)(crc & 0x8000 ? crc << 1 ^ 0x1021 : crc << 1);
    }
    return crc;
}

struct out { uint8_t *p; size_t n; };
static void put(struct out *o, const char *s)
{
    while (*s && o->n < BL1_REPLY_MAX) o->p[o->n++] = (uint8_t)*s++;
}
static void num(struct out *o, uint32_t v)
{
    char b[11]; int i = 10;
    b[i] = 0;
    do b[--i] = (char)('0' + v % 10); while (v /= 10);
    put(o, b + i);
}

// The stock firmware compares only the start of the text, so "AT+BAUD?" matches with or without a line ending.
static int is(const uint8_t *r, size_t n, const char *cmd)
{
    size_t l = strlen(cmd);
    return n >= l && !memcmp(r, cmd, l);
}

size_t bl1_at(struct bl1_cfg *c, const uint8_t *r, size_t n, uint8_t out[BL1_REPLY_MAX], unsigned *todo)
{
    struct out o = {out, 0};
    size_t end = n;
    *todo = 0;
    memset(out, 0, BL1_REPLY_MAX);
    while (end && (r[end - 1] == '\r' || r[end - 1] == '\n' || !r[end - 1])) end--;

    if (is(r, n, "AT+RST")) {                       // no reply, as on the stock firmware
        *todo = BL1_RESET;
        return 0;
    }
    if (is(r, n, "AT+NAME?")) {
        put(&o, "\r\n+NAME: "); put(&o, c->name); put(&o, "\r\nOK");
        return o.n;
    }
    if (is(r, n, "AT+BAUD?")) {
        put(&o, "+BAUD: "); num(&o, bl1_baud(c->baud_code)); put(&o, "bps\r\nOK");
        return o.n;
    }
    if (is(r, n, "AT+NAME=")) {
        size_t l = end > 8 ? end - 8 : 0;
        if (l && l <= BL1_NAME_MAX) {
            memset(c->new_name, 0, sizeof c->new_name);
            memcpy(c->new_name, r + 8, l);
            *todo = BL1_SAVE_NAME;
        }
        put(&o, "\r\nOK");
        return o.n;
    }
    if (is(r, n, "AT+BAUD=")) {
        uint8_t v = n > 8 ? r[8] : 0;
        if (v == '2' || (v >= '5' && v <= '7')) {
            c->baud_code = (uint8_t)(v - '0');
            *todo = BL1_SAVE_BAUD;
        }
        put(&o, "\r\nOK");
        return n < BL1_REPLY_MAX ? n : BL1_REPLY_MAX;   // the stock firmware pads this one with NULs to the command's length
    }
    if (is(r, n, "AT+BATV?")) {
        put(&o, "\r\n+BATV: "); num(&o, c->battery); put(&o, "\r\nOK");
        return o.n;
    }
    if (is(r, n, "AT+GMR")) {
        put(&o, "+VERSION: " BL1_STOCK_VERSION "\r\nOK");
        return o.n;
    }

    // ours: the stock firmware doesn't know these and answers with NULs
    if (is(r, n, "AT+KISSVER?")) {
        put(&o, "+KISSVER: " BL1_KISS_VERSION "\r\nOK");
        return o.n;
    }
    if (is(r, n, "AT+KISSBAUD?")) {
        put(&o, "+KISSBAUD: "); num(&o, c->kiss_baud); put(&o, "\r\nOK");
        return o.n;
    }
    if (is(r, n, "AT+KISSBAUD=")) {
        uint32_t v = 0;
        size_t i = 12;
        for (; i < end && i < 12 + 6 && r[i] >= '0' && r[i] <= '9'; i++) v = v * 10 + (r[i] - '0');
        if (i != end || !bl1_kiss_baud_ok(v)) {
            put(&o, "\r\nERROR");
            return o.n;
        }
        c->kiss_baud = v;
        *todo = BL1_SAVE_KISS;
        put(&o, "\r\nOK");
        return o.n;
    }
    if (is(r, n, "AT+AUTOOFF?")) {
        put(&o, "+AUTOOFF: "); num(&o, c->auto_off); put(&o, "\r\nOK");
        return o.n;
    }
    if (is(r, n, "AT+AUTOOFF=")) {                      // minutes, 0 = never; in use at once
        uint32_t v = 0;
        size_t i = 11;
        for (; i < end && i < 11 + 3 && r[i] >= '0' && r[i] <= '9'; i++) v = v * 10 + (r[i] - '0');
        if (i == 11 || i != end || !bl1_auto_off_ok(v)) {
            put(&o, "\r\nERROR");
            return o.n;
        }
        c->auto_off = (uint8_t)v;
        *todo = BL1_SAVE_AUTO_OFF;
        put(&o, "\r\nOK");
        return o.n;
    }
    if (is(r, n, "AT+KISSREAD=")) {                     // six hex digits, on a page boundary: the reply is the page itself
        uint32_t v = 0;
        size_t i = 12;
        for (; i < end && i < 18; i++) {
            uint8_t d = r[i] | 0x20;
            if (d >= '0' && d <= '9') d -= '0';
            else if (d >= 'a' && d <= 'f') d -= 'a' - 10;
            else break;
            v = v << 4 | d;
        }
        if (i != 18 || end != 18 || v % BL1_PAGE || v >= BL1_FLASH_SIZE) {
            put(&o, "\r\nERROR");
            return o.n;
        }
        c->read_at = v;
        *todo = BL1_READ;
        return 0;
    }
    return n < BL1_REPLY_MAX ? n : BL1_REPLY_MAX;       // not understood: one NUL per byte, as on the stock firmware
}

static size_t field(uint8_t *out, size_t at, uint8_t type, const void *d, size_t n)
{
    out[at] = (uint8_t)(n + 1);
    out[at + 1] = type;
    memcpy(out + at + 2, d, n);
    return at + 2 + n;
}

size_t bl1_adv(uint8_t out[BL1_ADV_MAX])
{
    static const uint8_t flags[] = {0x06}, ff00[] = {0x00, 0xff}, kiss[] = {BL1_KISS_UUID(1)};
    size_t n = field(out, 0, 0x01, flags, sizeof flags);
    n = field(out, n, 0x03, ff00, sizeof ff00);
    return field(out, n, 0x07, kiss, sizeof kiss);
}

// The stock advert also has TIDRADIO's field with the address in it. The KISS UUID takes its room, so it goes here, in
// place of the "JLAISDK" field that JieLi's example leaves in the stock scan response.
size_t bl1_scan_rsp(uint8_t out[BL1_ADV_MAX], const uint8_t mac[6], const char *name)
{
    uint8_t m[13] = {0x11, 0x02, 0xa6, 0xc0, 0x80, 0x60, 0x00};
    size_t l = strlen(name), room, n;
    memcpy(m + 7, mac, 6);
    n = field(out, 0, 0xff, m, sizeof m);
    room = BL1_ADV_MAX - n - 2;
    return field(out, n, l > room ? 0x08 : 0x09, name, l > room ? room : l);
}
