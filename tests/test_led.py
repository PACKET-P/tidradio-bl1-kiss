#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# tools/bl1led.py against the fake bridge. Usage: test_led.py LOADER_DIR
import os, subprocess, sys
import test_dump as t
sys.path.insert(0, os.path.join(t.HERE, "..", "tools")); import bl1led
class Fake(t.Fake):                     # keeps each upload and each jump in order
    def __init__(self, o): super().__init__(o); self.jumps = []; self.seen = {}
    def ok(self, d=b"", st=0):
        if self.ops and self.ops[-1] == 0xFB08 and self.jump >= 0x2000: self.jumps.append(bytes(self.ram.get(self.jump, b"")))
        super().ok(d, st)
def main():
    bad = []
    # the scrambling is right if JieLi's own loader comes out as plain code with its known texts
    x = open(os.path.join(t.LOADERS, "bd19loader.bin"), "rb").read(); y = b"".join(bl1led.scramble(x[o:o + 512]) for o in range(0, len(x), 512))
    if b"device open error" not in y or y[:4] != bytes.fromhex("78f30700"): bad.append("scramble")
    P = {(p, l): open(os.path.join(t.HERE, "..", "ramtest", "pa%d-%d.pin" % (p, l)), "rb").read().ljust(512, b"\0") for p in (1, 2) for l in (0, 1, 2)}
    for ven, code in (("BD19", 0), ("BR25", 1)):
        f = Fake(dict(ven=ven)); f.start()
        p = subprocess.run([sys.executable, os.path.join(t.HERE, "..", "tools", "bl1led.py"), "--port", f.port, "--loaders", t.LOADERS, "--rounds", "2", "--speed", "0"],
                           capture_output=True, text=True, timeout=50)
        if p.returncode != code: bad.append("%s exit %d\n%s%s" % (ven, p.returncode, p.stdout, p.stderr))
        if set(f.ops) - t.READ_OK: bad.append("commands")
        if code: bad += [] if f.ops == [0x12] else ["went past the inquiry"]
        else:
            want = ([P[1, 1], P[1, 0]] * 6 + [P[1, 2]] + [P[2, 1], P[2, 0]] * 25 + [P[2, 2]]) * 2
            if [bl1led.scramble(j) for j in f.jumps[:-1]] != want: bad.append("sequence")
            if f.jump != 0x2000 or f.jumps[-1] != x[:512] or f.ops[-1] != 0xFC0C: bad.append("loader and restart at the end")
    print("led tests passed" if not bad else "LED TESTS FAILED: %s" % bad); sys.exit(bool(bad))
if __name__ == "__main__": main()
