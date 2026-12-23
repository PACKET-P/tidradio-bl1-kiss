# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# mkbackup.py on a real build: the package holds only ota.bin, every CRC in it is right, and only the command table changed in the loader.
import struct, sys; sys.path.insert(0, "../tools")
import mkbackup as m
from jlimage import crc16
u = open(sys.argv[1], "rb").read(); code = open(m.CODE, "rb").read(); p = m.build(u, code); _, fs = m.files(p)
def loaders(o):
    r = {}
    for i in range(struct.unpack_from("<I", o, 4)[0] // 32):
        e = o[32 * i:32 * i + 32]; c, dc, off, size = struct.unpack_from("<HHII", e); d = o[off:off + size]
        assert crc16(e[2:]) == c and crc16(d) == dc and len(d) == size; r[e[16:].rstrip(b"\0")] = d
    return r
name, off, size, crc, e = fs[0]; o = p[off:off + size]; a = loaders(o)
old = [u[f[1]:f[1] + f[2]] for f in m.files(u)[1] if f[0] == "ota.bin"][0]; b = loaders(old); d, d0 = a.pop(m.NAME), b.pop(m.NAME)
hc, lc, n, base = struct.unpack_from("<HHII", d); l, l0 = d[32:], d0[32:]; k = struct.unpack_from("<I", l, m.SLOT)[0] - base
ok = len(fs) == 1 and name == "ota.bin" and crc16(o) == crc and a == b and crc16(d[2:32]) == hc and crc16(l) == lc and n == len(l)
ok = ok and k == len(l0) and l[k:k + len(code)] == code and l[:m.SLOT] + l0[m.SLOT:m.SLOT + 4] + l[m.SLOT + 4:k] == l0 and len(d) <= 0x11000
print("mkbackup:", "ok" if ok else "FAILED"); sys.exit(not ok)
