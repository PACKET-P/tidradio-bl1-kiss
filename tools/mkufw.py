#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Encrypt a Bluetooth update package (jl_isd.ufw, built without a key) with one BL-1's chip key: the BL-1 refuses a package with
# another key ("wrong key", before anything is written). Works on files only.
# Usage: mkufw.py BACKUP.bin jl_isd.ufw NEW.ufw [--app DUMP.bin]
#   BACKUP is the unit as it is now. Its boot part goes into the package: the loader then leaves the chip's boot part alone, so an
#   interrupted update can't damage it. --app: the application of a dump of the same unit (to restore stock), not the package's.
# Layout: 0x40-byte header (CRC of the rest +0, CRC of the scrambled entries +2, file length +4, entry count +8), then 0x50-byte
# entries (CRC of the padded data +4, offset +8, size +12, padded size +16, name +64), each scrambled with key FFFF.
import struct, sys
from jlimage import area, crc16, sections, stream, xor
from mkflash import find, entries
def dx(d): return xor(d, stream(0xFFFF, len(d)))
def files(u):
    h = dx(u[:64]); n = struct.unpack_from("<H", h, 8)[0]
    if struct.unpack_from("<H", h)[0] != crc16(h[2:]) or struct.unpack_from("<I", h, 4)[0] != len(u): raise ValueError("not a complete .ufw")
    if struct.unpack_from("<H", h, 2)[0] != crc16(u[64:64 + 80 * n]): raise ValueError("directory CRC")
    r = []
    for i in range(n):
        e = dx(u[64 + 80 * i:144 + 80 * i]); crc, off, size = struct.unpack_from("<4xHxxII", e); name = e[64:].split(b"\0")[0].decode()
        r.append((name, off, size, crc, e))
    return h, r
def boot(d, unit):                      # the unit's boot part in front of d's application
    b, _ = find(d); ub, _ = find(unit)
    if b != ub or d[:64] != unit[:64]: raise ValueError("the unit has another boot loader")    # flash header and uboot entry
    return unit[:b] + d[b:]
def replace(u, new):                    # rebuild the package with new flash.bin; the variants for other chips are left out
    h, fs = files(u); fs = [f for f in fs if not (f[0].startswith("flash") and f[0][5:] != ".bin")]
    off = min(f[1] for f in fs); body, es = b"", b""
    for name, o, size, crc, e in fs:
        d = u[o:o + struct.unpack_from("<I", e, 16)[0]]     # with its padding
        if name == "flash.bin": d = new + b"\xff" * (-len(new) % 64); size = len(new)
        e = e[:4] + struct.pack("<H", crc16(d)) + e[6:8] + struct.pack("<III", off + len(body), size, len(d)) + e[20:]
        es += dx(e); body += d + b"\xff" * (-len(d) % 32)
    head = es + b"\xff" * (off - 64 - len(es)); h = struct.pack("<IH", 64 + len(head) + len(body), len(fs)) + h[10:]
    h = struct.pack("<H", crc16(es)) + h; return dx(struct.pack("<H", crc16(h)) + h) + head + body
def rekey(u, key, unit=None):
    u = bytearray(u); h, fs = files(u); done = 0
    for i, (name, off, size, crc, e) in enumerate(fs):
        if not (name.startswith("flash") and name.endswith(".bin")): continue
        d = u[off:off + size]
        if crc16(d) != crc: raise ValueError(name + ": CRC")
        b, k = find(bytes(d)); o, n, _ = sections(d, b, k)[-1]; n += o    # the loader checks every section
        d[b:b + n] = area(area(d, b, b + n, k), 0, n, key)
        if unit and name == "flash.bin": d = boot(bytes(d), unit)
        u[off:off + size] = d
        u[64 + 80 * i:144 + 80 * i] = dx(e[:4] + struct.pack("<H", crc16(d)) + e[6:]); done += 1
    if not done: raise ValueError("no flash image in the package")
    h = h[:2] + struct.pack("<H", crc16(u[64:64 + 80 * len(fs)])) + h[4:]; u[:64] = dx(struct.pack("<H", crc16(h[2:])) + h[2:])
    return bytes(u)
if __name__ == "__main__":
    a = sys.argv[1:]; app = None
    if a[3:4] == ["--app"] and len(a) == 5: app = open(a.pop(), "rb").read(); a.pop()
    if len(a) != 3: sys.exit("usage: mkufw.py BACKUP.bin jl_isd.ufw NEW.ufw [--app DUMP.bin]")
    unit = open(a[0], "rb").read(); u = open(a[1], "rb").read(); b, key = find(unit)
    if app:
        ab, ak = find(app); o, n, _ = sections(app, ab, ak)[-1]
        if ak != key: sys.exit("the dump is of another chip")
        new = replace(u, boot(app[:entries(app, ab, ak)["VM"][0]], unit))
    else: new = rekey(u, key, unit)
    files(new); open(a[2], "wb").write(new); print("%s: %d bytes" % (a[2], len(new)))
