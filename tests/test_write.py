#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# tools/bl1write.py against the fake bridge. Usage: test_write.py LOADER_DIR
import os, random, subprocess, sys, tempfile, threading
import test_dump as t
SIZE = 1 << 19; R = random.Random(2)
def rnd(n): return R.getrandbits(8 * n).to_bytes(n, "big")
STOCK = bytearray(b"\xff" * SIZE); STOCK[:0x25900] = rnd(0x25900); STOCK[16:22] = b"AC632N"; STOCK[0x26900:0x27000] = rnd(0x700); STOCK[0x3EF00:0x3EF10] = rnd(16)
STOCK = bytes(STOCK)
def ch(img, a, b): return img[:a] + b + img[a + len(b):]
LATER = ch(STOCK, 0x27100, b"settings")                        # the settings moved on since the backup
OTHER = ch(ch(ch(STOCK, 0x5000, rnd(0x3000)), 0x3EF00, bytes(16)), 0x50000, b"x" * 5000)
OTHERK = ch(OTHER, 0x3EF00, STOCK[0x3EF00:0x3EF10])            # what it should become: the address stays
ID = bytes.fromhex("856013")
CASES = {   # name: (fake options, flash, args, exit, text, flash afterwards, erases or None)
    "dry":       ({}, LATER, ["test"], 0, "dry run", LATER, 0),
    "test":      ({}, LATER, ["test", "--commit"], 0, "identical to before", LATER, 3),
    "retry":     (dict(badpage=5), STOCK, ["test", "--commit"], 0, "try 1", STOCK, 4),
    "glitch":    (dict(glitch=1), STOCK, ["test", "--commit"], 0, "VERIFIED", STOCK, 3),
    "noerase":   (dict(noerase=True), STOCK, ["test", "--commit"], 1, "could not be written", None, 4),
    "stuckpage": (dict(stuckpage=True), STOCK, ["test", "--commit"], 1, "--attached", ch(STOCK, 0x60000, b"\xff"), 3),
    "otherfw":   ({}, OTHERK, ["test", "--commit"], 1, "nothing written", OTHERK, 0),
    "notempty":  ({}, ch(STOCK, 0x60010, b"x"), ["test", "--commit"], 1, "isn't empty", ch(STOCK, 0x60010, b"x"), 0),
    "wrongid":   (dict(fid=b"\x5e\x60\x13"), STOCK, ["test", "--commit"], 1, "not the BL-1", STOCK, 0),
    "br25":      (dict(ven="BR25", fid=b"\x5e\x60\x13"), STOCK, ["test", "--commit"], 1, "not the BL-1", STOCK, 0),
    "image":     ({}, STOCK, ["image", "other", "--commit"], 0, "VERIFIED", OTHERK, 5),
    "restore":   ({}, OTHERK, ["image", "stock", "--commit"], 0, "VERIFIED", STOCK, 5),
    "attached":  (dict(prod="LOADER", used=True), OTHERK, ["image", "stock", "--commit", "--attached"], 0, "VERIFIED", STOCK, 5),
}
def case(name, d, res):
    o, flash, args, code, text, want, erases = CASES[name]; f = t.Fake(dict(dict(ven="BD19", fid=ID, writable=True), **o)); f.flash = flash; f.start()
    a = [args[0], d + "/stock"] + [d + "/" + x if x in ("other", "stock") else x for x in args[1:]]; dd = os.path.join(d, name); os.mkdir(dd)
    p = subprocess.run([sys.executable, os.path.join(t.HERE, "..", "tools", "bl1write.py")] + a + ["--port", f.port, "--loaders", t.LOADERS],
                       capture_output=True, text=True, timeout=55, env=dict(os.environ, BL1_DUMPS=dd)); out = p.stdout + p.stderr; why = []
    if p.returncode != code: why.append("exit %d" % p.returncode)
    if text not in out: why.append("no %r" % text)
    if want is not None and f.flash != want: why.append("flash is wrong")
    n = sum(op == 0xFB01 for op, _ in f.writes)
    if n != erases: why.append("%d erases" % n)
    if any(0x3E000 <= x < 0x40000 for _, x in f.writes): why.append("wrote the address area")
    if set(f.ops) - t.READ_OK - {0xFB01, 0xFB04}: why.append("other commands")
    if code and 0xFC0C in f.ops: why.append("restarted after a failure")
    if "nothing written" not in out and "not the BL-1" not in out and [open(os.path.join(dd, x), "rb").read() for x in os.listdir(dd)] != [flash]: why.append("before-image")
    res[name] = why; print("%-10s %s" % (name, "ok" if not why else "FAILED: %s\n%s" % (", ".join(why), out)), flush=True)
def main():
    with tempfile.TemporaryDirectory() as d:
        for n, c in (("stock", STOCK), ("other", OTHER)): open(d + "/" + n, "wb").write(c)
        res = {}; ts = [threading.Thread(target=case, args=(n, d, res)) for n in CASES]
        for x in ts: x.start()
        for x in ts: x.join()
    ok = len(res) == len(CASES) and not any(res.values()); print("write tests passed" if ok else "WRITE TESTS FAILED"); sys.exit(not ok)
if __name__ == "__main__": main()
