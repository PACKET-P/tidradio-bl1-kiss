// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// What the page does with a BL-1, without the page: identify, back up, install, settings. Works on the real one and on fake.js's.
import { Rcsp, Silent, NotLoader, Refused, sleep } from "./rcsp.js";
import { find, inspect, packApp, packKiss, same } from "./jl.js";
export const KNOWN = "Ver1007", FLASH = 0x80000, ADDR = 0x3EF00, SECTOR = 4096, BAUDS = { 9600: 2, 38400: 5, 57600: 6, 115200: 7 };
export const AUTO_OFF = { 0: "Never", 10: "10 minutes", 30: "30 minutes", 60: "1 hour", 120: "2 hours" };
export const KISS_BAUDS = [1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200];
const b64 = d => btoa(String.fromCharCode(...d)), unb64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
export class NoRead extends Error {}           // the loader is JieLi's own, without our read command

export class Unit {
  constructor(dev, { log = () => {}, store = null, pause = sleep } = {}) { Object.assign(this, { dev, log, store, pause, link: null, r: null, info: null, before: null }); }
  // ---- connection ----
  async open(tries = 6) {
    if (this.link && !this.link.lost) return this.link;
    for (let t = 1; ; t++) {
      try { this.r = null; this.link = await this.dev.open(); this.at_ = []; this.link.listen("ff21", d => this.at_.push(...d)); return this.link; }
      catch (e) { this.log(`connecting, try ${t}: ${e.message}`); if (t >= tries) throw new Error("Can't connect to the BL-1. Is it switched on, close by, and not connected to anything else?"); await this.pause(2000); }
    }
  }
  close() { this.link?.close(); this.link = this.r = null; }
  async rcsp(tries) {                          // logged in
    for (let t = 1; ; t++) {
      await this.open(tries); if (this.r) return this.r;
      try { return this.r = await new Rcsp(this.link, this.log).login(); }
      catch (e) { this.log(e.message); this.close(); if (t === 3) throw e; await this.pause(2000); }
    }
  }
  // ---- the firmware's text commands ----
  async at(cmd) {                              // the answer's text, "" if it doesn't know the command
    this.at_.length = 0; await this.link.write("ff22", new TextEncoder().encode(cmd + "\r\n"));
    let s = "", quiet = 0;
    while (quiet < 1200 && !/(OK|ERROR)$/.test(s)) { await this.pause(50); const t = new TextDecoder().decode(Uint8Array.from(this.at_.filter(b => b))).trim(); quiet = t === s ? quiet + 50 : 0; s = t; }
    this.log(`${cmd}: ${JSON.stringify(s)}`); return s;
  }
  async identify() {
    await this.open(); const i = { loader: !this.link.chars.has("ff22") };
    if (!i.loader) {
      const get = async (c, re) => re.exec(await this.at(c))?.[1] ?? null;
      i.version = await get("AT+GMR", /VERSION: .*?(Ver\S+)/); i.kiss = await get("AT+KISSVER?", /KISSVER: (\S+)/); i.name = await get("AT+NAME?", /NAME: (.*?)[\r\n]/);
      i.baud = Number(await get("AT+BAUD?", /BAUD: (\d+)/)); 
      i.battery = await get("AT+BATV?", /BATV: (\d+)/); i.battery = i.battery === null ? null : Number(i.battery);
      if (!i.kiss && i.battery === 0) i.battery = null;     // stock only answers rightly once after a start, then always 0: docs/STOCK-FIRMWARE.md
      i.kissBaud = i.kiss ? Number(await get("AT+KISSBAUD?", /KISSBAUD: (\d+)/)) : null; i.known = i.version === KNOWN;
      const off = i.kiss ? await get("AT+AUTOOFF?", /AUTOOFF: (\d+)/) : null; i.autoOff = off === null ? null : Number(off);    // null: older firmware, without it
      this.before = { name: i.name, baud: i.baud, kissBaud: i.kissBaud, autoOff: i.autoOff };
    }
    return this.info = i;
  }
  async restart() {
    try { await this.link.write("ff22", new TextEncoder().encode("AT+RST\r\n")); } catch { /* stock restarts without confirming */ }
    await this.pause(1000); this.close(); await this.pause(4000);
  }
  async settings({ name, baud, kissBaud, autoOff }) {   // only what differs is written; then a restart, which the name and the programming rate need
    await this.open(); const i = this.info, ok = async c => { if (!/OK$/.test(await this.at(c))) throw new Error("The BL-1 refused a setting."); }; let n = 0;
    if (name != null && name !== i.name) {
      const l = new TextEncoder().encode(name).length; if (!l || l > 32 || /[^\x20-\x7e]/.test(name)) throw new Error("The name must be 1 to 32 plain letters, digits or signs.");
      await ok("AT+NAME=" + name); n++;
    }
    if (baud && baud !== i.baud) { if (!BAUDS[baud]) throw new Error("The BL-1 can't use this baud rate."); await ok("AT+BAUD=" + BAUDS[baud]); n++; }
    if (kissBaud && i.kiss && kissBaud !== i.kissBaud) { await ok("AT+KISSBAUD=" + kissBaud); n++; }
    if (autoOff != null && i.autoOff !== null && autoOff !== i.autoOff) { await ok("AT+AUTOOFF=" + autoOff); n++; }
    if (n) { await this.restart(); await this.identify(); }
    return n;
  }
  // ---- the loader ----
  async loader(pack, progress = () => {}) {    // store the loader that can read the flash, and restart into it
    await this.open(); if (!this.link.chars.has("ff22")) return;
    if (!this.info?.known) throw new Error("This BL-1 has a firmware this page doesn't know, so it is left alone.");
    if (!this.charged && this.info.battery !== null && this.info.battery < 20) throw new Error("Charge the BL-1 first: its battery is below 20%.");
    for (let t = 0; ; t++) {
      const r = await this.rcsp(); let s;
      try { s = await r.stage(pack, false, progress); }
      catch (e) {
        if (!(e instanceof Silent) || t) throw e;     // an earlier try was cut short, and the firmware still waits for the rest of it
        this.log("an earlier update is still open: restarting"); await this.restart(); continue;
      }
      if (s !== 0x80) throw new Error("The BL-1 didn't accept the loader. Nothing was changed.");
      await r.ask(0x0B, [0]);                  // it now disconnects by itself. Without this it stays silent until it is switched off
      for (let k = 0; k < 50 && !this.link.lost; k++) await this.pause(200);
      this.close(); await this.pause(3000); await this.rcsp(12);
      if (this.link.chars.has("ff22")) throw new Error("The BL-1 started its firmware instead of the loader.");
      return;
    }
  }
  async read(list, got) {
    for (let t = 1; ; t++) {
      try { return await (await this.rcsp(12)).read(list, got); }
      catch (e) { if (e instanceof Refused) throw e.status === 2 ? new NoRead("This loader can't read the flash.") : e; this.log(e.message); this.close(); if (t === 4) throw e; }
    }
  }
  remember(u) { this.unit = u; try { this.store?.setItem("bl1:" + this.dev.id, JSON.stringify({ key: u.key, boot: b64(u.boot) })); } catch { /* private window */ } return u; }
  recall() { try { const s = JSON.parse(this.store?.getItem("bl1:" + this.dev.id)); return s && { key: s.key, boot: unb64(s.boot) }; } catch { return null; } }
  async probe() {                              // what a package needs to know of this unit: its boot part and chip key, and its address to tell it by
    const l = []; for (let o = 0; o < 0x1440; o += 240) l.push([o, Math.min(240, 0x1440 - o)]);
    const m = await this.read([...l, [ADDR, 10]]), d = new Uint8Array(0x1440); for (const [o] of l) d.set(m.get(o), o);
    const addr = m.get(ADDR); let f = null; try { f = find(d); } catch { /* the application is gone: a broken update */ }
    const u = f ? { key: f.key, boot: d.slice(0, f.base) } : this.recall();
    return u ? { ...this.remember(u), addr } : { addr };
  }
  async backup(progress = () => {}) {          // the whole flash, checked: {image, info}
    const all = []; for (let o = 0; o < FLASH; o += SECTOR) all.push([o, 0]);
    const blank = await this.read(all), used = all.map(a => a[0]).filter(o => !blank.get(o)[0]), d = new Uint8Array(FLASH).fill(255); let n = 0;
    for (const s of used) {
      const l = []; for (let o = s; o < s + SECTOR; o += 240) l.push([o, Math.min(240, s + SECTOR - o)]);
      for (const [o, x] of await this.read(l)) d.set(x, o); progress(++n / used.length);
    }
    const spots = []; for (let o = 0; o < FLASH; o += 0x5000) spots.push([o, 64]);
    for (const [o, x] of await this.read(spots)) if (!same(x, d.subarray(o, o + 64))) throw new Error("The flash reads differently the second time.");
    const info = inspect(d); this.remember({ key: info.key, boot: d.slice(0, info.base) }); return { image: d, info };
  }
  async install(pack, progress = () => {}) {   // the loader checks everything before it starts the firmware, and can always start over
    let why;
    for (let t = 0; t < 4; t++) {
      try {
        const r = await this.rcsp(12), s = await r.stage(pack, true, progress);
        if (!s) { await r.send(0xC0, 0xE7, [r.next(), 0]); await this.pause(1000); this.close(); return t; }
        why = `code ${s}`;
      } catch (e) { if (e instanceof NotLoader) { if (t) { this.close(); return t; } throw e; } why = e.message; }
      this.log(`installing failed (${why}), trying again`); this.close(); await this.pause(3000);
    }
    throw new Error("Installing didn't finish. The BL-1 is still in its loader: leave it on, connect again and repeat.");
  }
  async finish() {                             // after a restart: is it the right firmware, and are the settings back?
    await this.pause(4000); const was = this.before; let i = await this.identify();
    if (i.loader) throw new Error("The BL-1 is still in its loader. Connect again and repeat the installation.");
    if (was) { await this.settings({ name: was.name && !/[^\x20-\x7e]/.test(was.name) ? was.name : null, baud: BAUDS[was.baud] ? was.baud : null, kissBaud: was.kissBaud, autoOff: was.autoOff }); i = this.info; }
    return i;
  }
}
export function checkSame(info, image, unit) { // is this backup of the unit at hand?
  if (unit.key !== undefined && info.key !== unit.key || unit.addr && !same(image.subarray(ADDR, ADDR + 10), unit.addr)) throw new Error("This backup is from another BL-1.");
}
export { inspect, packApp, packKiss };
