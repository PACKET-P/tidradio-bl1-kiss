#!/bin/bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Build the pin programs with JieLi's compiler. Uses the toolchain image from ../build.sh. Results: ramtest/*.pin
set -euo pipefail
cd "$(dirname "$0")"
docker run --rm --network none -u "$(id -u):$(id -g)" -v "$PWD:/r" -w /r "${BL1_IMAGE:-bl1-toolchain:sdk2.3.0-1}" sh -ec '
B=/opt/jieli/q32s/bin; : > /tmp/l
for m in 2 4; do for l in 0 1 2; do
  $B/clang -target q32s -integrated-as -Os -fno-builtin -DMASK=${m}u -DLEVEL=$l -c pin.c -o /tmp/p.o
  $B/objcopy -O binary -j .text /tmp/p.o pa$((m/2))-$l.pin; echo "== pa$((m/2))-$l"; $B/objdump -d /tmp/p.o | grep "^ "
done; done'
ls -l ./*.pin
