#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Send a BL-1 what TIDRADIO's web app sends (docs/STOCK-PROTOCOL.md), and some oddities, and record the raw answers: run it on stock and on
# ours, then diff the two files. Changes the baud rate and puts it back. Usage: appcheck.py MAC > RESULT
import sys, time; sys.path.insert(0, __file__.rsplit("/", 1)[0] + "/../../tools")
import queue
from ble import Ble
mac = sys.argv[1]
def con():
    for t in range(5):
        try: return Ble(mac, 20, "ff01,ff21")
        except IOError: time.sleep(1)
    sys.exit("not reachable")
def got(b, c, first=1.0):                   # everything that arrives, until it is quiet
    r = b""; t = first
    while True:
        try: r += b.chan(c).get(timeout=t); t = 0.3
        except queue.Empty: return r
def ask(b, d, char="ff22"):
    b.flush("ff21"); b.flush("ff01")
    try: b.write(char, d)
    except IOError as e: print("%-6s %-28r %s" % (char, d, e)); return b""
    r = got(b, "ff21"); s = got(b, "ff01", 0.1); print("%-6s %-28r ff21=%r ff01=%r" % (char, d, r, s)); return r
b = con(); old = ask(b, b"AT+BAUD?\r\n")
for d in (b"AT+NAME?\r\n", b"AT+GMR\r\n", b"AT+NAME?", b"AT+BAUD?", b"AT\r\n", b"AT+BAUD\r\n", b"AT+VER?\r\n", b"at+name?\r\n", b"hello", b"\r\n",
          b"AT+BAUD=9\r\n", b"AT+BAUD?\r\n"): ask(b, d)
for d in (b"\r", b"PROGRAM", bytes(range(20))): ask(b, d, "ff02")      # data for the radio: nothing comes back without one
code = {b"9600": b"2", b"38400": b"5", b"57600": b"6", b"115200": b"7"}[old.split(b": ")[1].split(b"bps")[0]]
for c in (b"2", b"5", b"6", b"7", code):    # the app's own sequence: set the rate, restart, connect again
    ask(b, b"AT+BAUD=" + c + b"\r\n"); ask(b, b"AT+RST\r\n"); t = time.time()
    while not b.lost() and time.time() - t < 5: time.sleep(0.1)
    print("dropped the connection:", b.lost()); b.close(); time.sleep(4); b = con(); ask(b, b"AT+BAUD?\r\n")
b.close()
