// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// One command added to JieLi's Bluetooth update loader, so that it can also back up the flash. It only reads.
// RCSP command 0xF0: address (4 bytes, big-endian), length (1 to 240). The reply holds the bytes as they are in the flash.
// Length 0: is the 4 KiB from that address blank? The reply is one byte, 1 or 0.
// tools/mkbackup.py appends this to the loader and puts its address in the loader's command table; every other command goes on to
// the loader's own handler. Position-independent: no data, and the loader's functions are called at fixed addresses.
typedef unsigned char u8;
typedef unsigned int u32;
#define HANDLER ((void (*)(void *, u32, u32, u8 *, u32))0x1E03BA0)
#define REPLY   ((int (*)(u32 op, u32 status, u32 sn, const u8 *data, u32 len))0x1E01708)
#define READ    ((int (*)(void *buf, u32 addr, u32 len))0x7F00)     // runs from RAM, with the flash cache held off
void start(void *priv, u32 op, u32 sn, u8 *p, u32 len)
{
    u32 b[60], a, n, i, k, blank = 1;
    if (op != 0xF0) { HANDLER(priv, op, sn, p, len); return; }
    a = len == 5 ? (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3] : ~0u;
    n = len == 5 ? p[4] : 0;
    if (a >= 0x80000 || n > sizeof b || a + (n ? n : 4096) > 0x80000) { REPLY(op, 3, sn, 0, 0); return; }    // parameter error
    if (n) { READ(b, a, n); REPLY(op, 0, sn, (const u8 *)b, n); return; }
    for (i = 0; i < 4096 && blank; i += 128) {
        READ(b, a + i, 128);
        for (k = 0; k < 32; k++) if (b[k] != ~0u) blank = 0;
    }
    REPLY(op, 0, sn, (const u8 *)&blank, 1);
}
