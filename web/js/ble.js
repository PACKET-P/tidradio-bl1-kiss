// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// The BL-1 over Web Bluetooth. A device has: id, name, open() -> a link. A link has: chars, lost, write, listen, onlost, close.
const long = n => `0000${n}-0000-1000-8000-00805f9b34fb`, SERVICES = { ff00: ["ff02", "ff22", "ff01", "ff21"], ae00: ["ae01", "ae02"] };
export const supported = () => !!navigator.bluetooth;
export async function choose() {               // must follow a click. The update loader advertises the services but not the name
  const d = await navigator.bluetooth.requestDevice({ filters: [{ namePrefix: "TIDRADIO" }, { services: [long("ff00")] }], optionalServices: Object.keys(SERVICES).map(long) });
  return { id: d.id, name: d.name, open: () => open(d) };
}
const limit = (p, ms, what) => { let t; return Promise.race([p, new Promise((_, no) => { t = setTimeout(() => no(new Error(what)), ms); })]).finally(() => clearTimeout(t)); };
async function open(d) {
  const c = {}, link = { chars: new Set(), lost: false, lostFns: [], onlost(f) { this.lostFns.push(f); } };
  const gone = () => { link.lost = true; d.removeEventListener("gattserverdisconnected", gone); link.lostFns.forEach(f => f()); };
  d.addEventListener("gattserverdisconnected", gone);
  link.close = () => { if (!link.lost) { d.gatt.disconnect(); if (!link.lost) gone(); } };
  try {
    await limit(d.gatt.connect(), 20000, "No connection.");
    for (const s of await limit(d.gatt.getPrimaryServices(), 15000, "The BL-1 doesn't list its services.")) {
      const known = Object.keys(SERVICES).find(k => long(k) === s.uuid); if (!known) continue;
      for (const ch of await limit(s.getCharacteristics(), 10000, "The BL-1 doesn't list its services.")) { const k = SERVICES[known].find(k => long(k) === ch.uuid); if (k) { c[k] = ch; link.chars.add(k); } }
    }
    if (!c.ae01 || !c.ae02) throw new Error("This doesn't look like a BL-1, or another program is using it.");
  } catch (e) { link.close(); throw e; }
  let busy = Promise.resolve();                // Web Bluetooth takes one operation at a time
  const turn = f => (busy = busy.catch(() => {}).then(() => { if (link.lost) throw new Error("The connection dropped."); return f(); }));
  link.write = (k, data) => turn(() => limit(k === "ff22" ? c[k].writeValueWithResponse(data) : c[k].writeValueWithoutResponse(data), 5000, "The BL-1 doesn't take data."));
  const heard = {};
  link.listen = (k, f) => { (heard[k] ||= []).push(f); };
  try {
    for (const k of ["ae02", "ff21"]) if (c[k]) {
      c[k].addEventListener("characteristicvaluechanged", e => { const v = e.target.value, b = new Uint8Array(v.buffer, v.byteOffset, v.byteLength).slice(); (heard[k] || []).forEach(f => f(b)); });
      await limit(c[k].startNotifications(), 10000, "The BL-1 doesn't answer.");
    }
  } catch (e) { link.close(); throw e; }
  return link;
}
