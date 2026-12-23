#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Make a release's files from build/firmware: the firmware, the backup loader, their checksums and the licences.
# Usage: mkrelease.py OUTDIR [VERSION]     with VERSION: stop unless the firmware calls itself that. Prints the version
import hashlib, os, re, shutil, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(R, "tools"))
from jlimage import area, sections
from mkflash import find
from mkufw import files
def version(u):                         # what the firmware in a package answers to AT+KISSVER?
    f = [u[o:o + z] for n, o, z, _, _ in files(u)[1] if n == "flash.bin"][0]; b, k = find(f); s = sections(f, b, k)[-1]
    return re.search(rb"\+KISSVER: ([\w.-]+)", area(f, b, b + s[0] + s[1], k))[1].decode()
if __name__ == "__main__":
    ufw = os.path.join(R, "build", "firmware", "jl_isd.ufw")
    if not os.path.exists(ufw): sys.exit("run ./build.sh first")
    v = version(open(ufw, "rb").read()); out = sys.argv[1]
    if len(sys.argv) > 2 and v != sys.argv[2]: sys.exit("build/firmware is version %s, not %s" % (v, sys.argv[2]))
    os.makedirs(out, exist_ok=True); names = ["bl1-kiss-%s.ufw" % v, "bl1-backup-%s.ufw" % v]; shutil.copy(ufw, os.path.join(out, names[0]))
    subprocess.run([sys.executable, "-B", os.path.join(R, "tools", "mkbackup.py"), ufw, os.path.join(out, names[1])], check=True, stdout=subprocess.DEVNULL)
    with open(os.path.join(out, "SHA256SUMS"), "w") as s:
        for n in names: s.write("%s  %s\n" % (hashlib.sha256(open(os.path.join(out, n), "rb").read()).hexdigest(), n))
    for f in "NOTICE.txt", "Apache-2.0.txt": shutil.copy(os.path.join(R, "web", "licences", f), out)
    shutil.copy(os.path.join(R, "LICENSE"), os.path.join(out, "MIT.txt")); print(v)
