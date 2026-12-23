// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// JieLi's RCSP protocol on service AE00, as in tools/bleupdate.py and tools/blestock.py. docs/FINDINGS.md has what was learnt about it.
import { reply } from "./e1.js";
import { cat, same } from "./jl.js";
export const sleep = ms => new Promise(r => setTimeout(r, ms));
export class Silent extends Error {}
export class NotLoader extends Error {}
export class Refused extends Error { constructor(op, status) { super(`The BL-1 refused command ${op.toString(16)} (${status}).`); this.status = status; } }
const WHY = { 1: "check failed", 2: "failed", 3: "wrong chip key", 4: "file error", 5: "wrong type", 9: "same file" };
const be = (d, o, n) => { let v = 0; for (let i = 0; i < n; i++) v = v * 256 + d[o + i]; return v; };
const u32 = v => [v >>> 24, v >> 16 & 255, v >> 8 & 255, v & 255];

export class Rcsp {
  constructor(link, log = () => {}) {
    this.link = link; this.log = log; this.sn = 0; this.buf = new Uint8Array(0); this.held = []; this.q = []; this.wake = () => {};
    link.listen("ae02", d => { this.q.push(d); this.wake(); }); link.onlost(() => this.wake());
  }
  async chunk(ms) {                            // the next notification, or null
    if (!this.q.length && !this.link.lost && ms > 0) await new Promise(r => { const t = setTimeout(r, ms); this.wake = () => { clearTimeout(t); r(); }; });
    if (this.q.length) return this.q.shift();
    if (this.link.lost) throw new Error("The connection dropped.");
    return null;
  }
  async login() {
    const mine = crypto.getRandomValues(new Uint8Array(17)); mine[0] = 0; await this.link.write("ae01", mine);
    const a = await this.chunk(5000); if (!a || !same(a, reply(mine))) throw new Error("The BL-1 gave the wrong answer to the login.");
    await this.link.write("ae01", Uint8Array.of(2, 112, 97, 115, 115)); const c = await this.chunk(5000);
    if (!c || c.length !== 17 || c[0]) throw new Error("The BL-1 didn't go on with the login.");
    await this.link.write("ae01", reply(c)); const ok = await this.chunk(5000);
    if (!ok || !same(ok, Uint8Array.of(2, 112, 97, 115, 115))) throw new Error("The BL-1 refused the login.");
    return this;
  }
  async send(flags, op, body) {
    const f = cat(Uint8Array.of(0xFE, 0xDC, 0xBA, flags, op, body.length >> 8, body.length & 255), Uint8Array.from(body), Uint8Array.of(0xEF));
    for (let i = 0; i < f.length; i += 180) await this.link.write("ae01", f.subarray(i, i + 180));
  }
  async frame(ms) {                            // {flags, op, body}, or null
    const end = Date.now() + ms;
    for (;;) {
      let i = 0; const b = this.buf; while (i + 2 < b.length && !(b[i] === 0xFE && b[i + 1] === 0xDC && b[i + 2] === 0xBA)) i++;
      if (i + 7 <= b.length) {
        const n = be(b, i + 5, 2);
        if (b.length >= i + 8 + n) { this.buf = b.slice(i + 8 + n); if (b[i + 7 + n] === 0xEF) return { flags: b[i + 3], op: b[i + 4], body: b.slice(i + 7, i + 7 + n) }; continue; }
      }
      const c = await this.chunk(end - Date.now()); if (!c) return null; this.buf = cat(this.buf, c);
    }
  }
  next() { return this.sn = this.sn + 1 & 255; }
  async ask(op, params = [], ms = 8000) {
    const sn = this.next(), end = Date.now() + ms; await this.send(0xC0, op, [sn, ...params]);
    for (let f; end > Date.now() && (f = await this.frame(end - Date.now()));) {
      if (f.flags & 0x80) { this.held.push(f); continue; }
      if (f.op === op && f.body[1] === sn) { if (f.body[0]) throw new Refused(op, f.body[0]); return f.body.slice(2); }
    }
    throw new Error(`The BL-1 didn't answer command ${op.toString(16)}.`);
  }
  async serve(image, progress) {               // hand out the parts of the file the BL-1 asks for, until it has them all
    let sent = 0, size = 0, last = [], again = 0;
    for (;;) {
      const f = this.held.shift() || await this.frame(last.length ? 800 : 5000);
      if (!f) {                                // an answer got lost: the loader waits 2 s for it, then spoils the update by going on without
        if (!last.length) throw new Silent("The BL-1 doesn't ask for the file.");
        if (++again > 20) throw new Error("The BL-1 stopped asking for the file.");
        this.log(`no request for 0.8 s: last answers sent again (${again})`); for (const l of last) await this.send(...l); continue;
      }
      again = 0; if (!(f.flags & 0x80)) continue;
      const sn = f.body[0], p = f.body.subarray(1);
      if (f.op !== 0xE5) { if (f.op === 0xE8) size = be(p, 0, 4); if (f.flags & 0x40) await this.send(0, f.op, [0, sn]); continue; }
      const off = be(p, 0, 4), n = be(p, 4, 2);
      if (!n && !off) { await this.send(0, 0xE5, [0, sn]); progress(1); return; }
      if (off + n > image.length) throw new Error("The BL-1 asked for data past the end of the file.");
      last = [...last.slice(-1), [0, 0xE5, cat(Uint8Array.of(0, sn), image.subarray(off, off + n))]]; await this.send(...last.at(-1)); sent += n;
      if (size) progress(Math.min(1, sent / size));
    }
  }
  async stage(image, second, progress = () => {}) {       // returns the BL-1's verdict
    const i = await this.ask(0xE1), off = be(i, 0, 4), n = be(i, 4, 2);
    if (second && off !== 64) throw new NotLoader("The update loader isn't running.");
    if (!second && off === 64) throw new Error("The update loader is already running.");
    const a = await this.ask(0xE2, n ? image.subarray(off, off + n) : [0]);
    if (a[0]) throw new Error(["", "The battery is too low.", "The BL-1 doesn't accept this file.", "The BL-1 already has this version."][a[0]] || `The BL-1 refuses the update (${a[0]}).`);
    if (second) await this.ask(0xE3);
    await this.serve(image, progress); const s = (await this.ask(0xE6, [], 15000))[0]; this.log(`result: ${{ 0: "success", 128: "loader stored" }[s] || WHY[s] || s}`); return s;
  }
  // [{address: length}...] as [[address, length]...]; length 0 asks "are these 4 KiB blank?". Only the loader from tools/mkbackup.py can do this
  async read(list, got = () => {}) {
    const todo = [...list].reverse(), wait = new Map(), r = new Map(); let window = 4, errors = 0;
    while (todo.length || wait.size) {
      while (todo.length && wait.size < window) { const [a, n] = todo.pop(), sn = this.next(); wait.set(sn, [a, n]); await this.send(0xC0, 0xF0, [sn, ...u32(a), n]); }
      const f = await this.frame(2000);
      if (!f) { if (++errors > 5) throw new Error("The BL-1 stopped answering."); window = 1; todo.push(...wait.values()); wait.clear(); continue; }
      if (f.flags & 0x80 || f.op !== 0xF0 || !wait.has(f.body[1])) continue;
      const [a, n] = wait.get(f.body[1]); wait.delete(f.body[1]);
      if (f.body[0]) throw new Refused(0xF0, f.body[0]);
      if (f.body.length !== (n || 1) + 2) throw new Error("The BL-1 sent a wrong length.");
      r.set(a, f.body.slice(2)); got(n);
    }
    return r;
  }
}
