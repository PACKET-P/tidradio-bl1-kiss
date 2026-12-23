#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Check and list a JieLi flash dump (AC632N and relatives): decode the entries, find the chip key, verify every CRC16.
# Works on files only. Usage: jlimage.py DUMP.bin [--extract DIR]
import os, struct, sys
def step(k): return ((k << 1) ^ 0x1021 if k & 0x8000 else k << 1) & 0xFFFF
T = []
for i in range(256):
    c = i << 8
    for _ in range(8): c = step(c)
    T.append(c)
def crc16(d):
    c = 0
    for b in d: c = ((c << 8) & 0xFFFF) ^ T[(c >> 8) ^ b]
    return c
def stream(k, n):
    r = bytearray()
    for _ in range(n): r.append(k & 0xFF); k = step(k)
    return r
def xor(a, b): return bytes(x ^ y for x, y in zip(a, b))
def area(d, base, end, key):            # fresh keystream every 32 bytes, keyed by the word address
    r = bytearray()
    for o in range(base, end, 32): r += xor(d[o:min(o + 32, end)], stream(key ^ ((o - base) >> 2) & 0xFFFF, 32))
    return bytes(r)
def entry(e):
    crc, dcrc, off, size, attr, _, idx = struct.unpack("<HHIIBBH", e[:16]); name = e[16:].split(b"\0")[0].split(b"\xff")[0]
    return (crc16(e[2:]) == crc, dcrc, off, size, attr, idx, name.decode("ascii", "replace"))
def sections(d, base, key):             # [(offset from base, size, entry)] up to the one marked last. All share one keystream
    r, o = [], 0
    while o + 32 <= len(d) - base:
        h = area(d, base, base + o + 32, key)[o:]; e = entry(h)
        if not e[0] or not any(h) or e[3] < 32 or base + o + e[3] > len(d): break
        r.append((o, e[3], e)); o += e[3]
        if e[5]: return r
    raise ValueError("the encrypted sections are cut short: %d found, none marked last" % len(r))
def main(a):
    d = open(a[0], "rb").read(); out = a[2] if len(a) == 3 and a[1] == "--extract" else None; bad = 0
    if out: os.makedirs(out, exist_ok=True)
    def show(base, o, e, img):
        nonlocal bad
        ok, dcrc, off, size, attr, idx, name = e; body = img[off:off + size]; good = len(body) == size and crc16(body) == dcrc; bad += not good
        print("%06x  %-16s at %06x  %7d bytes  attr %02x  CRC %s" % (o, name, base + off, size, attr, "ok" if good else "WRONG"))
        if out and good and "/" not in name: open(os.path.join(out, name), "wb").write(body)
    print("boot part"); n = 0
    for o in range(0x20, 0x400, 32):
        e = entry(xor(d[o:o + 32], stream(0xFFFF, 32)))
        if not e[0]: break
        n += 1
        if e[4] & 0x90: print("%06x  %-16s at %06x  attr %02x  (area)" % (o, e[6], e[2], e[4])); continue
        img = bytearray(d)
        if e[4] & 0x40:                     # the bootloader: a 16-byte header and a body, scrambled separately
            b, s = d[e[2]:e[2] + e[3]], stream(0xFFFF, e[3]); img[e[2]:e[2] + e[3]] = xor(b[:16], s) + xor(b[16:], s)
        show(0, o, e, bytes(img))
    keys = {bytes(stream(k, 29)[16:]): k for k in range(0x10000)}; hit = None
    for base in range(0, len(d) - 32, 256):
        k = keys.get(xor(d[base + 16:base + 29], b"app_area_head"))
        if k is not None and entry(area(d, base, base + 32, k))[0]: hit = base, k; break
    if not hit: sys.exit("application area not found")
    base, key = hit; print("application area at %06x, encrypted (chip key found)" % base)
    size = entry(area(d, base, base + 32, key))[3]; img = area(d, base, base + size, key); h = entry(img[:32])
    good = crc16(img[32:]) == h[1]; bad += not good; print("%06x  %-16s %d bytes  CRC %s" % (base, h[6], size, "ok" if good else "WRONG"))
    for o in range(32, 0x400, 32):
        e = entry(img[o:o + 32])
        if not e[0]: break
        if e[4] & 0x10 or e[2] + e[3] > len(img): print("%06x  %-16s at %06x  %7d bytes  attr %02x  (reserved area)" % (base + o, e[6], e[2], e[3], e[4])); continue
        show(base, base + o, e, img)
    try: more = sections(d, base, key)[1:]
    except ValueError as x: more = []; bad += 1; print(x)
    for o, n, e in more:
        good = crc16(area(d, base, base + o + n, key)[o + 32:]) == e[1]; bad += not good
        print("%06x  %-16s %d bytes  attr %02x  CRC %s  (section after the application)" % (base + o, e[6], n, e[4], "ok" if good else "WRONG"))
    if out: open(os.path.join(out, "app_area.bin"), "wb").write(img)
    if not n: bad += 1; print("no boot entries decoded")
    print("all CRCs ok" if not bad else "%d PROBLEMS" % bad); return bool(bad)
if __name__ == "__main__":
    if len(sys.argv) not in (2, 4): sys.exit("usage: jlimage.py DUMP.bin [--extract DIR]")
    sys.exit(main(sys.argv[1:]))
