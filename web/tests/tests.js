// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// Run by run.py in a browser. Each test throws if it fails.
import * as J from "../js/jl.js"; import { reply } from "../js/e1.js"; import * as F from "../js/fake.js"; import { Unit, checkSame, NoRead } from "../js/flow.js";
const eq = (a, b, m) => { if (a !== b) throw new Error(`${m || "expected"}: ${JSON.stringify(b)}, got ${JSON.stringify(a)}`); }, ok = (x, m) => { if (!x) throw new Error(m); };
const fails = async (f, re) => { try { await f(); } catch (e) { if (!re.test(e.message)) throw new Error(`wrong error: ${e.message}`); return e; } throw new Error(`should have failed: ${re}`); };
const get = async p => { const r = await fetch(p); return r.ok ? new Uint8Array(await r.arrayBuffer()) : null; };
const V = "9.9.9", D = F.demo(V), quick = ms => new Promise(r => setTimeout(r, ms > 1000 ? 5 : 1));
const mem = () => { const m = {}; return { m, getItem: k => m[k] ?? null, setItem: (k, v) => { m[k] = v; } }; };
const make = (flash = D.stock, o = {}, store = mem()) => { const dev = new F.FakeBl1(flash, o), log = [], u = new Unit(dev, { log: s => log.push(s), store, pause: quick }); return { dev, u, log, store }; };
async function full(t) {                       // stock to KISS, the way the page does it
  const { u } = t; await u.identify(); await u.loader(D.backup); const b = await u.backup(); const retries = await u.install(J.packKiss(D.kiss, u.unit.key, u.unit.boot)); return { b, retries, i: await u.finish() };
}
export const tests = {
  "login: JieLi's own answer"() { const h = s => Uint8Array.from(s.match(/../g).map(x => parseInt(x, 16))); ok(J.same(reply(h("00b9fc665b4eafe4bae08e8b09cee69c2a")), h("01ccadf91554a350f47ae69f6e066cc0b5")), "wrong answer"); },
  async "real files: same packages as the Python tools"() {
    const [dump, fw, kiss, stock] = await Promise.all(["dump", "ufw", "kiss", "stock"].map(n => get("/real/" + n))); if (!dump || !kiss) return "skipped, needs a dump and a build";
    const i = J.inspect(dump); eq(i.stock, "Ver1007"); eq(i.kiss, null); ok(J.same(J.packKiss(fw, i.key, dump.slice(0, i.base)), kiss), "the KISS package differs"); ok(J.same(J.packApp(fw, dump, dump.slice(0, i.base)), stock), "the stock package differs");
    dump[0x9000] ^= 1; await fails(() => J.inspect(dump), /Damaged/);
  },
  "image checks"() {
    const i = J.inspect(D.stock); eq(i.key, F.KEY); eq(i.stock, "Ver1007"); eq(i.kiss, null); const d = D.stock.slice(); d[0x26500] ^= 4; let e; try { J.inspect(d); } catch (x) { e = x; } ok(/Damaged/.test(e?.message), "a changed byte wasn't noticed");
    try { e = null; J.inspect(new Uint8Array(0x80000)); } catch (x) { e = x; } ok(/No application/.test(e?.message), "an empty file was accepted");
    const u = D.kiss.slice(); u[0x5000] ^= 1; try { e = null; J.files(u); } catch (x) { e = x; } ok(/damaged/.test(e?.message), "a damaged package was accepted");
  },
  async "stock to KISS and back"() {
    const t = make(); t.dev.cfg = { name: "My BL-1", code: 5, kiss: 115200 }; const { b, i, retries } = await full(t);
    eq(retries, 0); eq(i.kiss, V); eq(i.name, "My BL-1", "name kept"); eq(i.baud, 38400, "rate kept"); ok(t.dev.bootKept, "the boot part was changed"); ok(J.same(b.image.subarray(0, 0x26900), D.stock.subarray(0, 0x26900)), "the backup differs");
    await t.u.loader(D.backup); const p = await t.u.probe(); checkSame(b.info, b.image, p); await t.u.install(J.packApp(D.kiss, b.image, p.boot)); const j = await t.u.finish(); eq(j.kiss, null); eq(j.version, "Ver1007"); eq(j.name, "My BL-1");
    ok(J.same(t.dev.flash.subarray(0, 0x26900), D.stock.subarray(0, 0x26900)), "stock isn't back as it was: " + [...t.dev.flash.subarray(0, 0x26900).entries()].filter(([k, x]) => x !== D.stock[k]).map(x => x[0].toString(16)).slice(0, 5));
  },
  async "back to the firmware it has, after a backup only"() { const t = make(), { u } = t; await u.identify(); await u.loader(D.backup); const b = await u.backup(); await u.install(J.packApp(D.kiss, b.image, u.unit.boot)); eq((await u.finish()).version, "Ver1007"); },
  async "link cut at every stage"() {
    for (const [stage, n] of [[1, 20], [1, 130], [2, 3], [2, 14], [2, 100], [2, 200]]) {
      let done = false, k = 0; const t = make(D.stock, { cut: (_, s) => s === stage && !done && ++k === n && (done = true) });
      if (stage === 1) { await t.u.identify(); await fails(() => t.u.loader(D.backup), /dropped/); t.u.close(); }
      const r = await full(t); eq(r.i.kiss, V, `stage ${stage}, block ${n}`); ok(done, "never cut"); if (stage === 2) eq(r.retries, 1);
    }
  },
  async "answers lost while installing"() { let n = 0; const t = make(D.stock, { drop: () => t.dev.loader && [9, 50, 51].includes(++n) }); const r = await full(t); eq(r.i.kiss, V); ok(t.log.some(s => /sent again/.test(s)), "nothing was sent again"); },
  async "answers lost while backing up"() { const t = make(D.stock, { dropRead: n => n === 5 || n === 300 }); eq((await full(t)).i.kiss, V); },
  async "browser closed in the middle of installing: goes on without a backup file"() {
    const store = mem(), t = make(D.stock, { cut: (_, s) => s === 2 && t.on && ++t.k > 60 }, store); t.k = 0; await t.u.identify(); await t.u.loader(D.backup); const b = await t.u.backup(); t.on = true;
    await fails(() => t.u.install(J.packKiss(D.kiss, t.u.unit.key, t.u.unit.boot)), /didn't finish/); t.on = false; t.u.close();
    const u = new Unit(t.dev, { store, pause: quick }), i = await u.identify(); ok(i.loader, "should be in the loader"); const p = await u.probe(); eq(p.key, F.KEY, "remembered key"); await u.install(J.packKiss(D.kiss, p.key, p.boot)); eq((await u.finish()).kiss, V);
    const w = new Unit(t.dev, { store: mem(), pause: quick }); await w.identify(); await w.loader(D.backup); t.dev.flash.fill(255, 0x1400, 0x1500); const q = await w.probe(); eq(q.key, undefined, "no key known"); checkSame(b.info, b.image, q);
  },
  async "another BL-1's backup is refused"() { const t = make(); await t.u.identify(); await t.u.loader(D.backup); const p = await t.u.probe(), o = D.stock.slice(); o[0x3EF03] ^= 1; await fails(() => checkSame(J.inspect(o), o, p), /another BL-1/); },
  async "battery: stock answers rightly only once"() {
    const { t, u } = (x => ({ t: x, u: x.u }))(make()); eq((await u.identify()).battery, 90, "first"); eq((await u.identify()).battery, null, "second"); await u.restart(); eq((await u.identify()).battery, 90, "after a restart"); eq(t.dev.battery, 90, "the real one");
  },
  async "unknown firmware, low battery, wrong boot loader"() {
    const x = D.stock.slice(); x.set(F.image({ text: "TID BLE SLAVE Module Ver1008 ", key: F.KEY })); let t = make(x); eq((await t.u.identify()).known, false); await fails(() => t.u.loader(D.backup), /doesn't know/);
    t = make(); t.dev.battery = 12; await t.u.identify(); await fails(() => t.u.loader(D.backup), /Charge/); eq(t.dev.blocks, 0, "blocks sent");
    const b = D.stock.slice(0, 0x1400); b[40] ^= 1; await fails(() => J.packKiss(D.kiss, F.KEY, b), /another boot loader/);
  },
  async "JieLi's own loader: says it can't read"() { const t = make(); await t.u.identify(); await t.u.loader(D.backup); t.dev.canRead = false; ok(await fails(() => t.u.probe(), /can't read/) instanceof NoRead, "wrong kind of error"); },
  async "an update left open by an earlier try"() { const t = make(); t.dev.stuck = true; await t.u.identify(); const s = Date.now(); await t.u.loader(D.backup); ok(t.dev.loader, "not in the loader"); ok(t.dev.log.includes("AT+RST"), "no restart"); return `${Date.now() - s} ms`; },
  async "auto-off: kept by an update, and left out for older firmware"() {
    const t = make(); await full(t); eq(t.u.info.autoOff, 60, "default"); eq(await t.u.settings({ autoOff: 0 }), 1); eq(t.u.info.autoOff, 0, "never"); eq(await t.u.settings({ autoOff: 0 }), 0);
    await t.u.loader(D.backup); const p = await t.u.probe(); await t.u.install(J.packKiss(D.kiss, p.key, p.boot)); eq(t.dev.cfg.off, 60, "the simulator should forget it"); eq((await t.u.finish()).autoOff, 0, "kept by an update");
    const o = make(F.image({ text: "TID BLE SLAVE Module Ver1007 +KISSVER: 0.2.0\r\n", key: F.KEY, kiss: true })); await o.u.identify(); eq(o.u.info.autoOff, null, "0.2.0"); eq(await o.u.settings({ autoOff: 10 }), 0); ok(!o.dev.log.some(s => s.startsWith("AT+AUTOOFF=")), "sent to 0.2.0");
  },
  async "settings"() {
    const t = make(); await full(t); eq(await t.u.settings({ name: "Shack", baud: 9600, kissBaud: 57600 }), 3); const i = t.u.info; eq(i.name, "Shack"); eq(i.baud, 9600); eq(i.kissBaud, 57600); eq(await t.u.settings({ name: "Shack", baud: 9600, kissBaud: 57600 }), 0);
    await fails(() => t.u.settings({ name: "x".repeat(33) }), /1 to 32/); await fails(() => t.u.settings({ name: "a\r\nb" }), /plain/); await fails(() => t.u.settings({ baud: 1200 }), /can't use/);
  },
};
