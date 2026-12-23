// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// The GATT table, in the SDK's binary form: length, flags, handle, UUID, value; all little-endian.
// Every stock entry keeps its stock handle. The KISS service sits in the gap the stock table leaves before 0x80.
#ifndef BL1_PROFILE_H
#define BL1_PROFILE_H
#include <stdint.h>

#define BL1_KISS_UUID(n) 0xbb, 0x68, 0x1f, 0x96, 0xb0, 0x01, 0x49, 0xae, 0xc9, 0x46, 0x2a, 0xba, n, 0, 0, 0

enum { P_READ = 0x02, P_WRITE_NR = 0x04, P_WRITE = 0x08, P_NOTIFY = 0x10 };
#define F_DYNAMIC 0x0100                // handled by our read and write callbacks
#define F_UUID128 0x0200
#define LE(v) (v) & 0xff, (v) >> 8
#define SVC(h, u) LE(10), LE(P_READ), LE(h), LE(0x2800), LE(u)
#define CHR(h, p, u) LE(13), LE(P_READ), LE(h), LE(0x2803), p, LE((h) + 1), LE(u)
#define VAL(h, f, u) LE(8), LE(f), LE(h), LE(u)
#define CCC(h) LE(10), LE(P_READ | P_WRITE | F_DYNAMIC), LE(h), LE(0x2902), 0, 0
#define KISS_SVC(h) LE(24), LE(P_READ), LE(h), LE(0x2800), BL1_KISS_UUID(1)
#define KISS_CHR(h, p, n) LE(27), LE(P_READ), LE(h), LE(0x2803), p, LE((h) + 1), BL1_KISS_UUID(n)
#define KISS_VAL(h, f, n) LE(22), LE((f) | F_UUID128), LE(h), BL1_KISS_UUID(n)

enum {
    H_NAME = 0x03, H_BATT_CCC = 0x11,
    H_FF01 = 0x14, H_FF01_CCC = 0x15, H_FF02 = 0x17, H_FF21 = 0x19, H_FF21_CCC = 0x1a, H_FF22 = 0x1c,
    H_KISS_TX = 0x1f, H_KISS_RX = 0x21, H_KISS_RX_CCC = 0x22,
    H_AE01 = 0x82, H_AE02 = 0x84, H_AE02_CCC = 0x85,
};

static const uint8_t bl1_profile[] = {
    SVC(0x01, 0x1800), CHR(0x02, P_READ | P_WRITE, 0x2a00), VAL(H_NAME, P_READ | P_WRITE | F_DYNAMIC, 0x2a00),
    SVC(0x04, 0x1801), CHR(0x05, P_READ | P_WRITE, 0x2b00), VAL(0x06, P_READ | P_WRITE | F_DYNAMIC, 0x2b00),
    SVC(0x07, 0x180a), CHR(0x08, P_READ, 0x2a24), VAL(0x09, P_READ, 0x2a24),
                       CHR(0x0a, P_READ, 0x2a26), VAL(0x0b, P_READ, 0x2a26),
                       CHR(0x0c, P_READ, 0x2a29), VAL(0x0d, P_READ, 0x2a29),
    SVC(0x0e, 0x180f), CHR(0x0f, P_READ | P_NOTIFY, 0x2a19), VAL(0x10, P_READ | P_NOTIFY, 0x2a19), CCC(H_BATT_CCC),
    SVC(0x12, 0xff00), CHR(0x13, P_NOTIFY, 0xff01), VAL(H_FF01, P_NOTIFY, 0xff01), CCC(H_FF01_CCC),
                       CHR(0x16, P_WRITE | P_WRITE_NR, 0xff02), VAL(H_FF02, P_WRITE | P_WRITE_NR | F_DYNAMIC, 0xff02),
                       CHR(0x18, P_NOTIFY, 0xff21), VAL(H_FF21, P_NOTIFY, 0xff21), CCC(H_FF21_CCC),
                       CHR(0x1b, P_WRITE, 0xff22), VAL(H_FF22, P_WRITE | F_DYNAMIC, 0xff22),
    KISS_SVC(0x1d),    KISS_CHR(0x1e, P_WRITE | P_WRITE_NR, 2), KISS_VAL(H_KISS_TX, P_WRITE | P_WRITE_NR | F_DYNAMIC, 2),
                       KISS_CHR(0x20, P_NOTIFY, 3), KISS_VAL(H_KISS_RX, P_NOTIFY, 3), CCC(H_KISS_RX_CCC),
    SVC(0x80, 0xae00), CHR(0x81, P_WRITE_NR, 0xae01), VAL(H_AE01, P_WRITE_NR | F_DYNAMIC, 0xae01),
                       CHR(0x83, P_NOTIFY, 0xae02), VAL(H_AE02, P_NOTIFY, 0xae02), CCC(H_AE02_CCC),
    0, 0,
};
#endif
