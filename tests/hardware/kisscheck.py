#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Check the KISS service of a BL-1 with no radio attached. A write is confirmed only when its bytes have left the serial port, so the time
# it takes shows the baud rate in use. Sends a few KB of KISS "return" bytes (C0) to the port: unplug the radio.
# Changes the settings and puts them back. Usage: kisscheck.py MAC
import re, sys, time; sys.path.insert(0, __file__.rsplit("/", 1)[0] + "/../../tools")
from ble import Ble
mac = sys.argv[1]; bad = 0; KISS, APP = "0003,ff21", "ff01,ff21"       # what a KISS app subscribes to (and AT), what TIDRADIO's does
def con(only):
    for t in range(5):
        try: return Ble(mac, 20, only)
        except IOError: time.sleep(1)
    sys.exit("not reachable")
def rate(b, char, n):                       # bytes per second
    d = b"\xc0" * 200; b.write(char, d); t = time.time()
    for i in range(n): b.write(char, d)
    return 200 * n / (time.time() - t)
def check(what, r, lo, hi):
    global bad; ok = lo <= r <= hi; bad += not ok; print("%-58s %5.0f bytes/s  %s" % (what, r, "ok" if ok else "WRONG"), flush=True)
SLOW = (650, 960)                       # 960 at 9600 baud, less the wait for Bluetooth between two writes
def num(b, c): return re.search(r"\d+", b.at(c)).group()
b = con(APP); kiss, app = num(b, "AT+KISSBAUD?"), num(b, "AT+BAUD?"); code = {"9600": 2, "38400": 5, "57600": 6, "115200": 7}[app]
try:
    b.at("AT+BAUD=2"); b.at("AT+KISSBAUD=115200"); b.write("ff22", b"AT+RST\r\n"); time.sleep(1); b.close(); time.sleep(4)
    b = con(APP); check("programming service, set to 9600", rate(b, "ff02", 10), *SLOW); b.close(); time.sleep(1)
    b = con(KISS); check("KISS app connected, KISS rate 115200", rate(b, "00000002-ba2a", 15), 1300, 12000)
    b.at("AT+KISSBAUD=9600"); check("KISS rate changed to 9600 while connected", rate(b, "00000002-ba2a", 10), *SLOW)
    b.at("AT+KISSBAUD=115200"); check("and back to 115200", rate(b, "00000002-ba2a", 15), 1300, 12000); b.close(); time.sleep(1)
    b = con(APP); check("programming service again, 9600 is back", rate(b, "ff02", 10), *SLOW); b.close(); time.sleep(1)
    for i in range(5): b = con(KISS if i % 2 else APP); r = b.at("AT+KISSVER?"); bad += "+KISSVER" not in r; b.close(); time.sleep(0.5)
    print("5 quick reconnections: " + r.split("\r")[0])
finally:
    b.close(); time.sleep(1); b = con(APP); print("settings put back:", b.at("AT+BAUD=%d" % code), b.at("AT+KISSBAUD=" + kiss)); b.write("ff22", b"AT+RST\r\n"); time.sleep(1); b.close()
print("FAILED" if bad else "all ok"); sys.exit(bool(bad))
