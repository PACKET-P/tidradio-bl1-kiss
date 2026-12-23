#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Decode RCSP GET_TARGET_INFO replies (FEDCBA 00 03 ...) found in a file or on stdin, such as rcsp.py's output.
# Names are from JL_rcsp_protocol.h in JieLi's fw-AC63_BT_SDK. Usage: decode_info.py [FILE]
import re, sys
NAMES = {0: "protocol version", 1: "system info", 2: "classic address, profiles, state", 4: "function mask, current",
         5: "device version", 6: "SDK type", 7: "U-boot version", 8: "double partition, loader download needed",
         9: "update status", 0x0A: "VID/PID", 0x0D: "max MTU tx, rx", 0x11: "BLE address", 0x13: "MD5 support"}

def attrs(frame):
    n = int.from_bytes(frame[5:7], "big"); d = frame[9:7 + n]       # after status and sequence
    while d:
        l = d[0]
        if l == 0 or l >= len(d): raise ValueError("bad attribute length")
        yield d[1], d[2:1 + l]; d = d[1 + l:]

if __name__ == "__main__":
    text = (open(sys.argv[1]) if len(sys.argv) > 1 else sys.stdin).read(); found = re.findall(r"FEDCBA0003[0-9A-F]+", text)
    if not found: sys.exit("no GET_TARGET_INFO reply found")
    seen = set()
    for t, v in attrs(bytes.fromhex(found[-1])): seen.add(t); print("%02x  %-42s %s" % (t, NAMES.get(t, "?"), v.hex(" ")))
    for t in sorted(set(NAMES) - seen): print("%02x  %-42s not reported" % (t, NAMES[t]))
