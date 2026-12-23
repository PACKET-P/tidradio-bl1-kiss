#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Break a Bluetooth update on purpose, and see whether the BL-1 can still be updated afterwards. THIS WRITES THE FLASH: only for a unit that
# can be restored over the wires. Usage: breakcheck.py MAC FILE.ufw WHAT...     WHAT, in this order of work:
#   load:N     stage 1, cut the link after N blocks       load       stage 1, complete
#   cut:N      stage 2, cut the link after N answers (7 or 8 is while it erases)      cut:end   after the last block, before the result
#   mute:N,M   stage 2, leave out answers N and M, and finish it, with another try if need be
import sys, time; sys.path.insert(0, __file__.rsplit("/", 1)[0] + "/../../tools")
import bleupdate as u
mac, image = sys.argv[1], open(sys.argv[2], "rb").read()
class Cut(Exception): pass
class Broken(u.Rcsp):
    cut, mute, n = None, (), 0
    def send(self, flags, op, body, chunk=240):
        if op == 0xE5 and not flags & 0x80:
            self.n += 1
            if self.n in self.mute: self.mute = [m for m in self.mute if m != self.n]; Broken.mute = self.mute; self.n -= 1; print("  answer %d left out" % (self.n + 1), flush=True); return
            if self.cut and 0 < self.cut < self.n: raise Cut
        if op == 0xE6 and self.cut == -1: raise Cut
        super().send(flags, op, body, chunk)
plain = u.Rcsp; u.Rcsp = Broken
for w in sys.argv[3:]:
    what, _, arg = w.partition(":"); t = time.time(); print("== " + w, flush=True); second = what != "load"
    Broken.cut = Broken.mute = None; Broken.mute = ()
    if what == "mute": Broken.mute = [int(x) for x in arg.split(",")]
    elif arg: Broken.cut = -1 if arg == "end" else int(arg)
    if w == "load": u.load(mac, image); time.sleep(3); continue
    if what == "mute": u.install(mac, image); print("  %.0f s" % (time.time() - t), flush=True); time.sleep(5); continue
    r = u.connect(mac, 12)
    try:
        s = u.stage(r, image, second)
        if s == 0: r.sn += 1; r.send(0xC0, 0xE7, bytes([r.sn & 255, 0])); time.sleep(1); print("UPDATED; restarting")
    except Cut: print("  link cut on purpose after %d answers" % (r.n - (Broken.cut > 0)))
    finally: r.close()
    print("  %.0f s" % (time.time() - t), flush=True); time.sleep(3)
