#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Update a BL-1's firmware over Bluetooth, with JieLi's own update protocol (RCSP on service AE00). THIS WRITES THE FLASH.
# Usage: bleupdate.py MAC FILE.ufw --commit [--stage2]
#   Two stages, as the BL-1 has room for one firmware: 1. the running firmware stores a loader and restarts into it;
#   2. the loader, found again under the same address, fetches and writes the new firmware. --stage2: the loader is already running.
# Without --commit it only connects, authenticates and asks for the device's details.
import argparse, os, queue, sys, time
from ble import Ble
from e1 import jl_auth_reply
LOG = open(os.environ["BLOCKLOG"], "w") if "BLOCKLOG" in os.environ else None    # every block asked for
STATUS = {0: "success", 1: "verify error", 2: "failed", 3: "wrong key", 4: "file error", 5: "wrong type", 9: "same file", 0x80: "loader stored"}

class Silent(IOError): pass
class NotLoader(IOError): pass

class Rcsp:
    def __init__(self, mac, timeout=40):
        self.b = Ble(mac, timeout); self.buf = b""; self.sn = 0; self.held = []
        try: self.auth()
        except BaseException: self.b.close(); raise
    def auth(self):
        n = self.b.chan("ae02"); rnd = b"\0" + os.urandom(16); self.b.write("ae01", rnd)
        if n.get(timeout=5) != jl_auth_reply(rnd): raise IOError("authentication: wrong answer")
        self.b.write("ae01", b"\x02pass"); c = n.get(timeout=5)
        if len(c) != 17 or c[0]: raise IOError("authentication: no challenge")
        self.b.write("ae01", jl_auth_reply(c))
        if n.get(timeout=5) != b"\x02pass": raise IOError("authentication refused")
    def send(self, flags, op, body, chunk=240):
        f = b"\xfe\xdc\xba" + bytes([flags, op]) + len(body).to_bytes(2, "big") + body + b"\xef"
        for i in range(0, len(f), chunk): self.b.write("ae01", f[i:i + chunk])
    def frame(self, timeout):               # (flags, opcode, body), or None
        end = time.time() + timeout
        while True:
            i = self.buf.find(b"\xfe\xdc\xba")
            if i >= 0 and len(self.buf) >= i + 7:
                n = int.from_bytes(self.buf[i + 5:i + 7], "big")
                if len(self.buf) >= i + 8 + n:
                    f = self.buf[i:i + 8 + n]; self.buf = self.buf[i + 8 + n:]
                    if f[-1] == 0xEF: return f[3], f[4], f[7:-1]
                    continue
            if self.b.gone: raise IOError("the connection dropped")
            try: self.buf += self.b.chan("ae02").get(timeout=max(0.01, min(0.5, end - time.time())))
            except queue.Empty:
                if time.time() >= end: return None
    def ask(self, op, params=b"", timeout=8):   # the reply's data; commands from the device meanwhile are kept
        self.sn = self.sn + 1 & 255; self.send(0xC0, op, bytes([self.sn]) + params); end = time.time() + timeout
        while time.time() < end:
            f = self.frame(end - time.time())
            if f is None: break
            if f[0] & 0x80: self.held.append(f); continue
            if f[1] == op and f[2][1:2] == bytes([self.sn]):
                if f[2][0]: raise IOError("command %02x refused, status %d" % (op, f[2][0]))
                return f[2][2:]
        raise IOError("no reply to command %02x" % op)
    def serve(self, image):                 # answer the device's requests for parts of the file until it says it's done
        sent = 0; t = shown = time.time(); last = []; again = 0
        while True:
            f = self.held.pop(0) if self.held else self.frame(0.8 if last else 5)
            if f is None:                   # an answer got lost. The loader waits 2 s for a block and then goes on without it, which spoils
                if not last: raise Silent("the device doesn't ask for data")      # the update; it asks one block ahead, so repeat two
                if again == 20: raise IOError("the device stopped asking for data")
                again += 1; print("  silent; last answers sent again (%d)" % again, flush=True)
                for l in last: self.send(*l)
                continue
            again = 0
            flags, op, body = f
            if not flags & 0x80: continue
            sn, p = body[0], body[1:]
            if LOG and op != 0xE5 or LOG and len(p) != 6: LOG.write("# %.2f flags %02x op %02x %s\n" % (time.time() - t, flags, op, body.hex())); LOG.flush()
            if op == 0xE8: print("  size to come: %d" % int.from_bytes(p[:4], "big")); self.send(0, op, bytes([0, sn])); continue
            if op != 0xE5:
                print("  device command %02x %s" % (op, p.hex()))
                if flags & 0x40: self.send(0, op, bytes([0, sn]))
                continue
            off, n = int.from_bytes(p[:4], "big"), int.from_bytes(p[4:6], "big")
            if LOG: LOG.write("%.2f %#x %d flags %02x sn %02x\n" % (time.time() - t, off, n, flags, sn)); LOG.flush()
            if not n and not off: self.send(0, op, bytes([0, sn])); print("  %d bytes sent in %.0f s" % (sent, time.time() - t)); return
            if off + n > len(image): raise IOError("asked for %#x+%d, past the end of the file" % (off, n))
            last = last[-1:] + [(0, op, bytes([0, sn]) + image[off:off + n])]; self.send(*last[-1]); sent += n
            if time.time() - shown > 5: shown = time.time(); print("  %d bytes, at %#x" % (sent, off), flush=True)
    def close(self): self.b.close()

def stage(r, image, second):
    i = r.ask(0xE1); print("file info wanted: offset %d, %d bytes" % (int.from_bytes(i[:4], "big"), int.from_bytes(i[4:6], "big")))
    off, n = int.from_bytes(i[:4], "big"), int.from_bytes(i[4:6], "big")
    if second and off != 64: raise NotLoader("the update loader is not running: leave out --stage2")
    if off == 64 and not second: raise IOError("the update loader is already running: use --stage2")
    a = r.ask(0xE2, image[off:off + n] if n else b"\0")         # 0: over BLE
    print("may it be updated: %s" % (["yes", "no, battery low", "no, wrong file", "no, same version"][a[0]] if a[0] < 4 else a[0]))
    if a[0]: raise IOError("the device refuses the update")
    if second:
        e = r.ask(0xE3); print("update mode: %s" % e.hex())
    r.serve(image); s = r.ask(0xE6, timeout=15)[0]; print("result: %s" % STATUS.get(s, hex(s))); return s

def connect(mac, tries):
    for t in range(tries):
        try: return Rcsp(mac)
        except (IOError, queue.Empty) as e: print("  not yet: %s" % (e or "no answer"), flush=True); time.sleep(2)
    raise IOError("the BL-1 can't be reached")

def load(mac, image, again=True):           # stage 1
    r = connect(mac, 6); s = None           # Windows may list only some services just after another program let go
    try:
        print("stage 1: the loader"); s = stage(r, image, False)
        if s == 0x80:                       # "switch device" (0 = BLE): the BL-1 now disconnects by itself and starts the loader.
            r.ask(0x0B, b"\0")              # If the connection is only closed, it stays silent until it is switched off and on
            end = time.time() + 10
            while not r.b.lost() and time.time() < end: time.sleep(0.2)
            print("disconnected by the BL-1" if r.b.lost() else "still connected after 10 s")
    except Silent:                          # an earlier try was cut short, and the firmware still waits for the rest of it
        if not again: raise
        print("an earlier update is still open: restarting the BL-1")
        try: r.b.write("ff22", b"AT+RST\r\n", timeout=3)     # stock doesn't confirm this write
        except IOError: pass
    finally: r.close()
    if s is None: time.sleep(5); return load(mac, image, False)
    if s != 0x80: raise IOError("stopped after stage 1")

def install(mac, image, tries=4):          # stage 2. The loader checks everything before it starts the firmware, and can always start over
    for t in range(tries):
        r = connect(mac, 12)
        try:
            print("stage 2: the firmware"); s = stage(r, image, True); why = STATUS.get(s, hex(s))
            if s == 0: r.sn += 1; r.send(0xC0, 0xE7, bytes([r.sn & 255, 0])); time.sleep(1); print("UPDATED; restarting"); return
        except NotLoader:
            if t: print("the loader is gone: it had everything, and started the firmware"); return
            raise
        except IOError as e: why = str(e)
        finally: r.close()
        print("stage 2 failed (%s)" % why); time.sleep(3)
    raise IOError("stage 2 did not finish: repeat with --stage2")

def main():
    a = argparse.ArgumentParser(); a.add_argument("mac"); a.add_argument("ufw"); a.add_argument("--commit", action="store_true")
    a.add_argument("--stage2", action="store_true"); a = a.parse_args(); image = open(a.ufw, "rb").read()
    if not a.stage2:
        if not a.commit:
            r = connect(a.mac, 2)
            try: print("authenticated; device info %s" % r.ask(3, b"\xff\xff\xff\xff\0").hex()); print("nothing written (add --commit)"); return
            finally: r.close()
        load(a.mac, image)
        time.sleep(3)
    elif not a.commit: sys.exit("--stage2 needs --commit")
    install(a.mac, image)
if __name__ == "__main__":
    try: main()
    except (IOError, queue.Empty) as e: sys.exit("FAILED: %s" % (e or "no answer"))
