#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Make the package that lets a BL-1 be backed up over Bluetooth: only JieLi's update loader, taken from our build's jl_isd.ufw, with a
# read command added (loader/readflash.c). It holds no firmware, so it needs no chip key. Works on files only.
# Usage: mkbackup.py jl_isd.ufw BACKUP.ufw
import os, struct, sys
from jlimage import crc16
from mkufw import dx, files
NAME, SLOT, OLD, BASE = b"ble_app_ota.bin", 0xB758, 0x1E03BA0, 0x1E00000     # where the loader keeps its command handler
SUM, SIZE = 33500, 67104                    # the one loader this is made for (SDK v2.3.0): CRC16 and length
CODE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "loader", "readflash.pin")
def patch(l, code):
    if len(l) != SIZE or crc16(l) != SUM or l[SLOT:SLOT + 4] != struct.pack("<I", OLD): raise ValueError("another version of the loader")
    return l[:SLOT] + struct.pack("<I", BASE + len(l)) + l[SLOT + 4:] + code + b"\0" * (-len(code) % 32)
def head(h): return struct.pack("<H", crc16(h[2:])) + h[2:]
def ota(o, code):                           # ota.bin: 32-byte entries (CRC, data CRC, offset, size, attributes, number, name), then the loaders
    n = struct.unpack_from("<I", o, 4)[0] // 32; es, body = b"", b""; found = 0
    for i in range(n):
        e = o[32 * i:32 * i + 32]; crc, off, size = struct.unpack_from("<2xHII", e); d = o[off:off + size]
        if crc16(e[2:]) != struct.unpack_from("<H", e)[0] or crc16(d) != crc: raise ValueError("ota.bin: CRC")
        if e[16:].rstrip(b"\0") == NAME:
            h, l = d[:32], patch(d[32:], code); found += 1
            d = head(h[:2] + struct.pack("<HI", crc16(l), len(l)) + h[8:]) + l
        es += head(e[:2] + struct.pack("<HII", crc16(d), 32 * n + len(body), len(d)) + e[12:]); body += d
    if found != 1: raise ValueError("no Bluetooth loader in ota.bin")
    return es + body
def build(u, code):
    h, fs = files(u); name, off, size, crc, e = [f for f in fs if f[0] == "ota.bin"][0]
    o = ota(u[off:off + size], code); o += b"\xff" * (-len(o) % 32)
    e = dx(bytes([e[0], 0, 0, 0]) + struct.pack("<H", crc16(o)) + e[6:8] + struct.pack("<III", 0x400, len(o), len(o)) + e[20:])
    h = h[:2] + struct.pack("<HIH", crc16(e), 0x400 + len(o), 1) + h[10:]
    return dx(struct.pack("<H", crc16(h[2:])) + h[2:]) + e + b"\xff" * (0x400 - 64 - 80) + o
if __name__ == "__main__":
    if len(sys.argv) != 3: sys.exit("usage: mkbackup.py jl_isd.ufw BACKUP.ufw")
    n = build(open(sys.argv[1], "rb").read(), open(CODE, "rb").read()); files(n); open(sys.argv[2], "wb").write(n)
    print("%s: %d bytes" % (sys.argv[2], len(n)))
