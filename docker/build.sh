#!/bin/bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Run by ../build.sh inside the image: compile a fresh copy of the SDK with our changes (or JieLi's example as it is), and package it.
set -euo pipefail
cp -r /opt/ac63-sdk /tmp/sdk; cd /tmp/sdk
[ "${1:-}" = --example ] || python3 -B /src/firmware/apply.py /tmp/sdk
make ac632n_spp_and_le -j"${JOBS:-4}" RUN_POST_SCRIPT=true > /out/build.log 2>&1 || { grep -E 'error|undefined' /out/build.log | head -40; exit 1; }
cp cpu/bd19/tools/sdk.elf cpu/bd19/tools/sdk.map /out/
/src/docker/pack.sh
