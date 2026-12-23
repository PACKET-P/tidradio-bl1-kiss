# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
"""A BLE connection through windows/blei.exe, for the tools that talk to a BL-1 without the bridge."""
import os, queue, subprocess, threading, time
BLEI = os.environ.get("BLEI", os.path.join(os.path.dirname(os.path.abspath(__file__)), "windows", "blei.exe"))

class Ble:
    def __init__(self, mac, timeout=40, only=None):      # only: "ff01,ff21" = subscribe to just these
        self.p = subprocess.Popen([BLEI, mac.replace(":", "")] + ([only] if only else []), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.q = {}; self.ready = threading.Event(); self.gone = False
        threading.Thread(target=self._read, daemon=True).start()
        if not self.ready.wait(timeout) or self.gone: self.close(); raise IOError("no connection")
    def _read(self):
        for l in self.p.stdout:
            f = l.split()
            if f[:1] == ["N"] and len(f) == 3: self.chan(f[1]).put(bytes.fromhex(f[2]))
            elif f[:1] == ["R"]: self.ready.set()
            elif f[:1] == ["C"]: self.chan("link").put(f[1])
            elif f[:1] in (["S"], ["E"]): self.chan("status").put(l.strip())
        self.gone = True; self.ready.set()
    def chan(self, c): return self.q.setdefault(c, queue.Queue())
    def write(self, char, data, timeout=10):
        self.p.stdin.write("W %s %s\n" % (char, data.hex())); self.p.stdin.flush()
        try: r = self.chan("status").get(timeout=timeout)
        except queue.Empty: raise IOError("no answer to a write")
        if r != "S Success": raise IOError("write: " + r)
    def read(self, char, n, timeout=3):     # n bytes, or fewer if nothing comes for `timeout` seconds
        r = b""
        while len(r) < n:
            try: r += self.chan(char).get(timeout=timeout)
            except queue.Empty: break
        return r
    def flush(self, char):
        q = self.chan(char)
        while not q.empty(): q.get()
    def at(self, cmd, timeout=3):           # a text reply; ends with OK or ERROR
        self.flush("ff21"); self.write("ff22", cmd.encode() + b"\r\n"); r = b""
        while not r.rstrip(b"\0").endswith((b"OK", b"ERROR")):
            try: r += self.chan("ff21").get(timeout=timeout)
            except queue.Empty: break
        return r.replace(b"\0", b"").decode("latin1").strip()
    def lost(self):                         # has the other side dropped the connection?
        if self.gone: return True
        self.flush("link"); self.p.stdin.write("C\n"); self.p.stdin.flush()
        try: return self.chan("link").get(timeout=3) != "Connected"
        except queue.Empty: return self.gone
    def close(self):
        try: self.p.stdin.write("Q\n"); self.p.stdin.flush(); self.p.wait(10)
        except Exception: self.p.kill()
