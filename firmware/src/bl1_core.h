// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// The BL-1's settings, AT commands and adverts. Portable C with no SDK calls, so tests/test_core.c can run it on a PC.
#ifndef BL1_CORE_H
#define BL1_CORE_H
#include <stddef.h>
#include <stdint.h>

#define BL1_KISS_VERSION "0.0.0-dev"                         // apply.py puts the release's version here
#define BL1_STOCK_VERSION "TID BLE SLAVE Module Ver1007 "   // what AT+GMR says; TIDRADIO's app may look at it
#define BL1_DEFAULT_NAME "TIDRADIO KIT"
#define BL1_DEFAULT_CODE 7                                  // 115200
#define BL1_DEFAULT_KISS_BAUD 115200
#define BL1_DEFAULT_AUTO_OFF 60                             // minutes without a connection
#define BL1_NAME_MAX 31
#define BL1_REPLY_MAX 128
#define BL1_ADV_MAX 31

struct bl1_cfg {
    uint8_t baud_code;                  // the stock rate, in the stock firmware's own codes
    uint8_t battery;                    // percent, set before bl1_at()
    uint8_t auto_off;                   // minutes without a connection before it switches off, 0 = never
    uint32_t kiss_baud;                 // rate used while a KISS app is connected
    uint32_t read_at;                   // from AT+KISSREAD=
    char name[BL1_NAME_MAX + 1];        // the name in use
    char new_name[BL1_NAME_MAX + 1];    // from AT+NAME=, in use after a reset as on the stock firmware
};
enum { BL1_SAVE_BAUD = 1, BL1_SAVE_NAME = 2, BL1_SAVE_KISS = 4, BL1_RESET = 8, BL1_READ = 16, BL1_SAVE_AUTO_OFF = 32 };
#define BL1_FLASH_SIZE 0x80000
#define BL1_PAGE 4096                   // what one AT+KISSREAD= returns, followed by its CRC16 (low byte first)

uint32_t bl1_baud(uint8_t code);
int bl1_kiss_baud_ok(uint32_t baud);
int bl1_auto_off_ok(uint32_t minutes);
int bl1_idle_over(uint32_t idle_ms, uint8_t minutes);               // time to switch off?
uint16_t bl1_crc16(uint16_t crc, const uint8_t *p, size_t n);      // CCITT, start with 0
// Handle one write to FF22. Returns the reply's length; *todo gets BL1_SAVE_* and BL1_RESET bits.
size_t bl1_at(struct bl1_cfg *c, const uint8_t *req, size_t n, uint8_t out[BL1_REPLY_MAX], unsigned *todo);
size_t bl1_adv(uint8_t out[BL1_ADV_MAX]);
size_t bl1_scan_rsp(uint8_t out[BL1_ADV_MAX], const uint8_t mac[6], const char *name);
#endif
