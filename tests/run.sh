#!/bin/sh
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# All tests, no hardware. Usage: run.sh [LOADER_DIR]   (default: from tools/fetch-refs.sh jl-uboot-tool)
cd "$(dirname "$0")"; L=${1:-../ref/jl-uboot-tool/data/loaderblobs/usb}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
J=../bridge/jlbridge.c
{ grep -E '^#define (USB_KEY|KEY_CLK|KEY_DAT) ' $J; echo 'static volatile bool g_ack;'
  for f in wait_level lines_release key_until_ack calibrate arm; do sed -n "/^static [a-z]* $f(/,/^}/p" $J; done; } > "$T/key_code.inc"
export PYTHONDONTWRITEBYTECODE=1
python3 test_dump.py "$L" & d=$!; python3 test_write.py "$L" & w=$!; python3 test_led.py "$L" & e=$!
gcc -O2 -Wall -I"$T" -o "$T/key" test_key.c && "$T/key"; a=$?
gcc -std=c11 -Wall -Wextra -O1 -I../firmware/src -o "$T/core" test_core.c ../firmware/src/bl1_core.c &&
  if [ -f ../dumps/x/app.bin ]; then "$T/core" ../dumps/x/app.bin; else "$T/core"; fi; f=$?     # with a dump: also the stock GATT table
if [ -f ../dumps/bl1-1.bin ]; then python3 test_mkflash.py ../dumps/bl1-1.bin; m=$?; else m=0; echo "mkflash: skipped, needs a dump"; fi
U=../build/firmware/jl_isd.ufw
if [ -f ../dumps/bl1-1.bin ] && [ -f $U ]; then python3 test_mkufw.py ../dumps/bl1-1.bin $U "$T/new.ufw"; u=$?; else u=0; echo "mkufw: skipped, needs a dump and a build"; fi
if [ -f $U ]; then python3 test_mkbackup.py $U; k=$?; else k=0; echo "mkbackup: skipped, needs a build"; fi
wait $d; b=$?; wait $w; c=$?; wait $e; l=$?
[ $a$b$c$l$f$m$u$k = 00000000 ]
