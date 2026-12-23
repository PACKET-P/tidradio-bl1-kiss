#!/bin/sh
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Reboot the bridge and attach it to WSL again. Needed before every bl1dump.py or bl1write.py run (not with --attached).
P=${1:-/dev/ttyACM0}
ask() { python3 -c "import serial,sys
try: s=serial.Serial(sys.argv[1],115200,timeout=2); s.write(sys.argv[2].encode()); sys.exit(s.read(int(sys.argv[3]))!=bytes(int(sys.argv[3])))
except (OSError,serial.SerialException): sys.exit(1)" "$P" "$1" "$2"; }
bus() { usbipd.exe list 2>/dev/null | tr -d '\r' | awk 'tolower($2)=="cafe:4a4c"{print $1; exit}'; }
[ -e "$P" ] && ask r 1 && for i in 1 2 3 4 5 6; do [ -e "$P" ] || break; sleep 1; done     # wait for it to go
for t in 1 2 3; do
  B=$(bus); [ -n "$B" ] || { sleep 2; continue; }
  [ -e "$P" ] || usbipd.exe attach --wsl --busid "$B" >/dev/null 2>&1
  for i in 1 2 3 4 5 6 7 8; do [ -e "$P" ] && break; sleep 1; done
  sleep 1; [ -w "$P" ] || sudo -n /usr/bin/chmod a+rw "$P"
  ask a 2 && { echo "bridge ready on $P"; exit 0; }
  sleep 1
done
echo "the bridge isn't ready: is it plugged in, and shared with 'usbipd bind'?" >&2; exit 1
