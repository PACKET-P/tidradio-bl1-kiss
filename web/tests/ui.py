#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Click through the page in headless Chromium, with the simulated BL-1 (needs Python's playwright). Usage: ui.py [TEXT] [--shots DIR]
import base64, concurrent.futures, functools, http.server, os, sys, threading, traceback
from playwright.sync_api import sync_playwright
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); B = os.path.join(os.path.dirname(W), "build", "web"); DUMP = os.path.join(os.path.dirname(W), "dumps", "bl1-1.bin")
a = sys.argv[1:]; shots = a.pop(a.index("--shots") + 1) if "--shots" in a else None; a = [x for x in a if x != "--shots"]; only = a[0] if a else ""
class H(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript"}
    def log_message(self, *a): pass
def serve(d): s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=d)); threading.Thread(target=s.serve_forever, daemon=True).start(); return "http://127.0.0.1:%d/" % s.server_port
def shot(g, n):
    if shots: g.screenshot(path=os.path.join(shots, n + ".png"), full_page=True)
def text(g, s): return g.locator(s).inner_text()
def connect(g, js=""):
    g.goto(U + "?demo=0.01&pace=0.02"); g.wait_for_function("window.fakeBl1"); g.evaluate("async () => { const f = window.fakeBl1; %s }" % js); g.click("#connect"); g.wait_for_selector("#info:visible"); idle(g)
def idle(g): g.wait_for_function("!document.querySelector('#connect').disabled", timeout=40000)
def result(g, cls): g.wait_for_selector("#result.%s" % cls, timeout=40000); idle(g); return text(g, "#result")
def has(s, *w):
    for x in w: assert x in s, "%r not in %r" % (x, s)
KISS = 'const F = await import("./js/fake.js"); f.flash.set(F.image({ text: "TID BLE SLAVE Module Ver1007 +KISSVER: %s\\r\\n", key: F.KEY, kiss: true }));'

def install_and_restore(g):
    connect(g, 'f.cfg.name = "My BL-1"; f.cfg.kiss = 9600;'); has(text(g, "#info"), "TIDRADIO Ver1007", "My BL-1", "90%"); assert not g.is_visible("#restore"); shot(g, "1-stock")
    with g.expect_download(timeout=40000) as d: g.click("#install")
    d = d.value; path = d.path(); has(d.suggested_filename, "bl1-original-"); assert g.is_disabled("#go"); shot(g, "2-backup")
    assert open(path, "rb").read() == bytes(g.evaluate("async () => { const F = await import('./js/fake.js'), s = F.demo('0.2.0').stock; s.fill(0, 0x2D000, 0x3DF00); return Array.from(s); }"))
    with g.expect_download() as e: g.click("#again")
    assert open(e.value.path(), "rb").read() == open(path, "rb").read()
    g.check("#have"); g.click("#go"); has(result(g, "ok"), "KISS 0.2.0 is running", "My BL-1"); has(text(g, "#info"), "KISS 0.2.0", "My BL-1"); assert not g.is_visible("#install"); shot(g, "3-kiss")
    g.set_input_files("#file", {"name": "b.bin", "mimeType": "", "buffer": open(path, "rb").read()}); has(result(g, "ok"), "original firmware has been restored"); has(text(g, "#info"), "TIDRADIO Ver1007", "My BL-1")
def keep_the_original(g):
    connect(g)
    with g.expect_download(timeout=40000): g.click("#install")
    g.click("#stay"); has(result(g, "ok"), "unchanged"); has(text(g, "#info"), "TIDRADIO Ver1007")
def update(g):
    connect(g, KISS % "0.1.0"); assert text(g, "#install") == "Update to 0.2.0"; g.click("#install"); has(result(g, "ok"), "KISS 0.2.0 is running"); assert not g.is_visible("#save")
def settings(g):
    connect(g, KISS % "0.2.0"); assert g.is_visible("#kissbaud"); g.fill("#name", "Hut"); g.select_option("#baud", "9600"); g.select_option("#kissbaud", "1200"); g.click("#settings button")
    g.wait_for_function("document.querySelector('#saved').textContent == 'Saved.'"); idle(g); has(text(g, "#info"), "Hut"); assert g.evaluate("[fakeBl1.cfg.name, fakeBl1.cfg.code, fakeBl1.cfg.kiss]") == ["Hut", 2, 1200]
    g.fill("#name", "Hütte"); g.click("#settings button"); g.wait_for_function("document.querySelector('#saved').textContent.includes('plain letters')")
    g.fill("#name", "Hut"); idle(g); g.click("#settings button"); g.wait_for_function("document.querySelector('#saved').textContent == 'Nothing to save.'")
def auto_off(g):
    connect(g, KISS % "0.3.0"); assert g.input_value("#autooff") == "60"
    for v, n in (("0", 0), ("120", 120)):
        g.select_option("#autooff", v); g.click("#settings button"); g.wait_for_function("document.querySelector('#saved').textContent == 'Saved.'"); idle(g); assert g.evaluate("fakeBl1.cfg.off") == n and g.input_value("#autooff") == v
    shot(g, "auto-off"); connect(g, KISS % "0.2.0"); assert g.is_visible("#kissbaud") and not g.is_visible("#autooff")
def settings_of_stock(g): connect(g); assert not g.is_visible("#autooff") and not g.is_visible("#nobattery") and g.is_visible("#name") and not g.is_visible("#kissbaud")
def low_battery(g):
    connect(g, "f.battery = 12;"); has(text(g, "#low"), "level of 12%"); assert g.is_disabled("#install"); shot(g, "4-low")      # the reading can be wrong, so it can be overruled
    g.check("#charged"); assert g.is_enabled("#install"); g.uncheck("#charged"); assert g.is_disabled("#install"); g.check("#charged")
    with g.expect_download(timeout=40000): g.click("#install")
    g.click("#stay"); has(result(g, "ok"), "unchanged")
def unknown_firmware(g):
    connect(g, 'const F = await import("./js/fake.js"); f.flash.set(F.image({ text: "TID BLE SLAVE Module Ver1009 ", key: F.KEY }));'); has(text(g, "#what"), "left alone"); assert not any(g.is_visible(x) for x in ("#install", "#restore", "#settings"))
def other_boot_loader(g):                      # noticed before anything is installed, and the original runs again
    connect(g, "f.flash[10] ^= 1;"); g.click("#install"); has(result(g, "error"), "another boot loader", "original firmware, unchanged"); has(text(g, "#info"), "TIDRADIO Ver1007")
def wrong_files(g):
    connect(g, KISS % "0.2.0"); f = lambda b: g.set_input_files("#file", {"name": "b.bin", "mimeType": "", "buffer": b}); f(b"no" * 9000); has(result(g, "error"), "isn't a good backup"); has(text(g, "#info"), "KISS 0.2.0")
    other = bytes(g.evaluate("async () => { const F = await import('./js/fake.js'), s = F.demo('0.2.0').stock; s[0x3EF00] ^= 1; return Array.from(s); }")); f(other)
    g.wait_for_function("document.querySelector('#result').textContent.includes('another BL-1')", timeout=40000); idle(g); has(text(g, "#info"), "update loader"); shot(g, "5-loader"); g.click("#install"); has(result(g, "ok"), "KISS 0.2.0")
def lost_during_the_loader(g):                 # the firmware still runs, and the page has to notice that
    connect(g, "f.o.cut = (n, s) => s === 1 && n > 20;"); g.click("#install"); has(result(g, "error"), ""); has(text(g, "#info"), "TIDRADIO Ver1007"); assert text(g, "#install") == "Back up"
    g.evaluate("fakeBl1.o.cut = null")
    with g.expect_download(timeout=40000): g.click("#install")
def lost_for_good(g):
    connect(g)
    with g.expect_download(timeout=40000): g.click("#install")
    g.evaluate("fakeBl1.o.cut = (n, s) => { if (s === 2 && fakeBl1.half++ > 40) return fakeBl1.off = true; }; fakeBl1.half = 0"); g.check("#have"); g.click("#go"); result(g, "error"); has(text(g, "#hint"), "connect again"); assert not g.is_visible("#info")
    g.evaluate("fakeBl1.off = false; fakeBl1.o.cut = null"); g.click("#connect"); g.wait_for_selector("#info:visible"); idle(g); has(text(g, "#info"), "update loader")
def no_answer(g):                              # it can't connect: nothing about a BL-1 is shown
    g.goto(U + "?demo=0.01&pace=0.02"); g.wait_for_function("window.fakeBl1"); g.evaluate("() => { fakeBl1.off = true; }"); g.click("#connect"); has(result(g, "error"), "Can't connect"); assert not any(g.is_visible(x) for x in ("#info", "#actions", "#settings", "#nobattery"))
def no_bluetooth(g):
    g.add_init_script("Object.defineProperty(navigator, 'bluetooth', { value: undefined })"); g.goto(U); assert g.evaluate("document.querySelector('#photo').naturalWidth > 0") and g.is_visible("#unsupported") and g.is_disabled("#connect"); shot(g, "6-unsupported")
def looks(g):
    connect(g, KISS % "0.1.0")
    for scheme in "light", "dark":
        g.emulate_media(color_scheme=scheme)
        for w in 320, 390, 1100: g.set_viewport_size({"width": w, "height": 800}); assert g.evaluate("document.documentElement.scrollWidth <= innerWidth"), w; shot(g, "7-%s-%d" % (scheme, w))
MOCK = """const long = n => `0000${n}-0000-1000-8000-00805f9b34fb`; let F, dev, busy = false; window.overlaps = 0;
const one = async f => { if (busy) { overlaps++; throw new Error("GATT operation already in progress."); } busy = true; try { await new Promise(r => setTimeout(r)); return await f(); } finally { busy = false; } };
class Dev extends EventTarget { id = "mock"; name = "TIDRADIO KIT"; l = null;
  gatt = { connect: () => one(async () => { this.l = await dev.open(); this.l.onlost(() => this.dispatchEvent(new Event("gattserverdisconnected"))); }), disconnect: () => this.l?.close(),
    getPrimaryServices: () => one(async () => ["ff", "ae"].map(p => ({ uuid: long(p + "00"), getCharacteristics: () => one(async () => [...this.l.chars].filter(k => k.startsWith(p)).map(k => { const l = this.l, w = b => one(() => l.write(k, b)),
      c = Object.assign(new EventTarget(), { uuid: long(k), writeValueWithResponse: w, writeValueWithoutResponse: w, startNotifications: () => one(async () => l.listen(k, d => { c.value = new DataView(d.buffer, d.byteOffset, d.byteLength); c.dispatchEvent(new Event("characteristicvaluechanged")); })) }); return c; })) }))) } }
Object.defineProperty(navigator, "bluetooth", { value: { async requestDevice(o) { window.asked = o; F = await import("/js/fake.js"); dev = window.fakeBl1 = new F.FakeBl1(window.dump ? Uint8Array.from(atob(window.dump), c => c.charCodeAt(0)) : F.demo("0").stock); const { inspect } = await import("/js/jl.js"); dev.key = inspect(dev.flash).key; return new Dev(); } } });"""
def layout_and_licences(g):                    # as a visitor sees it, without the demo's note
    if not os.path.exists(B): return "skipped: no build/web"
    u = serve(B); g.goto(u); box = lambda s: g.locator(s).bounding_box(); a, c, p = box("main > .alert-warning"), box("#h-unit"), box("#photo")
    assert p["y"] + p["height"] <= a["y"] and abs(a["width"] - c["width"]) < 4 and abs(p["x"] + p["width"] / 2 - a["x"] - a["width"] / 2) < 2, (a, c, p); shot(g, "8-plain")
    for f in "NOTICE", "Apache-2.0", "MIT": assert g.request.get(u + "licences/" + f + ".txt").ok, f
def unknown_battery(g):                         # a second connection to stock
    connect(g); g.click("#connect"); g.wait_for_function("document.querySelector('#info').innerText.includes('unknown')"); idle(g); assert not g.is_visible("#low") and g.is_enabled("#install"); has(text(g, "#nobattery"), "fully charged"); shot(g, "9-unknown")
def the_year(g): g.clock.set_fixed_time("2031-05-01T12:00:00Z"); g.goto(U); g.wait_for_function("document.querySelector('footer').innerText.includes('M9RLD - 2031')")
def rows(g): return [" ".join(x.split()) for x in g.evaluate("[...document.querySelectorAll('#menu li')].map(l => [...l.children].map(c => c.textContent).join(' '))")]
def take(g, v): g.click("#version"); g.click("#menu li[data-v='%s']" % v); assert chosen(g) == v and not g.is_visible("#menu")
def chosen(g): return g.evaluate("document.querySelector('#version').value")
def version_list(g):
    connect(g); l = rows(g); assert l == ["0.3.0-beta02 Beta 2026-12-20", "0.3.0-beta01 Beta 2026-12-10", "0.2.0 Latest 2026-11-28", "0.1.0 2026-11-02"], l
    assert chosen(g) == "0.2.0" and not g.is_visible("#notes"); take(g, "0.3.0-beta02"); has(text(g, "#what"), "is a beta"); shot(g, "10-versions")
    with g.expect_download(timeout=40000): g.click("#install")
    assert text(g, "#go") == "Install KISS 0.3.0-beta02" and g.is_disabled("#version"); g.check("#have"); g.click("#go"); has(result(g, "ok"), "KISS 0.3.0-beta02 is running"); has(rows(g)[0], "Beta Installed"); assert not g.is_visible("#install")
    take(g, "0.1.0"); has(text(g, "#what"), "older"); g.click("text=Go back to 0.1.0"); has(result(g, "ok"), "KISS 0.1.0 is running")
def version_keys_and_columns(g):
    connect(g, KISS % "0.3.0-beta01"); g.focus("#version"); g.keyboard.press("ArrowDown"); assert g.is_visible("#menu"); shot(g, "11-menu")
    x = g.evaluate("[...document.querySelectorAll('#menu .badge')].map(b => [b.textContent, Math.round(b.getBoundingClientRect().left)])"); assert len({p for t, p in x if t != "Installed"}) == 1 and len(x) == 4, x
    g.keyboard.press("ArrowDown"); g.keyboard.press("Enter"); assert chosen(g) == "0.2.0" and not g.is_visible("#menu"); g.keyboard.press("ArrowDown"); g.keyboard.press("End"); g.keyboard.press("Escape"); assert chosen(g) == "0.2.0" and not g.is_visible("#menu")
    g.click("#version"); g.click("h1"); assert not g.is_visible("#menu")
    for w in 390, 320: g.set_viewport_size({"width": w, "height": 800}); g.click("#version"); assert g.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('#menu .badge')].every(b => b.getBoundingClientRect().right <= document.querySelector('#menu').getBoundingClientRect().right)"), w; shot(g, "12-menu-%d" % w); g.keyboard.press("Escape")
def what_is_offered(g):                        # a beta isn't offered by itself, and nor is an older stable version
    connect(g, KISS % "0.3.0-beta01"); assert chosen(g) == "0.3.0-beta01" and not g.is_visible("#install"); connect(g, KISS % "0.2.0-beta07"); assert text(g, "#install") == "Update to 0.2.0"; connect(g, KISS % "0.0.0-dev"); assert text(g, "#install") == "Update to 0.2.0"
def only_betas(g):
    g.goto(U + "?demo=0.01&pace=0.02&betas"); g.wait_for_selector("#version"); assert chosen(g) == "" and text(g, "#version") == "Choose a version"; g.click("#connect"); g.wait_for_selector("#info:visible"); idle(g); assert g.is_disabled("#install"); has(text(g, "#what"), "Choose a version"); take(g, "0.3.0-beta01"); assert g.is_enabled("#install")
def no_releases(g): g.goto(U + "?demo=0.01&pace=0.02&none"); g.wait_for_selector("#none:visible"); has(text(g, "#none"), "No firmware"); assert not g.is_visible("#version"); g.click("#connect"); g.wait_for_selector("#info:visible"); idle(g); assert g.is_disabled("#install") and g.is_visible("#settings")
def built_site(g):                             # the built page and its firmware, through a made-up navigator.bluetooth, at the real pace
    if not os.path.exists(B): return "skipped: no build/web"
    if not os.path.exists(DUMP): return "skipped: no dump of a stock unit"
    g.add_init_script("window.dump = '%s'" % base64.b64encode(open(DUMP, "rb").read()).decode())
    g.add_init_script(MOCK); g.goto(serve(B)); g.wait_for_function("document.querySelector('#menu li')"); g.click("#connect"); g.wait_for_selector("#info:visible"); idle(g); has(text(g, "#info"), "TIDRADIO Ver1007")
    with g.expect_download(timeout=40000): g.click("#install")
    g.check("#have"); g.click("#go"); has(result(g, "ok"), "is running"); assert g.evaluate("overlaps") == 0 and g.evaluate("!!localStorage['bl1:mock'] && fakeBl1.bootKept")

tests = {k: v for k, v in list(globals().items()) if callable(v) and getattr(v, "__code__", None) and v.__code__.co_varnames[:1] == ("g",) and k not in ("shot", "text", "rows", "chosen", "take", "connect", "idle", "result") and only in k}
U = serve(W)
def go(names):                                 # each worker has a browser of its own
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for n in names:
            c = b.new_context(accept_downloads=True); g = c.new_page(); g.set_default_timeout(15000); errs = []; g.on("pageerror", lambda e: errs.append(str(e)))
            try: r = tests[n](g); assert not errs, errs; out.append((n, None, r))
            except Exception:
                try: l = g.evaluate("document.querySelector('#log').textContent")[-900:]
                except Exception: l = ""
                out.append((n, traceback.format_exc()[-1200:] + l, None))
            c.close()
        b.close()
    return out
N = 3; ks = list(tests); bad = 0
with concurrent.futures.ThreadPoolExecutor(N) as ex:
    for l in ex.map(go, [ks[i::N] for i in range(N)]):
        for n, e, r in l: bad += e is not None; print("%-28s %s" % (n.replace("_", " "), e or r or "ok"))
print("%d tests, %d failed" % (len(ks), bad)); sys.exit(bool(bad or not ks))
