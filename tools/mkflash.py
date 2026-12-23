#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Make a flash image for one BL-1, for bl1write.py: a packaged firmware (jl_isd.bin), encrypted with that unit's chip key,
# with the unit's own Bluetooth address area kept. The settings area is blank, so the name and speeds are the defaults.
# Works on files only. Usage: mkflash.py BACKUP.bin jl_isd.bin NEW.bin     (NEW holds unit data: keep it private, like the dump)
import sys
from jlimage import area, entry, sections, stream, xor
def find(d):
    keys = {bytes(stream(k, 29)[16:]): k for k in range(0x10000)}
    for base in range(0, len(d) - 32, 256):
        k = keys.get(xor(d[base + 16:base + 29], b"app_area_head"))
        if k is not None and entry(area(d, base, base + 32, k))[0]: return base, k
    sys.exit("application area not found")
def entries(d, base, key):
    head = area(d, base, base + 0x400, key); r = {}
    for o in range(32, 0x400, 32):
        e = entry(head[o:o + 32])
        if not e[0]: break
        r[e[6]] = e[2], e[3]
    return r
def build(old, fw):
    (ob, ok), (nb, nk) = find(old), find(fw); oe, ne = entries(old, ob, ok), entries(fw, nb, nk)
    if len(old) != 0x80000: sys.exit("the backup isn't 512 KiB")
    if oe["BTIF"] != ne["BTIF"]: sys.exit("the firmware expects the Bluetooth address elsewhere: %x, not %x" % (ne["BTIF"][0], oe["BTIF"][0]))
    vm, _ = ne["VM"]
    try: o, size, _ = sections(fw, nb, nk)[-1]
    except ValueError: sys.exit("the firmware file is cut short")
    size += o; body = area(fw, nb, nb + size, nk)
    if nb + size > vm or len(fw) > vm: sys.exit("the firmware overlaps its settings area")
    if len(body) != size: sys.exit("the firmware file is cut short")
    new = bytearray(old); end = oe["BTIF"][0]; new[:end] = b"\xff" * end; new[:nb] = fw[:nb]
    new[nb:nb + size] = area(body, 0, size, ok)         # the cipher is an XOR, so the same function encrypts
    new[0x3E000:end] = old[0x3E000:end]                 # bl1write.py leaves everything from 0x3E000 to 0x40000 alone
    return bytes(new)
if __name__ == "__main__":
    if len(sys.argv) != 4: sys.exit("usage: mkflash.py BACKUP.bin jl_isd.bin NEW.bin")
    new = build(open(sys.argv[1], "rb").read(), open(sys.argv[2], "rb").read())
    open(sys.argv[3], "wb").write(new); print("%s: %d bytes" % (sys.argv[3], len(new)))
