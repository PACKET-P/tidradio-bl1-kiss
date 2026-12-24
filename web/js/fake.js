// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// A simulated BL-1 for the demo and the tests: the firmware's side of the protocol, a flash, and the update loader's checks. It holds nothing of
// TIDRADIO's or JieLi's: image() makes up a flash image of the same layout. Tests can give it real ones instead.
import { area, cat, crc16, entry, files, find, scramble, sections } from "./jl.js";
import { reply } from "./e1.js";
const put16 = (d, o, v) => { d[o] = v; d[o + 1] = v >> 8; }, put32 = (d, o, v) => { put16(d, o, v); put16(d, o + 2, v >>> 16); }, enc = s => new TextEncoder().encode(s);
const be = (d, o, n) => { let v = 0; for (let i = 0; i < n; i++) v = v * 256 + d[o + i]; return v; };
function head(name, off, size, attr, last, data) { const h = new Uint8Array(32); if (data) put16(h, 2, crc16(data)); put32(h, 4, off); put32(h, 8, size); h[12] = attr; h[13] = 255; put16(h, 14, last); h.set(enc(name), 16); put16(h, 0, crc16(h.subarray(2))); return h; }
export function image({ text, key, kiss, boot = 1, size = 0x40000 }) {
  const vm = kiss ? 0x1ED00 : 0x26900, n = vm - 0x1400 - 0x1200 - 0x120, app = new Uint8Array(n); for (let i = 0, x = kiss ? 7 : 3; i < n; i++) app[i] = x = x * 197 + 31 & 255; app.set(enc(text), 0x800);
  const cfg = enc("made-up settings"), es = [head("app.bin", 0x120, n, 0x82, 0, app), head("cfg_tool.bin", 0x120 + n, 16, 0x82, 0, cfg), head("VM", vm, 0x3DF00 - vm, 0x12, 0), head("BTIF", 0x3EF00, 4096, 0x92, 1)];
  const body = cat(...es, new Uint8Array(0x100 - 128), app, cfg), p11 = new Uint8Array(4096).fill(0x11), plain = cat(head("app_area_head", 32, body.length + 32, 0, 0, body), body, head("p11_code.bin", 32, 4128, 0x82, 1, p11), p11);
  const d = new Uint8Array(size).fill(255), ub = new Uint8Array(4096).fill(0x42), isd = Uint8Array.of(boot, 2, 3, 4);
  d.set(scramble(cat(new Uint8Array(4), enc("made-up BL-1"), new Uint8Array(16))), 0); d.set(scramble(head("uboot.boot", 0xA0, 4096, 0x40, 0, ub)), 32);
  d.set(scramble(head("isd_config.ini", 0x10A0, 4, 2, 0, isd)), 64); d.set(scramble(head("app_dir_head", 0x1400, 0, 0x81, 1)), 96);
  d.set(cat(scramble(ub.subarray(0, 16)), scramble(ub.subarray(16))), 0xA0); d.set(isd, 0x10A0); d.set(area(plain, 0, plain.length, key), 0x1400); return d;
}
export function pack(list) {                   // [[name, data]...] as a .ufw
  let es = new Uint8Array(0), body = es; const off = 0x400;
  for (const [name, d] of list) { const e = new Uint8Array(80), full = cat(d, new Uint8Array(-d.length & 63).fill(255)); put16(e, 4, crc16(full)); put32(e, 8, off + body.length); put32(e, 12, d.length); put32(e, 16, full.length); e.set(enc(name), 64); es = cat(es, scramble(e)); body = cat(body, full); }
  const h = new Uint8Array(64); put16(h, 2, crc16(es)); put32(h, 4, off + body.length); put16(h, 8, list.length); put16(h, 0, crc16(h.subarray(2)));
  return cat(scramble(h), es, new Uint8Array(off - 64 - es.length).fill(255), body);
}
export const KEY = 0x5A3C;
export const demo = version => {               // the page's two packages, and the flash of a stock unit
  const flash = image({ text: "made-up", key: 0xFFFF, kiss: true, size: 0x1ED00 }), at = 0x1400;
  const k = image({ text: `TID BLE SLAVE Module Ver1007 +KISSVER: ${version}\r\n`, key: 0xFFFF, kiss: true, size: 0x1ED00 }), ota = new Uint8Array(67000).fill(0x55);
  const stock = new Uint8Array(0x80000).fill(255); stock.set(image({ text: "TID BLE SLAVE Module Ver1007 ", key: KEY })); stock.set([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0x3EF00);
  return { kiss: pack([["flash.bin", k], ["ota.bin", ota]]), backup: pack([["ota.bin", ota]]), stock };
};
export class FakeBl1 {
  // options: ms = a wait per block; drop = {op: [n...]} leaves out those requests; cut(n, stage) -> true cuts the link
  constructor(flash, o = {}) { Object.assign(this, { flash: flash.slice(), id: "fake", name: "TIDRADIO KIT", o, cfg: { name: "TIDRADIO KIT", code: 7, kiss: 115200, off: 60 }, loader: false, canRead: false, battery: 90, blocks: 0, log: [] }); }
  get fw() { const { base, key } = find(this.flash), n = sections(this.flash, base, key)[0].size, p = area(this.flash, base, base + n, key); let s = ""; for (let i = 0; i < p.length; i += 8192) s += String.fromCharCode(...p.subarray(i, i + 8192)); return { kiss: /\+KISSVER: ([\w.-]+)/.exec(s)?.[1], ver: /Module (Ver\d+)/.exec(s)?.[1] }; }
  async open() {
    await wait(this.o.ms); if (this.off) throw new Error("No connection.");
    this.l?.close(); if (this.loader && this.leaving) { this.loader = this.leaving = false; }
    const fns = {}, lost = [], me = this, l = { chars: new Set(this.loader ? ["ae01", "ae02"] : ["ae01", "ae02", "ff01", "ff02", "ff21", "ff22"]), lost: false,
      listen(k, f) { (fns[k] ||= []).push(f); }, onlost(f) { lost.push(f); }, close() { if (!l.lost) { l.lost = true; lost.forEach(f => f()); } },
      async write(k, d) { if (l.lost) throw new Error("The connection dropped."); d = Uint8Array.from(d); if (k === "ff22") return me.at(l, d); if (k === "ae01") me.rx(l, d); } };
    l.say = (k, d) => queueMicrotask(() => { if (!l.lost) (fns[k] || []).forEach(f => f(d)); });
    l.fw = this.loader ? null : this.fw; l.buf = new Uint8Array(0); return this.l = l;
  }
  at(l, d) {
    const s = new TextDecoder().decode(d).trim(), c = this.cfg, t = x => l.say("ff21", enc(x)), v = s.split("=")[1]; this.log.push(s);
    if (s === "AT+RST") { l.close(); this.asked = false; this.stuck = false; this.cfg.live = { ...c }; return; }
    if (s === "AT+NAME?") t(`\r\n+NAME: ${(c.live || c).name}\r\nOK`); else if (s === "AT+BAUD?") t(`+BAUD: ${{ 2: 9600, 5: 38400, 6: 57600, 7: 115200 }[c.code]}bps\r\nOK`);
    else if (s.startsWith("AT+NAME=")) { c.name = v; t("\r\nOK"); } else if (s.startsWith("AT+BAUD=")) { if ("2567".includes(v)) c.code = Number(v); t("\r\nOK\0\0\0"); }
    else if (s === "AT+GMR") t(`+VERSION: TID BLE SLAVE Module ${l.fw.ver} \r\nOK`); else if (s === "AT+BATV?") { t(`\r\n+BATV: ${!l.fw.kiss && this.asked ? 0 : this.battery}\r\nOK`); this.asked = true; }
    else if (l.fw.kiss && s === "AT+KISSVER?") t(`+KISSVER: ${l.fw.kiss}\r\nOK`); else if (l.fw.kiss && s === "AT+KISSBAUD?") t(`+KISSBAUD: ${c.kiss}\r\nOK`);
    else if (l.fw.kiss && s.startsWith("AT+KISSBAUD=")) { c.kiss = Number(v); t("\r\nOK"); }
    else if (l.fw.kiss && !/^0\.[12]\./.test(l.fw.kiss) && s === "AT+AUTOOFF?") t(`+AUTOOFF: ${c.off}\r\nOK`);      // new in 0.3.0
    else if (l.fw.kiss && !/^0\.[12]\./.test(l.fw.kiss) && s.startsWith("AT+AUTOOFF=")) { c.off = Number(v); t("\r\nOK"); } else l.say("ff21", new Uint8Array(Math.min(20, d.length)));
  }
  rx(l, d) {
    if (!l.in) {                               // the login
      if (d[0] === 0 && d.length === 17) return l.say("ae02", reply(d));
      if (d[0] === 2) return l.say("ae02", l.ch = Uint8Array.from({ length: 17 }, (_, i) => i * 11 % 256));
      if (d[0] === 1 && l.ch && reply(l.ch).every((b, i) => b === d[i])) { l.in = true; return l.say("ae02", d.length && Uint8Array.of(2, 112, 97, 115, 115)); }
      return;
    }
    l.buf = cat(l.buf, d);
    while (l.buf.length >= 8) { const n = be(l.buf, 5, 2); if (l.buf.length < 8 + n) return; const f = l.buf.slice(0, 8 + n); l.buf = l.buf.slice(8 + n); this.cmd(l, f[3], f[4], f.slice(7, 7 + n)); }
  }
  tx(l, flags, op, body) { l.say("ae02", cat(Uint8Array.of(0xFE, 0xDC, 0xBA, flags, op, body.length >> 8, body.length & 255), Uint8Array.from(body), Uint8Array.of(0xEF))); }
  cmd(l, flags, op, b) {
    if (!(flags & 0x80)) { if (op === 0xE5) l.got?.(b); return; }
    const sn = b[0], ok = (...x) => this.tx(l, 0, op, [0, sn, ...x]);
    if (op === 0xE1) return ok(0, 0, 0, this.loader ? 64 : 0, 0, this.loader ? 66 : 0);
    if (op === 0xE2) { ok(this.battery < 10 ? 1 : 0); if (!this.loader) this.first(l); return; }
    if (op === 0xE3 && this.loader) { ok(0, 0, 0, 0); this.second(l); return; }
    if (op === 0xE6) return ok(l.result ?? 2);
    if (op === 0x0B) { ok(); this.loader = true; setTimeout(() => l.close(), 1); return; }
    if (op === 0xE7) { ok(); if (l.result === 0) this.loader = this.asked = false; setTimeout(() => l.close(), 1); return; }
    if (op === 0xF0 && this.loader && this.canRead) {
      if (this.o.dropRead?.(this.reads = (this.reads || 0) + 1)) return;
      const a = be(b, 1, 4), n = b[5]; if (b.length !== 6 || n > 240 || a + (n || 4096) > 0x80000) return this.tx(l, 0, op, [3, sn]);
      return n ? wait(this.o.ms).then(() => ok(...this.flash.subarray(a, a + n))) : ok(this.flash.subarray(a, a + 4096).every(x => x === 255) ? 1 : 0);
    }
    this.tx(l, 0, op, [2, sn]);
  }
  async get(l, off, n) {                       // ask the page for a block; null if it can't be had
    if (l.lost) return null; await wait(this.o.ms); if (this.o.cut?.(++this.blocks, this.loader ? 2 : 1)) { l.close(); return null; }
    const sn = l.n = (l.n || 0) + 1 & 255;
    return new Promise(res => {
      const t = setTimeout(() => res(null), 2000);
      l.got = b => { if (b[1] !== sn) return; if (this.o.drop?.(this.blocks)) { this.blocks++; return; } clearTimeout(t); l.got = null; res(b.slice(2)); };
      l.lost ? res(null) : this.tx(l, 0xC0, 0xE5, [sn, off >>> 24, off >> 16 & 255, off >> 8 & 255, off & 255, n >> 8, n & 255]);
    });
  }
  async whole(l, off, size, from = 0) { const r = new Uint8Array(size); for (let o = (size - 1 >> 9) << 9; o >= from; o -= 512) { const x = await this.get(l, off + o, Math.min(512, size - o)); if (!x) return null; r.set(x, o); } return r; }
  async list(l) { const h = await this.whole(l, 0, 0x400); if (!h) return null; const n = scramble(h.subarray(0, 64)); return Array.from({ length: n[8] }, (_, i) => { const e = scramble(h.subarray(64 + 80 * i, 144 + 80 * i)), v = new DataView(e.buffer); return { name: String.fromCharCode(...e.subarray(64)).split("\0")[0], off: v.getUint32(8, true), size: v.getUint32(12, true) }; }); }
  async first(l) {                             // the firmware: take the loader. A package with firmware in it must have the right key
    if (this.stuck) return; this.stuck = true; const fs = await this.list(l), f = fs?.find(f => f.name === "flash.bin"), o = fs?.find(f => f.name === "ota.bin"); if (!o) return;
    if (f) { const h = await this.whole(l, f.off + 0x1400, 32); if (!entry(area(h, 0, 32, find(this.flash).key)).ok) { l.result = 3; return this.end(l); } }
    this.tx(l, 0xC0, 0xE8, [l.n + 1 & 255, 0, 1, 5, 0]); const n = Math.min(o.size, 67136), d = await this.whole(l, o.off, n); if (!d) return;
    this.flash.fill(0, 0x2D000, 0x3DF00); this.canRead = fs.length === 1; this.cfg = { name: "TIDRADIO KIT", code: 7, kiss: 115200, off: 60 }; l.result = 0x80; this.stuck = false; this.end(l);
  }
  async second(l) {                            // the loader: write the application, top down, and check it as the real one does
    const fs = await this.list(l), f = fs?.find(f => f.name === "flash.bin"); if (!f) { if (fs) { l.result = 4; this.end(l); } return; }
    const boot = await this.whole(l, f.off, 0x1400); if (!boot) return; this.bootKept = boot.every((b, i) => b === this.flash[i]);
    const n = f.size - 0x1400; this.tx(l, 0xC0, 0xE8, [l.n + 1 & 255, 0, n >> 16, n >> 8 & 255, n & 255]); this.flash.fill(255, 0x1400, 0x1500);
    const d = await this.whole(l, f.off + 0x1400, n); if (!d) return; this.flash.fill(255, 0x1400, 0x2D000); this.flash.set(d, 0x1400);
    const key = this.key ??= KEY; let good = false;
    try { good = sections(this.flash, 0x1400, key).every(s => crc16(area(this.flash, 0x1400, 0x1400 + s.o + s.size, key).subarray(s.o + 32)) === s.e.crc); } catch { /* bad */ }
    l.result = good ? 0 : 4; this.end(l);
  }
  end(l) { this.tx(l, 0xC0, 0xE5, [l.n = l.n + 1 & 255, 0, 0, 0, 0, 0, 0]); }
}
const wait = ms => ms ? new Promise(r => setTimeout(r, ms)) : Promise.resolve();
