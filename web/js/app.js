// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// The page. flow.js does the work; here is what is shown, and in which order things happen.
import { choose, supported } from "./ble.js";
import { sleep } from "./rcsp.js";
import { BAUDS, KISS_BAUDS, KNOWN, NoRead, Unit, checkSame, inspect, packApp, packKiss } from "./flow.js";
const $ = id => document.getElementById(id), show = (id, on = true) => { $(id).hidden = !on; }, q = new URLSearchParams(location.search), demo = q.has("demo");
let unit = null, fw = null, busy = false, lock = null, lines = [], fakeDev = null;
const log = s => { lines.push(`${new Date().toTimeString().slice(0, 8)} ${s}`); $("log").textContent = lines.join("\n"); };

async function firmware() {                    // the two packages this page installs from
  if (fw) return fw;
  if (demo) { const F = await import("./fake.js"), d = F.demo("0.0.0"); fakeDev = window.fakeBl1 = new F.FakeBl1(d.stock, { ms: Number(q.get("demo") || 4) }); return fw = { version: "0.0.0", ...d }; }
  const get = async p => { const r = await fetch("firmware/" + p, { cache: "no-cache" }); if (!r.ok) throw new Error("The firmware couldn't be loaded from this site."); return r; };
  const m = await (await get("manifest.json")).json(), [kiss, backup] = await Promise.all([m.kiss, m.backup].map(async f => {
    const d = new Uint8Array(await (await get(f.file)).arrayBuffer()), h = [...new Uint8Array(await crypto.subtle.digest("SHA-256", d))].map(b => b.toString(16).padStart(2, "0")).join("");
    if (h !== f.sha256) throw new Error("The firmware didn't load completely. Reload the page."); return d;
  }));
  return fw = { version: m.version, kiss, backup };
}

// ---- what is shown ----
function controls() { for (const b of document.querySelectorAll("button, #file, form input, form select")) if (!b.closest("#save") && b.id !== "copy") b.disabled = busy || b.id === "connect" && !demo && !supported() || ["install", "restore"].includes(b.id) && low() && !$("charged").checked; $("charged").disabled = busy; }
const low = () => { const i = unit?.info; return !!i && !i.loader && i.battery !== null && i.battery < 20; };
function render() {
  const i = unit?.info; show("info", i); show("actions", i); show("settings", i && !i.loader && i.known); show("hint", !i); $("connect").textContent = i ? "Connect again" : "Connect"; $("connect").className = i ? "btn btn-outline-secondary" : "btn btn-primary";
  if (!i) return;
  const rows = i.loader ? [["Firmware", "none running: it is waiting in its update loader"]] :
    [["Firmware", i.kiss ? `KISS ${i.kiss}` : `TIDRADIO ${i.version || "unknown"}`], ["Name", i.name], ["Battery", i.battery === null ? "unknown" : `${i.battery}%`]];
  $("info").replaceChildren(...rows.flatMap(([a, b]) => [Object.assign(document.createElement("dt"), { className: "col-sm-3", textContent: a }), Object.assign(document.createElement("dd"), { className: "col-sm-9", textContent: b ?? "unknown" })]));
  const can = i.loader || i.known;
  $("what").textContent = !can ? `This page only knows TIDRADIO's firmware ${KNOWN}. This BL-1 has another one, so it is left alone.` : i.loader ? "An installation or a backup wasn't finished. You can go on from here." : i.kiss === fw.version ? "This is the newest KISS firmware." :
    i.kiss ? "Updating takes about a minute." : "The original firmware is backed up before installing the modified KISS firmware. This takes around 3 minutes." + (i.battery === null ? " The battery level can't be read, so make sure the BL-1 is charged." : "");
  $("install").textContent = i.loader ? "Continue" : i.kiss ? `Update to ${fw.version}` : "Back up"; show("low", can && low()); $("level").textContent = i.battery; show("install", can && i.kiss !== fw.version); show("restore", can && (i.loader || i.kiss));
  if (!i.loader) {
    const fill = (id, l, v) => { $(id).replaceChildren(...(l.includes(v) ? l : [v, ...l]).map(b => new Option(b, b, false, b === v))); };
    $("name").value = i.name ?? ""; fill("baud", Object.keys(BAUDS).map(Number), i.baud); show("kiss-only", i.kiss); if (i.kiss) fill("kissbaud", KISS_BAUDS, i.kissBaud);
  }
}
function start(title, names) {
  $("h-work").textContent = title; $("steps").replaceChildren(...names.map(n => Object.assign(document.createElement("li"), { className: "list-group-item", textContent: n }))); $("result").textContent = ""; $("result").className = ""; show("save", false); show("work"); show("keep");
  $("work").scrollIntoView({ block: "nearest" });
}
function step(n, bar = false) { [...$("steps").children].forEach((l, i) => { l.className = "list-group-item " + (i < n ? "done" : i === n ? "now" : ""); i === n ? l.setAttribute("aria-current", "step") : l.removeAttribute("aria-current"); }); show("bar", bar); progress(0); if ($("steps").children[n]) log($("steps").children[n].textContent); }
const progress = v => { const p = Math.round(v * 100); $("bar").setAttribute("aria-valuenow", p); $("bar").firstElementChild.style.width = p + "%"; };
function end(text, good) { show("bar", false); show("keep", false); show("save", false); $("result").textContent = text; $("result").className = good ? "ok alert alert-success mb-0" : "error alert alert-danger mb-0"; if (!good) $("steps").querySelector(".now")?.setAttribute("class", "list-group-item fail"); log(text); }
async function run(f, fail) {                  // one thing at a time, with the screen kept on
  if (busy) return; busy = true; controls();
  try { lock = await navigator.wakeLock?.request("screen"); } catch { /* only a nicety */ }
  try { await f(); } catch (e) { log(e.stack || e.message); await fail(e.message); }
  finally { busy = false; lock?.release().catch(() => {}); lock = null; render(); controls(); }
}
addEventListener("beforeunload", e => { if (busy) e.preventDefault(); });
const failed = m => end(m, false);

// ---- the jobs ----
const click = (...ids) => new Promise(r => { const f = e => { ids.forEach(i => $(i).removeEventListener("click", f)); r(e.currentTarget.id); }; ids.forEach(i => $(i).addEventListener("click", f)); });
function save(image) { const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([image])), download: $("fname").textContent }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); }
async function done(pack, n, text) {
  step(n, true); await unit.install(pack, progress); step(n + 1); const i = await unit.finish(); step(n + 2); unit.info = i; end(text(i), true);
}
async function backupAndInstall() {
  start("Back up and install", ["Start the backup loader", "Read the flash", "Save the backup", "Install", "Restart and check"]);
  step(0, true); await unit.loader(fw.backup, progress); step(1, true); let b = null;
  try { b = await unit.backup(progress); }
  catch (e) {
    if (e instanceof NoRead) throw new Error("This BL-1 can't be backed up from the state it is in. Use “Put the original back” with a backup file.");
    if (!/^(Damaged|No application|The application is cut)/.test(e.message)) throw e;
    log(`${e.message}: an installation was cut short`); const p = await unit.probe();       // nothing left to back up: go on with what is known
    if (!p.boot) throw new Error("An installation was cut short, and this browser doesn't know this BL-1. Use “Put the original back” with your backup file first.");
  }
  const kiss = i => `KISS ${i.kiss} is running. In your KISS app, choose “${i.name}”.`;
  if (!b || b.info.kiss) return done(packKiss(fw.kiss, unit.unit.key, unit.unit.boot), 3, kiss);
  if (b.info.stock !== KNOWN) throw new Error("This BL-1 has a firmware this page doesn't know.");
  let pack; try { pack = packKiss(fw.kiss, unit.unit.key, unit.unit.boot); }
  catch (e) { log(e.message); await done(packApp(fw.kiss, b.image, unit.unit.boot), 3, () => ""); throw new Error(`${e.message} It has its original firmware, unchanged.`); }
  step(2); $("fname").textContent = `bl1-original-${new Date().toISOString().slice(0, 10)}.bin`; $("go").textContent = `Install KISS ${fw.version}`; $("have").checked = false; $("go").disabled = true; show("keep", false); show("save"); save(b.image); $("have").focus();
  let c; while ((c = await click("go", "again", "stay")) === "again") save(b.image);
  show("save", false); show("keep");
  if (c === "stay") return done(packApp(fw.kiss, b.image, unit.unit.boot), 3, () => "The BL-1 has its original firmware, unchanged. You have a backup now.");
  return done(pack, 3, kiss);
}
async function update() {
  start("Update", ["Start the loader", "Install", "Restart and check"]); step(0, true); await unit.loader(fw.backup, progress); const p = await unit.probe();
  if (!p.boot) throw new Error("The firmware on this BL-1 can't be read."); await done(packKiss(fw.kiss, p.key, p.boot), 1, i => `KISS ${i.kiss} is running.`);
}
async function restore(file) {
  start("Put the original back", ["Check the file", "Start the loader", "Install", "Restart and check"]); step(0); const d = new Uint8Array(await file.arrayBuffer()); let i;
  try { i = inspect(d); } catch (e) { throw new Error(`This isn't a good backup of a BL-1. ${e.message}`); }
  if (d.length !== 0x80000 || i.kiss || i.stock !== KNOWN) throw new Error("This file doesn't hold TIDRADIO's original firmware.");
  step(1, true); await unit.loader(fw.backup, progress); let p = {};
  try { p = await unit.probe(); } catch (e) { if (!(e instanceof NoRead)) throw e; log(e.message); }
  checkSame(i, d, p); await done(packApp(fw.kiss, d, p.boot || d.slice(0, i.base)), 2, () => "The original firmware has been restored.");
}

// ---- buttons ----
$("connect").onclick = () => run(async () => {
  show("work", false); $("hint").textContent = "Connecting…"; await firmware(); let dev; try { dev = demo ? fakeDev : await choose(); } catch (e) { if (e.name === "NotFoundError") { $("hint").textContent = "No BL-1 chosen."; return; } throw e; }
  unit?.close(); $("charged").checked = false; unit = new Unit(dev, { log, store: demo ? null : localStorage, ...(demo && { pause: ms => sleep(ms * Number(q.get("pace") || .3)) }) }); await unit.identify(); log(JSON.stringify({ ...unit.info }));
}, m => { unit?.close(); unit = null; render(); start("Connect", []); failed(m); $("hint").textContent = "Switch the BL-1 on, and close other apps that use it."; });
$("install").onclick = () => run(() => unit.info.kiss && !unit.info.loader ? update() : backupAndInstall(), again);
$("restore").onclick = () => $("file").click();
$("file").onchange = e => { const f = e.target.files[0]; e.target.value = ""; if (f) run(() => restore(f), again); };
async function again(m) {                     // what is the BL-1 running now? Its loader, or still or again a firmware
  failed(m); const was = unit.before; unit.close();
  try { await unit.identify(); if (was) unit.before = was; } catch (e) { log(e.message); unit.info = null; $("hint").textContent = "The connection is gone. Leave the BL-1 on and connect again to go on."; }
}
$("charged").onchange = e => { if (unit) unit.charged = e.target.checked; controls(); };
$("have").onchange = e => { $("go").disabled = !e.target.checked; };
$("settings").onsubmit = e => { e.preventDefault(); $("saved").textContent = ""; run(async () => { $("saved").textContent = "Saving…"; const n = await unit.settings({ name: $("name").value, baud: Number($("baud").value), kissBaud: Number($("kissbaud").value) || null }); $("saved").textContent = n ? "Saved." : "Nothing to save."; }, m => { $("saved").textContent = m; }); };
$("copy").onclick = () => navigator.clipboard.writeText(lines.join("\n"));
$("year").textContent = Math.max(2026, new Date().getFullYear());
show("demo", demo); show("unsupported", !demo && !supported()); controls(); firmware().then(f => { $("version").textContent = `KISS ${f.version}`; }, e => log(e.message));
