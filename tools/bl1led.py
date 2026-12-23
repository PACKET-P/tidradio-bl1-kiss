#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Which pin is the BL-1's green LED on? Blink PA1 slowly and PA2 fast, from programs in the chip's RAM (../ramtest), through the
# bridge. The flash is neither erased nor written: bl1dump.py's list of allowed commands applies.
# Usage: bl1led.py [--ble MAC] [--rounds 3] [--port, --secs, --loaders as in bl1dump.py]     (tools/bridge-reset.sh first)
# Each round: PA1 on and off once a second, 6 times; a 2 second gap; PA2 5 times a second, 25 times; a 2 second gap.
import argparse, os, struct, sys, time
import bl1dump as d
RAM = 0x2000
MAGIC = "孟黎我爱你，玉林".encode("gb2312")

def scramble(b):                        # the ROM's "CrcDecode" of uploads, afresh for each 512 bytes; its own inverse
    r = bytearray(); c = d.crc16(b"\xff\xff", 0xFFFF)
    for i, x in enumerate(b): c = d.crc16(MAGIC[i % len(MAGIC):][:1], c); r.append(x ^ (c & 0xFF))
    return bytes(r)

def main():
    a = argparse.ArgumentParser(description="Blink PA1 slowly and PA2 fast from the BL-1's RAM. Doesn't write the flash.")
    a.add_argument("--ble", metavar="MAC"); a.add_argument("--port", default="/dev/ttyACM0"); a.add_argument("--secs", type=int, default=60)
    a.add_argument("--rounds", type=int, default=3); a.add_argument("--speed", type=float, default=1, help=argparse.SUPPRESS)
    a.add_argument("--loaders", default=os.path.join(d.HERE, "..", "ref", "jl-uboot-tool", "data", "loaderblobs", "usb")); a = a.parse_args()
    if not 1 <= a.secs <= 255 or not 1 <= a.rounds <= 20: sys.exit("--secs: 1 to 255, --rounds: 1 to 20")
    prog = {}
    for pin in (1, 2):
        for lv in (0, 1, 2):
            with open(os.path.join(d.HERE, "..", "ramtest", "pa%d-%d.pin" % (pin, lv)), "rb") as f: prog[pin, lv] = f.read()
            if not 0 < len(prog[pin, lv]) <= 64: sys.exit("ramtest programs: unexpected size")
    loaders = d.read_loaders(a.loaders); b = d.open_bridge(a.port); wait = lambda s: time.sleep(s * a.speed)
    try:
        d.attach(b, a.secs, a.ble)
        inq = b.scsi(bytes([0x12, 0, 0, 0, 36]).ljust(16, b"\0"), 36)
        if inq[8:12] != b"BD19" or inq[16:25] != b"UBOOT1.00": raise IOError("not a BD19 in the ROM's download mode: %r" % inq[8:32])
        at = {}
        for i, (k, p) in enumerate(sorted(prog.items())):
            at[k] = RAM + 512 * i; blk = scramble(p.ljust(512, b"\0"))
            b.cmd(0xFB06, struct.pack(">IHB", at[k], 512, 0) + struct.pack("<H", d.crc16(blk)), out=blk)
        run = lambda pin, lv: b.cmd(0xFB08, struct.pack(">IH", at[pin, lv], 0))
        for r in range(a.rounds):
            for pin, name, n, half in ((1, "PA1, SLOW", 6, 0.5), (2, "PA2, FAST", 25, 0.1)):
                print("round %d: %s" % (r + 1, name), flush=True)
                for _ in range(n): run(pin, 1); wait(half); run(pin, 0); wait(half)
                run(pin, 2); wait(2)
        print("done; restarting the BL-1"); d.load(b, loaders); d.restart(b)
    except (IOError, RuntimeError) as e:
        d.failed(b, e)
        print("Nothing was written to flash. If the BL-1 doesn't switch on now, hold the button for 10 seconds; failing that, take one\n"
              "battery lead off for a moment.")
        sys.exit(1)

if __name__ == "__main__": main()
