#!/bin/bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Install two packages in turn, over and over, checking the version each time. THIS WRITES THE FLASH.
# Usage: cycles.sh MAC A.ufw "text in A's version" B.ufw "text in B's version" [ROUNDS]
#   the version text is looked for in the answers to AT+KISSVER? and AT+GMR; stock answers only the second
cd "$(dirname "$0")/../../tools"; M=$1; n=0; ok=0
for i in $(seq "${6:-3}"); do for p in "$2|$3" "$4|$5"; do
  n=$((n+1)); s=$(date +%s); o=$(timeout 200 python3 -B -u bleupdate.py "$M" "${p%%|*}" --commit 2>&1); e=$(( $(date +%s) - s )); echo "$o" > "../logs/cycle-$n.txt"; sleep 6
  v=$(timeout 60 python3 -B -c 'import sys,time
from ble import Ble
for t in range(3):
    try: b=Ble(sys.argv[1],15,"ff21"); print(repr(b.at("AT+KISSVER?")+" "+b.at("AT+GMR"))); b.close(); break
    except IOError: time.sleep(2)' "$M" 2>/dev/null)
  case "$(echo "$o" | grep -c "^UPDATED")$v" in 1*"${p#*|}"*) ok=$((ok+1)); r=ok;; *) r="FAILED, or not installed: $v"; echo "$o" | tail -5;; esac
  echo "$n: $e s, resends $(echo "$o" | grep -c silent), retries $(echo "$o" | grep -c 'stage 2 failed'): $r"
done; done; echo "$ok of $n"; [ $ok = $n ]
