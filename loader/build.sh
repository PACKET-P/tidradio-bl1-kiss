#!/bin/bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Compile readflash.c with JieLi's compiler, in the toolchain image from ../build.sh. Result: loader/readflash.pin; prints the code.
set -euo pipefail
cd "$(dirname "$0")"
docker run --rm --network none -u "$(id -u):$(id -g)" -v "$PWD:/r" -w /r "${BL1_IMAGE:-bl1-toolchain:sdk2.3.0-1}" sh -ec '
B=/opt/jieli/q32s/bin
$B/clang -target q32s -integrated-as -Os -fno-builtin -Wall -Werror -c readflash.c -o /tmp/r.o
$B/objcopy -O binary -j .text /tmp/r.o readflash.pin; $B/objdump -h -r -d /tmp/r.o'
