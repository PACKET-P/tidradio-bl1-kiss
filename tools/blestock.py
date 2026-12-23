#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Back up the flash of an unopened BL-1 over Bluetooth, whatever firmware it runs. It leaves the firmware alone, but stores the loader
# from mkbackup.py in the settings area and restarts into it. The BL-1 stays in that loader until a firmware is installed:
#   mkufw.py OUT.bin jl_isd.ufw NEW.ufw [--app OUT.bin]; bleupdate.py MAC NEW.ufw --commit --stage2      (--app: the one it had)
# Usage: blestock.py MAC BACKUP.ufw OUT.bin --commit [--loaded] [--end HEX]     --loaded: the loader is already running
# OUT holds the unit's address and keys: keep it private.
import argparse, os, queue, sys, time
from bleupdate import connect, load
N = 240
def read(r, todo, window=4):               # {address: bytes} for a list of (address, length); several requests under way at once
    todo = list(todo)[::-1]; wait, got = {}, {}; errors = 0
    while todo or wait:
        while todo and len(wait) < window:
            a, n = todo.pop(); r.sn = r.sn + 1 & 255; wait[r.sn] = (a, n)
            r.send(0xC0, 0xF0, bytes([r.sn]) + a.to_bytes(4, "big") + bytes([n]))
        f = r.frame(2)
        if f is None:                       # something was lost: ask for those again, one at a time
            errors += 1; window = 1; todo += list(wait.values()); wait = {}
            if errors > 5: raise IOError("no reply to the read command")
            continue
        if f[0] & 0x80 or f[1] != 0xF0 or f[2][1] not in wait: continue
        a, n = wait.pop(f[2][1])
        if f[2][0]: raise IOError("read command refused, status %d" % f[2][0])
        if len(f[2]) != (n or 1) + 2: raise IOError("wrong length at %06x" % a)
        got[a] = f[2][2:]
    return got
def main():
    a = argparse.ArgumentParser(); a.add_argument("mac"); a.add_argument("ufw"); a.add_argument("out"); a.add_argument("--commit", action="store_true")
    a.add_argument("--loaded", action="store_true"); a.add_argument("--end", default=0x80000, type=lambda s: int(s, 16))
    a.add_argument("--window", type=int, default=4); a = a.parse_args()
    if os.path.exists(a.out): sys.exit(a.out + " exists")
    if not a.commit: sys.exit("nothing done (add --commit)")
    if not a.loaded: load(a.mac, open(a.ufw, "rb").read()); time.sleep(3)
    r = connect(a.mac, 10); d = bytearray(b"\xff" * a.end); t = shown = time.time()
    try:
        used = [o for o, x in sorted(read(r, [(o, 0) for o in range(0, a.end, 4096)], a.window).items()) if not x[0]]      # length 0: is it blank?
        print("%d of %d sectors in use" % (len(used), a.end // 4096), flush=True)
        for i, s in enumerate(used):
            for o, x in read(r, [(o, min(N, s + 4096 - o)) for o in range(s, s + 4096, N)], a.window).items(): d[o:o + len(x)] = x
            if time.time() - shown > 10: shown = time.time(); print("  %d" % (i + 1), flush=True)
        for o, x in read(r, [(o, 64) for o in range(0, a.end, 0x5000)]).items():     # spot checks: the same bytes again
            if x != d[o:o + 64]: raise IOError("%06x reads differently the second time" % o)
    finally: r.close()
    with open(a.out, "wb", opener=lambda p, f: os.open(p, f, 0o600)) as f: f.write(d)
    print("%s: %d bytes in %.0f s" % (a.out, len(d), time.time() - t))
if __name__ == "__main__":
    try: main()
    except (IOError, queue.Empty) as e: sys.exit("FAILED: %s" % (e or "no answer"))
