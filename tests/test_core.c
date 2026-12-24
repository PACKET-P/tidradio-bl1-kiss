// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// The firmware's AT commands, adverts and GATT table. With a file argument, also compare the table with the stock one in it.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bl1_core.h"
#include "bl1_profile.h"
static int bad, count;
#define OK(c) (count++, (c) ? 0 : (bad++, printf("FAIL line %d: %s\n", __LINE__, #c)))
static struct bl1_cfg C;
static uint8_t out[BL1_REPLY_MAX]; static size_t len; static unsigned todo;
static void at(const char *s) { len = bl1_at(&C, (const uint8_t *)s, strlen(s), out, &todo); }
static int said(const char *s) { return len == strlen(s) && !memcmp(out, s, len); }
static int nuls(size_t n) { for (size_t i = 0; i < n; i++) if (out[i]) return 0; return len == n; }
static void fresh(void) { memset(&C, 0, sizeof C); C.baud_code = 7; C.kiss_baud = 115200; C.auto_off = BL1_DEFAULT_AUTO_OFF; C.battery = 96; strcpy(C.name, "TIDRADIO KIT"); }
static int walk(const uint8_t *p, size_t n, int skip_kiss, uint8_t *keep)     // returns the bytes kept, -1 if malformed
{
    size_t i = 0; int k = 0, last = 0;
    while (i + 2 <= n && (p[i] | p[i + 1])) {
        size_t l = p[i] | p[i + 1] << 8; int h = p[i + 4] | p[i + 5] << 8, wide = p[i + 3] & 2;
        if (l < (wide ? 22 : 8) || i + l > n || h <= last) return -1;
        last = h;
        if (!(skip_kiss && h >= 0x1d && h <= 0x22)) { memcpy(keep + k, p + i, l); k += (int)l; }
        i += l;
    }
    return i + 2 <= n ? k : -1;
}
int main(int c, char **v)
{
    static const uint8_t mac[6] = {1, 2, 3, 4, 5, 6};
    uint8_t a[31], k1[1024], k2[1024]; size_t n;
    fresh();
    // the stock replies, as seen on the BL-1 or read from its firmware
    at("AT+NAME?\r\n"); OK(said("\r\n+NAME: TIDRADIO KIT\r\nOK") && !todo);
    at("AT+BAUD?\r\n"); OK(said("+BAUD: 115200bps\r\nOK"));
    at("AT+BATV?\r\n"); OK(said("\r\n+BATV: 96\r\nOK"));
    at("AT+GMR\r\n"); OK(said("+VERSION: TID BLE SLAVE Module Ver1007 \r\nOK"));
    at("AT+RST\r\n"); OK(len == 0 && todo == BL1_RESET);
    at("AT+BAUD=2\r\n"); OK(len == 11 && !memcmp(out, "\r\nOK\0\0\0\0\0\0\0", 11) && todo == BL1_SAVE_BAUD && C.baud_code == 2);
    at("AT+BAUD?"); OK(said("+BAUD: 9600bps\r\nOK"));
    at("AT+BAUD=5\r\n"); at("AT+BAUD?"); OK(said("+BAUD: 38400bps\r\nOK"));
    at("AT+BAUD=6\r\n"); at("AT+BAUD?"); OK(said("+BAUD: 57600bps\r\nOK"));
    at("AT+BAUD=3\r\n"); OK(!todo && C.baud_code == 6);
    at("AT+BAUD="); OK(!todo && C.baud_code == 6);
    at("AT\r\n"); OK(nuls(4) && !todo);
    at("AT+NAME\r\n"); OK(nuls(9));
    at("ABCDEFGHIJKLMNOP"); OK(nuls(16));
    at(""); OK(len == 0 && !todo);
    at("AT+NAME=Shack\r\n"); OK(said("\r\nOK") && todo == BL1_SAVE_NAME && !strcmp(C.new_name, "Shack") && !strcmp(C.name, "TIDRADIO KIT"));
    at("AT+NAME=X"); OK(!strcmp(C.new_name, "X"));
    at("AT+NAME=\r\n"); OK(!todo);
    at("AT+NAME=1234567890123456789012345678901\r\n"); OK(todo == BL1_SAVE_NAME && strlen(C.new_name) == 31);
    at("AT+NAME=12345678901234567890123456789012\r\n"); OK(!todo && strlen(C.new_name) == 31);
    // ours
    at("AT+KISSVER?\r\n"); OK(said("+KISSVER: " BL1_KISS_VERSION "\r\nOK"));
    at("AT+KISSBAUD?\r\n"); OK(said("+KISSBAUD: 115200\r\nOK"));
    at("AT+KISSBAUD=9600\r\n"); OK(said("\r\nOK") && todo == BL1_SAVE_KISS && C.kiss_baud == 9600 && C.baud_code == 6);
    at("AT+KISSBAUD=9601\r\n"); OK(said("\r\nERROR") && !todo && C.kiss_baud == 9600);
    at("AT+KISSBAUD=\r\n"); OK(said("\r\nERROR"));
    at("AT+KISSBAUD=9600x\r\n"); OK(said("\r\nERROR"));
    at("AT+KISSBAUD=42949682560\r\n"); OK(said("\r\nERROR"));       // would wrap to 9600 or so in 32 bits
    at("AT+AUTOOFF?\r\n"); OK(said("+AUTOOFF: 60\r\nOK") && !todo);
    at("AT+AUTOOFF=0\r\n"); OK(said("\r\nOK") && todo == BL1_SAVE_AUTO_OFF && C.auto_off == 0);
    at("AT+AUTOOFF?"); OK(said("+AUTOOFF: 0\r\nOK"));
    at("AT+AUTOOFF=120\r\n"); OK(todo == BL1_SAVE_AUTO_OFF && C.auto_off == 120);
    static const char *no[] = {"", "5", "256", "266", "1200", "10x", "-10", " 10"};      // 256 and 266 would wrap to 0 and 10
    for (size_t i = 0; i < sizeof no / sizeof *no; i++) { char s[32]; snprintf(s, sizeof s, "AT+AUTOOFF=%s\r\n", no[i]); at(s); OK(said("\r\nERROR") && !todo && C.auto_off == 120); }
    OK(!bl1_idle_over(599999, 10) && bl1_idle_over(600000, 10) && !bl1_idle_over(7199999, 120) && bl1_idle_over(7200000, 120));
    OK(!bl1_idle_over(0, 0) && !bl1_idle_over(0xffffffff, 0));          // never
    at("AT+KISSREAD=07f000\r\n"); OK(len == 0 && todo == BL1_READ && C.read_at == 0x7f000);
    at("AT+KISSREAD=01A000"); OK(todo == BL1_READ && C.read_at == 0x1a000);
    at("AT+KISSREAD=080000\r\n"); OK(said("\r\nERROR") && !todo);
    at("AT+KISSREAD=000800\r\n"); OK(said("\r\nERROR"));
    at("AT+KISSREAD=1000\r\n"); OK(said("\r\nERROR"));
    at("AT+KISSREAD=0010000\r\n"); OK(said("\r\nERROR"));
    OK(bl1_crc16(0, (const uint8_t *)"123456789", 9) == 0x31c3);
    memset(k1, 'A', sizeof k1); len = bl1_at(&C, k1, 512, out, &todo); OK(nuls(BL1_REPLY_MAX));
    memcpy(k1, "AT+BAUD=7", 9); len = bl1_at(&C, k1, 512, out, &todo); OK(len == BL1_REPLY_MAX && C.baud_code == 7);
    for (int i = 0; i < 200000; i++) {                              // junk after a real prefix: nothing out of range
        static const char *p[] = {"AT+NAME=", "AT+KISSBAUD=", "AT+BAUD=", "AT+AUTOOFF=", "AT+", ""}; const char *s = p[rand() % 6];
        size_t l = strlen(s), m = l + (size_t)rand() % 60; uint8_t *r = malloc(m ? m : 1);
        memcpy(r, s, l); for (size_t j = l; j < m; j++) r[j] = (uint8_t)rand();
        len = bl1_at(&C, r, m, out, &todo); free(r);
        if (len > BL1_REPLY_MAX || !bl1_kiss_baud_ok(C.kiss_baud) || !bl1_auto_off_ok(C.auto_off) || C.new_name[31]) { OK(!"junk input"); break; }
    }
    // adverts
    n = bl1_adv(a); OK(n == 25 && a[0] == 2 && a[3] == 3 && a[5] == 0 && a[6] == 0xff && a[7] == 17 && a[8] == 7);
    OK(!memcmp(a + 9, (uint8_t[]){0xbb, 0x68, 0x1f, 0x96, 0xb0, 0x01, 0x49, 0xae, 0xc9, 0x46, 0x2a, 0xba, 1, 0, 0, 0}, 16));
    n = bl1_scan_rsp(a, mac, "TIDRADIO KIT"); OK(n == 29 && a[0] == 14 && a[15] == 13 && a[16] == 9 && !memcmp(a + 17, "TIDRADIO KIT", 12) && !memcmp(a + 9, mac, 6));
    n = bl1_scan_rsp(a, mac, "a name that is far too long"); OK(n == 31 && a[16] == 8);
    // GATT table
    int m1 = walk(bl1_profile, sizeof bl1_profile, 1, k1); OK(m1 > 0);
    if (c > 1) {
        FILE *f = fopen(v[1], "rb"); static uint8_t d[1 << 20]; size_t dn = f ? fread(d, 1, sizeof d, f) : 0, at0 = 0; if (f) fclose(f);
        while (at0 + 23 < dn && memcmp(d + at0, bl1_profile, 23)) at0++;
        OK(at0 + 23 < dn);
        int m2 = at0 + 1100 < dn ? walk(d + at0, 1024, 0, k2) : -1;
        OK(m1 == m2 && !memcmp(k1, k2, (size_t)m1)); printf("compared with the stock table: %d bytes\n", m2);
    }
    printf("core: %d checks, %d failed\n", count, bad);
    return bad != 0;
}
