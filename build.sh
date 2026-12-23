#!/bin/bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Build the BL-1 firmware in Docker, offline. Nothing touches a device. The first run makes the toolchain image, with downloads.
# Usage: build.sh [--example]     --example: JieLi's own example, unchanged, into build/example
# Results in build/firmware: jl_isd.bin (flash image, see tools/mkflash.py), jl_isd.ufw (update file), sdk.elf, logs. JOBS=n: compile jobs.
# VERSION=0.2.0 (or 0.2.0-beta01): a release. Without it the firmware calls itself 0.0.0-dev.
set -euo pipefail
cd "$(dirname "$0")"; IMG=${BL1_IMAGE:-bl1-toolchain:sdk2.3.0-1}   # GitHub uses the one in docker/IMAGE
case "${1:-}" in "") O=build/firmware;; --example) O=build/example;; *) sed -n '4,8s/^# //p' "$0" >&2; exit 2;; esac
docker image inspect "$IMG" > /dev/null 2>&1 || docker build -t "$IMG" docker
rm -rf "$O"; mkdir -p "$O"
docker run --rm --network none --ulimit nofile=16384 -u "$(id -u):$(id -g)" -e JOBS -e VERSION -v "$PWD:/src:ro" -v "$PWD/$O:/out" "$IMG" /src/docker/build.sh "$@"
