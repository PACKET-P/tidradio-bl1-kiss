#!/bin/sh
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Usage: fetch-refs.sh [fw-AC63_BT_SDK] [jl-uboot-tool]   (default: both; the dump needs only jl-uboot-tool)
# Fetch the third-party references into ref/, at the commits used here. Nothing from them is copied into this folder.
set -e; want=" ${*:-fw-AC63_BT_SDK jl-uboot-tool} "
cd "$(dirname "$0")/.."; mkdir -p ref
get() { case "$want" in *" $1 "*) ;; *) return 0;; esac; [ -d "ref/$1" ] || git clone -q --filter=blob:none --no-checkout "$2" "ref/$1"; git -C "ref/$1" checkout -q "$3"; echo "ref/$1 at $3"; }
get fw-AC63_BT_SDK https://github.com/Jieli-Tech/fw-AC63_BT_SDK.git fdc018de81629e21e594d677cf05f87d288be0f0
get jl-uboot-tool https://github.com/kagaimiq/jl-uboot-tool.git adb3f18889e88ac512ce0a3c4d8cc3d3cb30696a
