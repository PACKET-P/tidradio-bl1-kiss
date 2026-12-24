// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// The page. flow.js does the work; here is what is shown, and in which order things happen.
import { choose, supported } from "./ble.js";
import { sleep } from "./rcsp.js";
import { compare, latest, load, packages, suggest } from "./releases.js";
import { AUTO_OFF, BAUDS, KISS_BAUDS, KNOWN, NoRead, Unit, checkSame, inspect, packApp, packKiss } from "./flow.js";
const $ = id => document.getElementById(id), show = (id, ...on) => { $(id).hidden = on.length > 0 && !on[0]; }, q = new URLSearchParams(location.search), demo = q.has("demo");
let unit = null, fw = null, busy = false, lock = null, lines = [], fakeDev = null, list = null, picked = null;
const log = s => { lines.push(`${new Date().toTimeString().slice(0, 8)} ${s}`); $("log").textContent = lines.join("\n"); };

async function getList() {
  if (list) return;
  if (demo) {
    const F = await import("./fake.js"), d = F.demo("0.0.0"); fakeDev = window.fakeBl1 = new F.FakeBl1(d.stock, { ms: Number(q.get("demo") || 4) });
    const l = q.has("none") ? [] : [["0.3.0-beta02", "2026-12-20"], ["0.3.0-beta01", "2026-12-10"], ["0.2.0", "2026-11-28"], ["0.1.0", "2026-11-02"]].filter(([v]) => !q.has("betas") || v.includes("beta"));
    list = l.map(([version, date]) => ({ version, date, beta: version.includes("-beta"), data: { version, ...F.demo(version) } }));
  } else list = await load();
}
const need = async () => { fw = await packages(list.find(r => r.version === picked) || list[0]); };      // before each job; restoring works with any

// ---- what is shown ----
function controls() { for (const b of document.querySelectorAll("button, #file, form input, form select")) if (!b.closest("#save") && b.id !== "copy") b.disabled = busy || b.id === "connect" && !demo && !supported() || ["install", "restore"].includes(b.id) && (low() && !$("charged").checked || !list?.length) || b.id === "install" && !picked; $("charged").disabled = busy; }
const low = () => { const i = unit?.info; return !!i && !i.loader && i.battery !== null && i.battery < 20; };
const el = (tag, className, ...inside) => { const e = Object.assign(document.createElement(tag), { className }); e.append(...inside); return e; };
function row(r) {                              // a version in columns, so that the labels line up
  const pill = (c, t) => el("span", "badge " + c, t), a = r.beta ? pill("text-bg-warning", "Beta") : r.version === latest(list) ? pill("text-bg-success", "Latest") : "";
  return [el("span", "v", r.version), el("span", "p", a), el("span", "p", r.version === unit?.info?.kiss ? pill("text-bg-secondary", "Installed") : ""), el("span", "d", r.date || "")];
}
function versions() {                          // the drop-down, newest first
  if (!list) return; const r = list.find(r => r.version === picked); open(false);
  $("version").value = picked || ""; $("version").replaceChildren(...(r ? row(r) : ["Choose a version"]));
  $("menu").replaceChildren(...list.map(r => { const o = el("li", "dropdown-item version", ...row(r)); o.tabIndex = -1; o.role = "option"; o.dataset.v = r.version; o.ariaSelected = String(r.version === picked); if (r.version === picked) o.classList.add("chosen"); return o; }));
  show("versions", list.length); $("none").textContent = list.length ? "" : "No firmware has been released yet."; show("none", !list.length); show("notes", r?.url); if (r?.url) $("notes").href = r.url;
}
function open(on) { $("menu").classList.toggle("show", on); $("version").ariaExpanded = String(on); if (on) ($("menu").querySelector(".chosen") || $("menu").firstChild).focus(); }
const isOpen = () => $("menu").classList.contains("show");
function pick(o) { picked = o.dataset.v; versions(); offer(); controls(); $("version").focus(); }
$("version").onclick = () => open(!isOpen());
$("version").onkeydown = e => { if (["ArrowDown", "ArrowUp"].includes(e.key)) { e.preventDefault(); open(true); } };
$("menu").onclick = e => { const o = e.target.closest("li"); if (o) pick(o); };
$("menu").onkeydown = e => {
  const l = [...$("menu").children], n = l.indexOf(document.activeElement), to = { ArrowDown: Math.min(n + 1, l.length - 1), ArrowUp: Math.max(n - 1, 0), Home: 0, End: l.length - 1 }[e.key];
  if (to !== undefined) l[to].focus(); else if (["Enter", " "].includes(e.key) && n >= 0) pick(l[n]); else if (e.key === "Escape") { open(false); $("version").focus(); } else return; e.preventDefault();
};
$("picker").addEventListener("focusout", e => { if (isOpen() && !$("picker").contains(e.relatedTarget)) open(false); });
function offer() {                             // the text and the button for the chosen version
  const i = unit?.info; if (!i) return; const can = i.loader || i.known, c = i.kiss && picked ? compare(picked, i.kiss) : 0, beta = list?.find(r => r.version === picked)?.beta;
  $("what").textContent = !can ? `This page only knows TIDRADIO's firmware ${KNOWN}. This BL-1 has another one, so it is left alone.` : (i.loader ? "An installation or a backup wasn't finished. You can go on from here." : !i.kiss ?
    "The original firmware is backed up before installing the modified KISS firmware. This takes around 3 minutes." : !picked ? "Choose a version." : c > 0 ? "Updating takes about a minute." : c < 0 ? "This version is older than the installed one. Changing takes about a minute." :
    picked === latest(list) ? "The latest version is installed." : "This version is installed.") + (!i.kiss && !picked && list?.length ? " Choose a version first." : "") + (beta && (i.loader || !i.kiss || c) ? ` ${picked} is a beta, for testing.` : "");
  $("install").textContent = i.loader ? "Continue" : !i.kiss ? "Back up" : !picked ? "Update" : c < 0 ? `Go back to ${picked}` : `Update to ${picked}`; show("install", can && !(i.kiss && picked && !c));
}
function render() {
  versions(); offer();
  const i = unit?.info; show("info", i); show("nobattery", i && !i.loader && !i.kiss && i.battery === null); show("actions", i); show("settings", i && !i.loader && i.known); show("hint", !i); $("connect").textContent = i ? "Connect again" : "Connect"; $("connect").className = i ? "btn btn-outline-secondary" : "btn btn-primary";
  if (!i) return;
  const rows = i.loader ? [["Firmware", "none running: it is waiting in its update loader"]] :
    [["Firmware", i.kiss ? `KISS ${i.kiss}` : `TIDRADIO ${i.version || "unknown"}`], ["Name", i.name], ["Battery", i.battery === null ? "unknown" : `${i.battery}%`]];
  $("info").replaceChildren(...rows.flatMap(([a, b]) => [Object.assign(document.createElement("dt"), { className: "col-sm-3", textContent: a }), Object.assign(document.createElement("dd"), { className: "col-sm-9", textContent: b ?? "unknown" })]));
  const can = i.loader || i.known;
  show("low", can && low()); $("level").textContent = i.battery; show("restore", can && (i.loader || i.kiss));
  if (!i.loader) {
    const fill = (id, l, v) => { $(id).replaceChildren(...(l.includes(v) ? l : [v, ...l]).map(b => new Option(b, b, false, b === v))); };
    $("name").value = i.name ?? ""; fill("baud", Object.keys(BAUDS).map(Number), i.baud); show("kiss-only", i.kiss); if (i.kiss) fill("kissbaud", KISS_BAUDS, i.kissBaud);
    show("off-only", i.autoOff !== null); if (i.autoOff !== null) $("autooff").replaceChildren(...Object.entries(AUTO_OFF).map(([m, t]) => new Option(t, m, false, Number(m) === i.autoOff)));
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
  start(`Install KISS ${fw.version}`, ["Start the loader", "Install", "Restart and check"]); step(0, true); await unit.loader(fw.backup, progress); const p = await unit.probe();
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
  show("work", false); $("hint").textContent = "Connecting…"; await getList(); let dev; try { dev = demo ? fakeDev : await choose(); } catch (e) { if (e.name === "NotFoundError") { $("hint").textContent = "No BL-1 chosen."; return; } throw e; }
  unit?.close(); $("charged").checked = false; picked = null; unit = new Unit(dev, { log, store: demo ? null : localStorage, ...(demo && { pause: ms => sleep(ms * Number(q.get("pace") || .3)) }) }); await unit.identify(); picked = suggest(list, unit.info.kiss); log(JSON.stringify({ ...unit.info }));
}, m => { unit?.close(); unit = null; render(); start("Connect", []); failed(m); $("hint").textContent = "Switch the BL-1 on, and close other apps that use it."; });
$("install").onclick = () => run(async () => { await need(); await (unit.info.kiss && !unit.info.loader ? update() : backupAndInstall()); }, again);
$("restore").onclick = () => $("file").click();
$("file").onchange = e => { const f = e.target.files[0]; e.target.value = ""; if (f) run(async () => { await need(); await restore(f); }, again); };
async function again(m) {                     // what is the BL-1 running now? Its loader, or still or again a firmware
  failed(m); const was = unit.before; unit.close();
  try { await unit.identify(); if (was) unit.before = was; } catch (e) { log(e.message); unit.info = null; $("hint").textContent = "The connection is gone. Leave the BL-1 on and connect again to go on."; }
}
$("charged").onchange = e => { if (unit) unit.charged = e.target.checked; controls(); };
$("have").onchange = e => { $("go").disabled = !e.target.checked; };
$("settings").onsubmit = e => { e.preventDefault(); $("saved").textContent = ""; run(async () => { $("saved").textContent = "Saving…"; const n = await unit.settings({ name: $("name").value, baud: Number($("baud").value), kissBaud: Number($("kissbaud").value) || null, autoOff: unit.info.autoOff === null ? null : Number($("autooff").value) }); $("saved").textContent = n ? "Saved." : "Nothing to save."; }, m => { $("saved").textContent = m; }); };
$("copy").onclick = () => navigator.clipboard.writeText(lines.join("\n"));
$("year").textContent = Math.max(2026, new Date().getFullYear());
show("demo", demo); show("unsupported", !demo && !supported()); controls(); getList().then(() => { picked ??= suggest(list, unit?.info?.kiss); versions(); controls(); }, e => { log(e.message); $("none").textContent = e.message; show("none"); });
