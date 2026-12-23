#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Put the page together with every release. Usage: site.py OUTDIR RELEASES
#   RELEASES: a folder per tag (v0.2.0, v0.3.0-beta01) with the files of tools/mkrelease.py, and optionally release.json: {"date", "url"}
import hashlib, json, os, re, shutil, sys
W = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(W); sys.path.insert(0, os.path.join(R, "tools"))
from mkrelease import version
def order(v): a, b, c, n = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-beta(\d+))?", v).groups(); return int(a), int(b), int(c), int(n) if n else 1000
def release(d, tag):
    v = tag[1:]; r = {"version": v, "beta": "-beta" in v}; j = os.path.join(d, "release.json")
    if os.path.exists(j): r.update({k: json.load(open(j))[k] for k in ("date", "url")})
    sums = dict(reversed(l.split()) for l in open(os.path.join(d, "SHA256SUMS")))
    for k in "kiss", "backup":
        n = "bl1-%s-%s.ufw" % (k, v); u = open(os.path.join(d, n), "rb").read(); h = hashlib.sha256(u).hexdigest()
        if h != sums[n]: sys.exit("%s: wrong checksum" % n)
        if k == "kiss" and version(u) != v: sys.exit("%s is version %s" % (n, version(u)))
        shutil.copy(os.path.join(d, n), os.path.join(out, "firmware")); r[k] = {"file": n, "sha256": h}
    return r
if __name__ == "__main__":
    out, rel = sys.argv[1:]
    if os.path.exists(out):             # only ever empty a folder that this made
        if os.listdir(out) and not os.path.exists(os.path.join(out, "firmware")): sys.exit("%s isn't a built page" % out)
        shutil.rmtree(out)
    os.makedirs(os.path.join(out, "firmware"))
    for f in "index.html", "style.css", "bl1.jpg", "js", "vendor", "licences":
        s = os.path.join(W, f); (shutil.copytree if os.path.isdir(s) else shutil.copy)(s, os.path.join(out, f))
    shutil.copy(os.path.join(R, "LICENSE"), os.path.join(out, "licences", "MIT.txt"))
    tags = [t for t in os.listdir(rel) if re.fullmatch(r"v\d+\.\d+\.\d+(-beta\d\d)?", t)]
    l = [release(os.path.join(rel, t), t) for t in sorted(tags, key=lambda t: order(t[1:]), reverse=True)]
    json.dump({"releases": l}, open(os.path.join(out, "firmware", "releases.json"), "w"), indent=1); print("%s: %s" % (out, ", ".join(r["version"] for r in l) or "no releases"))
