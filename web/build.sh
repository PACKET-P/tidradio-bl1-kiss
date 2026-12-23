#!/bin/bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Put the page and the firmware from build/firmware together in build/web, ready for any web server. Usage: web/build.sh
set -euo pipefail
cd "$(dirname "$0")/.."; O=build/web; U=build/firmware/jl_isd.ufw; V=$(sed -n 's/^#define BL1_KISS_VERSION "\(.*\)"/\1/p' firmware/src/bl1_core.h)
[ -f "$U" ] || { echo "run ./build.sh first" >&2; exit 1; }
python3 -B - "$U" "$V" <<'P'
import sys; sys.path.insert(0, "tools")
from mkufw import files; from jlimage import area, sections; from mkflash import find
u = open(sys.argv[1], "rb").read(); f = [u[o:o + z] for n, o, z, _, _ in files(u)[1] if n == "flash.bin"][0]; b, k = find(f); s = sections(f, b, k)[-1]
if ("+KISSVER: " + sys.argv[2]).encode() not in area(f, b, b + s[0] + s[1], k): sys.exit("build/firmware isn't version " + sys.argv[2] + ": run ./build.sh again")
P
rm -rf "$O"; mkdir -p "$O/firmware"; cp -r web/index.html web/style.css web/bl1.jpg web/js web/vendor web/licences "$O/"; cp LICENSE "$O/licences/MIT.txt"; cp "$U" "$O/firmware/kiss.ufw"; python3 -B tools/mkbackup.py "$U" "$O/firmware/backup.ufw" > /dev/null
sum() { sha256sum "$O/firmware/$1" | cut -d' ' -f1; }
echo "{\"version\": \"$V\", \"kiss\": {\"file\": \"kiss.ufw\", \"sha256\": \"$(sum kiss.ufw)\"}, \"backup\": {\"file\": \"backup.ufw\", \"sha256\": \"$(sum backup.ufw)\"}}" > "$O/firmware/manifest.json"
echo "$O: KISS $V. Try it: python3 -m http.server -d $O 8000"
