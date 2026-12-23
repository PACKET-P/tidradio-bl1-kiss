# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# mkufw.py on a real build: every encrypted section must pass the checks the update loader makes, under the unit's own chip key.
import os, subprocess, sys; sys.path.insert(0, "../tools")
from jlimage import area, crc16, entry, sections
from mkflash import find, entries
from mkufw import files
def verify(ufw, key):                      # the loader's walk: header, CRC of the data, next header, until one is marked last
    u = open(ufw, "rb").read(); seen = 0
    for name, off, size, _, _ in files(u)[1]:
        if not (name.startswith("flash") and name.endswith(".bin")): continue
        d = u[off:off + size]
        b, _ = find(d)
        try: s = sections(d, b, key)
        except ValueError: return False
        if len(s) < 2 or any(crc16(area(d, b, b + o + z, key)[o + 32:]) != e[1] for o, z, e in s): return False
        seen += 1
    return seen > 0
find_vm = lambda d: entries(d, *find(d))["VM"][0]
dump, ufw, out = sys.argv[1:4]; d = open(dump, "rb").read(); key = find(d)[1]
subprocess.run([sys.executable, "../tools/mkufw.py", dump, ufw, out], check=True, stdout=subprocess.DEVNULL)
flash = lambda p: [open(p, "rb").read()[o:o + z] for n, o, z, _, _ in files(open(p, "rb").read())[1] if n == "flash.bin"][0]
ok = flash(out)[:0x1400] == d[:0x1400] and verify(out, key) and not verify(ufw, key) and verify(ufw, 0xFFFF)
subprocess.run([sys.executable, "../tools/mkufw.py", dump, ufw, out, "--app", dump], check=True, stdout=subprocess.DEVNULL)
f = flash(out); ok = ok and verify(out, key) and f == d[:len(f)] and len(f) == find_vm(d)      # stock, back out of the package
p = open(out, "rb").read(); ok = ok and all(crc16(p[o:o + int.from_bytes(e[16:20], "little")]) == c for n, o, z, c, e in files(p)[1])
print("mkufw:", "ok" if ok else "FAILED"); sys.exit(not ok)
