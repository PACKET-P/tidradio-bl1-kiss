#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# tools/bl1dump.py against a fake bridge and chip on a pty. Usage: test_dump.py LOADER_DIR
import os, pty, random, re, struct, subprocess, sys, tempfile, threading, tty
HERE = os.path.dirname(os.path.abspath(__file__)); LOADERS = sys.argv[1] if len(sys.argv) > 1 else ""
READ_OK = {0x12, 0xFB06, 0xFB08, 0xFC0A, 0xFC0B, 0xFC0C, 0xFD05}
CASES = {   # name: (options, exit status, text expected)
    "bd19":       (dict(ven="BD19"), 0, "MATCH"),
    "br25":       (dict(ven="BR25"), 0, "MATCH"),
    "transient":  (dict(ven="BD19", glitch=2), 0, "MATCH"),
    "differ":     (dict(ven="BD19", noise=True), 1, "PASSES DIFFER"),
    "readfail":   (dict(ven="BR25", dead=0x8000), 1, "read at 0x8000"),
    "unknown":    (dict(ven="BR28"), 1, "nothing was sent"),
    "notrom":     (dict(ven="BD19", prod="DEVICE"), 1, "not in the ROM"),
    "noack":      (dict(ven="BD19", state=3), 1, "never took the key"),
    "oldbridge":  (dict(ven="BD19", old=True), 1, "DM-36's firmware"),
    "hostused":   (dict(ven="BD19", used=True), 1, "replug the bridge"),
    "badid":      (dict(ven="BD19", fid=b"\xff\xff\xff"), 1, "unexpected flash id"),
    "norestart":  (dict(ven="BD19", noreset=True), 0, "MATCH"),
}
class Fake(threading.Thread):
    def __init__(self, o):
        super().__init__(daemon=True); self.o = o; self.m, self.sl = pty.openpty(); tty.setraw(self.sl); tty.setraw(self.m)
        self.port = os.ttyname(self.sl); self.ops = []; self.ram = {}; self.up = False; self.n = 0; self.writes = []
        self.flash = random.Random(1).getrandbits(1 << 21).to_bytes(1 << 18, "big")
    def rd(self, n):
        b = b""
        while len(b) < n: b += os.read(self.m, n - len(b))
        return b
    def w(self, b):
        while b: b = b[os.write(self.m, b):]
    def run(self):
        o = self.o; polls = 0
        while True:
            try: c = self.rd(1)
            except OSError: return
            if c == b"P": self.w(b"JLB2")
            elif c == b"D": self.w(bytes([o.get("used", 0), 5 if self.up else 0]) + bytes(8))
            elif c == b"A" and not o.get("old"): self.rd(1); polls = 0; self.w(b"\0")
            elif c == b"a" and not o.get("old"):
                polls += 1; s = 1 if polls < 4 else o.get("state", 2); self.up = s == 2; self.w(bytes([s, s == 2]))
            elif c == b"x": self.w(b"\0")
            elif c == b"G": self.w(struct.pack("<I", 9) + b"fake log\n")
            elif c == b"S": self.scsi()
    def ok(self, d=b"", st=0): self.w(struct.pack("<BI", st, len(d)) + d)
    def scsi(self):
        cdb = self.rd(16); d = self.rd(1)[0]; n, = struct.unpack("<I", self.rd(4)); out = self.rd(n) if d == 2 else b""; o = self.o
        op = cdb[0] if cdb[0] == 0x12 else cdb[0] << 8 | cdb[1]; self.ops.append(op); rep = struct.pack(">H", op)
        if op == 0x12: self.ok(b"\0\x80\2\2\x1f\0\0\0" + o["ven"].ljust(8).encode() + o.get("prod", "UBOOT1.00").ljust(16).encode() + b"1.00")
        elif op == 0xFB06:
            a, k = struct.unpack(">IH", cdb[2:8]); crc = 0
            for b in out:
                crc ^= b << 8
                for _ in range(8): crc = (crc << 1 ^ (0x1021 if crc & 0x8000 else 0)) & 0xFFFF
            self.ram[a] = out; self.ok(st=0 if k == len(out) and struct.unpack("<H", cdb[9:11])[0] == crc else 1)
        elif op == 0xFB08: self.jump = struct.unpack(">I", cdb[2:6])[0]; self.ok(rep + bytes(14))
        elif op == 0xFC0A:                      # type 3, then the id, low byte first
            fid = o.get("fid", b"\x5e\x60\x12"); self.ok(rep + b"\3\0" + fid[::-1] + bytes(9))
        elif op == 0xFC0C: self.ok(rep + bytes(14)) if not o.get("noreset") else self.ok(st=1)
        elif op == 0xFD05:
            a, k = struct.unpack(">IH", cdb[2:8]); self.n += 1; r = bytearray(self.flash[a:a + k])
            if o.get("dead") == a or (o.get("glitch") and self.n in (100, 101)): return self.ok(st=1)
            if o.get("noise") and self.n == 700: r[5] ^= 1
            self.ok(bytes(r))
        elif op in (0xFB01, 0xFB04) and o.get("writable"): self.write(op, cdb, out)
        else: self.ok(st=1)
    def write(self, op, cdb, out):
        o = self.o; a, = struct.unpack(">I", cdb[2:6]); self.writes.append((op, a)); n = len(self.writes); f = self.flash
        if op == 0xFB01:
            if not o.get("noerase"): self.flash = f[:a] + b"\xff" * 4096 + f[a + 4096:]
        elif o.get("stuckpage") or n == o.get("badpage"): pass
        else: self.flash = f[:a] + bytes(x & y for x, y in zip(f[a:a + 256], out)) + f[a + 256:]
        self.ok(struct.pack(">H", op) + bytes(14) if op == 0xFB01 else b"")
def case(name, d, res):
    o, code, text = CASES[name]; f = Fake(o); f.start(); pre = os.path.join(d, name)
    p = subprocess.run([sys.executable, os.path.join(HERE, "..", "tools", "bl1dump.py"), pre, "--port", f.port, "--loaders", LOADERS],
                       capture_output=True, text=True, timeout=50); out = p.stdout + p.stderr; why = []
    if p.returncode != code: why.append("exit %d" % p.returncode)
    if text not in out: why.append("no %r" % text)
    if set(f.ops) - READ_OK: why.append("sent %s" % set(f.ops))
    if code == 0:
        blob = b"".join(f.ram[a] for a in sorted(f.ram)); fam = o["ven"].lower()
        if blob != open(os.path.join(LOADERS, fam + "loader.bin"), "rb").read(): why.append("loader not sent whole")
        if min(f.ram) != {"bd19": 0x2000, "br25": 0x12000}[fam] or f.jump != min(f.ram): why.append("load address")
        if any(open("%s-%d.bin" % (pre, i), "rb").read() != f.flash for i in (1, 2)): why.append("dump isn't the flash")
    if name in ("unknown", "notrom") and f.ops != [0x12]: why.append("went past the inquiry")
    res[name] = why; print("%-10s %s" % (name, "ok" if not why else "FAILED: %s\n%s" % (", ".join(why), out)), flush=True)
def main():
    with tempfile.TemporaryDirectory() as d:
        res = {}; ts = [threading.Thread(target=case, args=(n, d, res)) for n in CASES]
        for t in ts: t.start()
        for t in ts: t.join()
        # static: no erase, write or key command anywhere in the script
        src = open(os.path.join(HERE, "..", "tools", "bl1dump.py")).read()
        bad = [x for x in re.findall(r"0xF[BCD][0-9A-Fa-f]{2}", src) if int(x, 16) not in READ_OK]
        print("opcodes in the script:", "ok" if not bad else "FAILED %s" % bad)
        ok = len(res) == len(CASES) and not any(res.values()) and not bad
    print("dump tests passed" if ok else "DUMP TESTS FAILED"); sys.exit(not ok)
if __name__ == "__main__": main()
