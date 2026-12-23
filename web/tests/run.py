#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Run tests.js in headless Chromium (needs Python's playwright). With a private dump and a build it also compares the page's packages with those of
# the Python tools. Usage: run.py [TEXT]     only tests with TEXT in the name
import functools, http.server, os, subprocess, sys, tempfile, threading
from playwright.sync_api import sync_playwright
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); R = os.path.dirname(W); real = {}
dump, ufw = os.path.join(R, "dumps", "bl1-1.bin"), os.path.join(R, "build", "firmware", "jl_isd.ufw")
if os.path.exists(dump) and os.path.exists(ufw):
    with tempfile.TemporaryDirectory() as t:
        for n, x in (("kiss", []), ("stock", ["--app", dump])):
            p = os.path.join(t, n); subprocess.run([sys.executable, "-B", os.path.join(R, "tools", "mkufw.py"), dump, ufw, p] + x, check=True, stdout=subprocess.DEVNULL); real[n] = open(p, "rb").read()
    real["dump"], real["ufw"] = open(dump, "rb").read(), open(ufw, "rb").read()
class H(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript"}
    def log_message(self, *a): pass
    def do_GET(self):
        if not self.path.startswith("/real/"): return super().do_GET()
        d = real.get(self.path[6:]); self.send_response(200 if d else 404); self.end_headers(); self.wfile.write(d or b"")
s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=W)); threading.Thread(target=s.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(); g = b.new_page(); g.goto("http://127.0.0.1:%d/tests/blank.html" % s.server_port); bad = 0
    r = g.evaluate("""async only => { const { tests } = await import("/tests/tests.js");
      return Promise.all(Object.entries(tests).filter(([n]) => n.includes(only)).map(async ([n, f]) => { const t = Date.now(); try { return [n, null, await f(), Date.now() - t]; } catch (e) { return [n, e.stack]; } })); }""", sys.argv[1] if len(sys.argv) > 1 else "")
    for x in r: bad += x[1] is not None; print("%-70s %s" % (x[0], x[1] or "ok  %d ms  %s" % (x[3], x[2] or "")))
    b.close()
print("%d tests, %d failed" % (len(r), bad)); sys.exit(bool(bad or not r))
