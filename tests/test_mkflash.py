# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# mkflash.py on a real dump: packaging the stock firmware for its own unit must give the stock firmware back.
import sys; sys.path.insert(0, "../tools")
from mkflash import build, find, entries
from jlimage import sections
d = open(sys.argv[1], "rb").read(); base, key = find(d); e = entries(d, base, key)
o, z, _ = sections(d, base, key)[-1]; end = base + o + z; n = build(d, d[:end]); vm, bt = e["VM"][0], e["BTIF"][0]
ok = n[:end] == d[:end] and set(n[vm:0x3E000]) == {255} and n[0x3E000:] == d[0x3E000:] and len(n) == len(d)
print("mkflash:", "ok" if ok else "FAILED"); sys.exit(not ok)
