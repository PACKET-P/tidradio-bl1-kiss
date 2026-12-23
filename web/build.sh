#!/bin/bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Put the page together with the firmware in build/firmware, in build/web, to try it here. GitHub makes the real one: docs/RELEASING.md
set -euo pipefail
cd "$(dirname "$0")/.."; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
V=$(python3 -B tools/mkrelease.py "$T/new"); mv "$T/new" "$T/v$V"; python3 -B web/site.py build/web "$T"
echo "Try it: python3 -m http.server -d build/web 8000"
