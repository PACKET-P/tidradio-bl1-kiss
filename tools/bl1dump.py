#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Read the whole flash of the BL-1's JieLi chip, twice, through the RP2350 bridge (../bridge) and the board's DM / DP / GND
# holes. READ ONLY for the flash: ALLOWED holds every command it can send, and none of them erases or writes flash.
# The chip has to restart while the bridge sends the download key. No battery work: over Bluetooth, or with the button.
# Usage: bl1dump.py OUT_PREFIX [--ble MAC] [--port /dev/ttyACM0] [--secs 60] [--loaders DIR]
#   --ble MAC      restart the BL-1 with its AT+RST command (MAC: 12 hex digits; needs tools/windows/at.exe)
#   without --ble  switch the BL-1 off, then on, when told to
#   --loaders DIR  default ref/jl-uboot-tool/data/loaderblobs/usb (tools/fetch-refs.sh)
# Writes OUT_PREFIX-1.bin and OUT_PREFIX-2.bin; must end in MATCH. Then it asks the chip to restart into its firmware.
import argparse, hashlib, os, struct, subprocess, sys, time
import serial
HERE = os.path.dirname(os.path.abspath(__file__))
ALLOWED = {0x12: "inquiry", 0xFB06: "write RAM", 0xFB08: "jump", 0xFC0A: "online device", 0xFC0B: "read id",
           0xFC0C: "restart", 0xFD05: "read flash"}
# family (as the ROM names itself): loader address in RAM, file, SHA-256 (jl-uboot-tool adb3f18)
FAMILY = {"BD19": (0x2000, "bd19loader.bin", "faa1b519a3ff1b082f11ccafac8c73d31150161ac972ef9f1934002bcbb8df4f"),
          "BR25": (0x12000, "br25loader.bin", "0bc69023d6bf4c4d5d5bc048e06249ee39c484acd11196ffc73f88940787d77d")}
LOADER_ARG, CHUNK = 0x0001, 512         # SPI NOR, default clock, half-duplex: what worked on BR23

def crc16(data, c=0):
    for b in data:
        c ^= b << 8
        for _ in range(8): c = ((c << 1) ^ 0x1021 if c & 0x8000 else c << 1) & 0xFFFF
    return c

class Bridge:
    def __init__(self, port): self.s = serial.Serial(port, 115200, timeout=8); self.s.reset_input_buffer()
    def rd(self, n):
        b = self.s.read(n)
        if len(b) != n: raise IOError("bridge: %d of %d bytes" % (len(b), n))
        return b
    def simple(self, c, n): self.s.write(c); return self.rd(n)
    def scsi(self, cdb, rlen=0, out=None):
        op = cdb[0] if cdb[0] == 0x12 else cdb[0] << 8 | cdb[1]
        if op not in ALLOWED: raise RuntimeError("refusing command %04x" % op)
        d = 2 if out else 1
        self.s.write(b"S" + cdb + bytes([d]) + struct.pack("<I", len(out) if out else rlen) + (out or b""))
        st, n = struct.unpack("<BI", self.rd(5)); data = self.rd(n) if d == 1 and n else b""
        if st: raise IOError("%s: status %d" % (ALLOWED[op], st))
        return data
    def cmd(self, op, args=b"", rlen=16, out=None):
        r = self.scsi((struct.pack(">H", op) + args).ljust(16, b"\xff"), rlen, out)
        if out is None and op != 0xFD05:
            if r[:2] != struct.pack(">H", op): raise IOError("%s: reply %s" % (ALLOWED[op], r.hex(" ")))
            return r[2:]
        return r
    def log(self): n = struct.unpack("<I", self.simple(b"G", 4))[0]; return self.rd(n).decode("ascii", "replace")

def attach(b, secs, mac):
    """Send the key until the chip restarts and takes it; return when it is on USB."""
    if b.simple(b"D", 10)[0]: raise IOError("the bridge has already run its USB host: replug the bridge first")
    if b.simple(b"A" + bytes([secs]), 1) != b"\0": raise IOError("the bridge is already sending the key")
    p = None
    if mac:
        print("sending the key; restarting the BL-1 over Bluetooth", flush=True)
        p = subprocess.Popen([os.environ.get("BL1_AT", os.path.join(HERE, "windows", "at.exe")), mac, r"ff22=AT+RST\r\n"],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    else: print("sending the key for %d s: switch the BL-1 OFF, wait 3 seconds, then ON" % secs, flush=True)
    try:
        end = time.time() + secs + 5
        while time.time() < end:
            st, acks = b.simple(b"a", 2)
            if st == 3: raise IOError("the chip never took the key (acks: %d)" % acks)
            if st == 2: break
            time.sleep(0.02)
        else: raise IOError("no result from the bridge")
        end = time.time() + 6
        while time.time() < end:
            if b.simple(b"D", 10)[1]: time.sleep(0.05); print("the chip is on USB", flush=True); return
            time.sleep(0.02)
        raise IOError("the chip took the key but didn't come up on USB")
    except BaseException:
        b.s.write(b"x"); b.rd(1)
        if p:
            if p.poll() is None: p.kill()
            out = p.communicate()[0].decode("utf-8", "replace").splitlines()
            print("the Bluetooth side said:\n  " + "\n  ".join(out[:12] or ["nothing"]))
        raise
    finally:
        if p and p.poll() is None: p.kill()

def load(b, loaders, running=False):
    """Check who is there, start the loader (or use one that is running); return the flash id."""
    inq = b.scsi(bytes([0x12, 0, 0, 0, 36]).ljust(16, b"\0"), 36)
    ven, prod = (inq[i:j].decode("ascii", "replace").strip("\0 ") for i, j in ((8, 16), (16, 32)))
    print("the chip says: %r %r" % (ven, prod), flush=True)
    if ven not in FAMILY: raise IOError("family %r isn't one this script knows; nothing was sent to it" % ven)
    if prod != "UBOOT1.00" and not running: raise IOError("not in the ROM's download mode")
    if prod == "UBOOT1.00":
        addr = FAMILY[ven][0]; blob = loaders[ven]
        for o in range(0, len(blob), 512):
            k = blob[o:o + 512]; b.cmd(0xFB06, struct.pack(">IHB", addr + o, len(k), 0) + struct.pack("<H", crc16(k)), out=k)
        b.cmd(0xFB08, struct.pack(">IH", addr, LOADER_ARG))
    print("loader running", flush=True)
    r = b.cmd(0xFC0A); fid = r[2:6][::-1][1:]; print("online device: type %#x, flash id %s" % (r[0], fid.hex()))
    if not 0x11 <= fid[2] <= 0x18: raise IOError("unexpected flash id, stopping")
    return fid

def restart(b):
    try: b.cmd(0xFC0C, struct.pack(">I", 1)); print("asked the chip to restart")
    except IOError as e: print("asked the chip to restart (%s, which is normal)" % e)

def run(b, prefix, loaders):
    fid = load(b, loaders); size = 1 << fid[2]; print("flash size: %d KiB" % (size >> 10), flush=True); sums = []
    for n in (1, 2):
        t = time.time(); img = bytearray(); bad = 0
        while len(img) < size:
            try:
                c = b.cmd(0xFD05, struct.pack(">IH", len(img), CHUNK), CHUNK)
                if len(c) != CHUNK: raise IOError("short read: %d" % len(c))
                img += c; bad = 0
            except IOError as e:
                bad += 1; print("  read at %#x: %s" % (len(img), e))
                if bad >= 4:
                    with open("%s-partial-%d.bin" % (prefix, int(t)), "xb") as f: f.write(img)
                    raise
                time.sleep(0.1); b.s.reset_input_buffer()
        with open("%s-%d.bin" % (prefix, n), "xb") as f: f.write(img)
        sums.append(hashlib.sha256(img).hexdigest()); print("pass %d: %s  %.0f s" % (n, sums[-1], time.time() - t), flush=True)
    if len(set(img)) < 16: print("WARNING: hardly any different bytes: this isn't a real dump")
    restart(b)
    print("MATCH" if sums[0] == sums[1] else "PASSES DIFFER"); return sums[0] == sums[1]

def main():
    a = argparse.ArgumentParser(description="Read the BL-1's flash twice through the RP2350 bridge. Never writes flash.")
    a.add_argument("prefix"); a.add_argument("--ble", metavar="MAC"); a.add_argument("--port", default="/dev/ttyACM0")
    a.add_argument("--secs", type=int, default=60)
    a.add_argument("--loaders", default=os.path.join(HERE, "..", "ref", "jl-uboot-tool", "data", "loaderblobs", "usb")); a = a.parse_args()
    if not 1 <= a.secs <= 255: sys.exit("--secs: 1 to 255")
    for n in (1, 2):
        if os.path.exists("%s-%d.bin" % (a.prefix, n)): sys.exit("%s-%d.bin exists: choose another name" % (a.prefix, n))
    d = os.path.dirname(a.prefix)
    if d: os.makedirs(d, exist_ok=True)
    loaders = read_loaders(a.loaders); b = open_bridge(a.port)
    try: attach(b, a.secs, a.ble); ok = run(b, a.prefix, loaders)
    except (IOError, RuntimeError) as e:
        failed(b, e)
        print("Nothing was written to flash. If the BL-1 doesn't switch on now, its chip is still in download mode: hold the\n"
              "button for 10 seconds; failing that, it needs one battery lead off for a moment.")
        sys.exit(1)
    sys.exit(0 if ok else 1)

def read_loaders(d):                    # read and checked before the chip is touched
    loaders = {}
    for fam, (_, name, sha) in FAMILY.items():
        p = os.path.join(d, name)
        if not os.path.exists(p): sys.exit("no %s: run tools/fetch-refs.sh, or give --loaders" % p)
        with open(p, "rb") as f: loaders[fam] = f.read()
        if hashlib.sha256(loaders[fam]).hexdigest() != sha: sys.exit("%s isn't the version this was written for" % p)
    return loaders

def open_bridge(port):
    b = Bridge(port)
    if b.simple(b"P", 4) != b"JLB2": sys.exit("no bridge on %s" % port)
    b.s.timeout = 1
    try: b.simple(b"a", 2)
    except IOError: sys.exit("the bridge has the DM-36's firmware: load the one from bridge/")
    b.s.timeout = 8; return b

def failed(b, e):
    print("ERROR:", e)
    try: print("bridge log:\n" + "\n".join(b.log().splitlines()[-25:]))
    except IOError: pass

if __name__ == "__main__": main()
