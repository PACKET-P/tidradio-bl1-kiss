#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Read the flash of a BL-1 running our firmware, over Bluetooth: no bridge, no wires. Reads only.
# Usage: blebackup.py MAC OUT.bin [START END]     hex, default all 512 KiB. OUT holds the unit's address and keys: keep it private.
import os, sys, time
from ble import Ble
from bl1dump import crc16
PAGE = 4096
def page(b, a):
    for t in range(4):
        b.flush("ff21"); b.write("ff22", b"AT+KISSREAD=%06x\r\n" % a); r = b.read("ff21", PAGE + 2)
        if len(r) == PAGE + 2 and crc16(r[:PAGE]) == r[PAGE] | r[PAGE + 1] << 8: return r[:PAGE]
        print("%05x: %d bytes or a bad CRC, again" % (a, len(r)), flush=True); time.sleep(0.5)
    raise IOError("page %05x could not be read" % a)
def main(a):
    lo, hi = (int(a[2], 16), int(a[3], 16)) if len(a) == 4 else (0, 0x80000); b = Ble(a[0])
    try:
        v = b.at("AT+KISSVER?")
        if "+KISSVER" not in v: sys.exit("this BL-1 isn't running our firmware (no answer to AT+KISSVER?)")
        t = time.time(); d = b"".join(page(b, x) for x in range(lo, hi, PAGE)); t = time.time() - t
        with open(a[1], "xb") as f: os.chmod(a[1], 0o600); f.write(d)
        print("%s: %d bytes in %.0f s, every page's CRC ok" % (a[1], len(d), t))
    finally: b.close()
if __name__ == "__main__":
    if len(sys.argv) not in (3, 5): sys.exit("usage: blebackup.py MAC OUT.bin [START END]")
    main(sys.argv[1:])
