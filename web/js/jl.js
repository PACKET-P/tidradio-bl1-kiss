// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// JieLi flash images and update packages: the same work as tools/jlimage.py and tools/mkufw.py. Everything is a Uint8Array.
const T = new Uint16Array(256).map((_, i) => { let c = i << 8; for (let k = 0; k < 8; k++) c = step(c); return c; });
function step(k) { return (k & 0x8000 ? k << 1 ^ 0x1021 : k << 1) & 0xFFFF; }
export function crc16(d) { let c = 0; for (const b of d) c = c << 8 & 0xFFFF ^ T[c >> 8 ^ b]; return c; }
export function scramble(d, key = 0xFFFF) { const r = new Uint8Array(d.length); for (let i = 0, k = key; i < d.length; i++, k = step(k)) r[i] = d[i] ^ k; return r; }
export function area(d, base, end, key) {      // encrypts too. A fresh keystream every 32 bytes, keyed by the word address
  const r = new Uint8Array(end - base);
  for (let o = 0; o < r.length; o += 32) for (let i = o, k = (key ^ o >> 2) & 0xFFFF; i < o + 32 && i < r.length; i++, k = step(k)) r[i] = d[base + i] ^ k;
  return r;
}
const view = d => new DataView(d.buffer, d.byteOffset, d.byteLength);
const text = d => { let s = ""; for (const b of d) { if (!b || b === 255) break; s += String.fromCharCode(b); } return s; };
export const cat = (...a) => { const r = new Uint8Array(a.reduce((n, x) => n + x.length, 0)); let o = 0; for (const x of a) { r.set(x, o); o += x.length; } return r; };
export const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
export function entry(e) {
  const v = view(e);
  return { ok: crc16(e.subarray(2, 32)) === v.getUint16(0, true) && e.some(b => b), crc: v.getUint16(2, true), off: v.getUint32(4, true), size: v.getUint32(8, true),
    attr: e[12], last: v.getUint16(14, true), name: text(e.subarray(16, 32)) };
}
let KEYS;
export function find(d) {                      // where the application starts, and the 16-bit chip key it is encrypted with
  const want = new TextEncoder().encode("app_area_head");
  if (!KEYS) { KEYS = new Map(); for (let k = 0; k < 65536; k++) { let s = k; for (let i = 0; i < 16; i++) s = step(s); let t = 0; for (let i = 0; i < 4; i++) { t = t * 256 + (s & 255); s = step(s); } KEYS.has(t) ? KEYS.get(t).push(k) : KEYS.set(t, [k]); } }
  for (let base = 0; base + 32 <= d.length; base += 256) {
    let t = 0; for (let i = 0; i < 4; i++) t = t * 256 + (d[base + 16 + i] ^ want[i]);
    for (const key of KEYS.get(t) || []) { const e = entry(area(d, base, base + 32, key)); if (e.ok && e.name === "app_area_head") return { base, key }; }
  }
  throw new Error("No application found in this file.");
}
export function sections(d, base, key) {       // [{o, size, e}], up to the one marked last
  const r = []; let o = 0;
  while (base + o + 32 <= d.length) {
    const e = entry(area(d, base, base + o + 32, key).subarray(o));
    if (!e.ok || e.size < 32 || base + o + e.size > d.length) break;
    r.push({ o, size: e.size, e }); o += e.size;
    if (e.last) return r;
  }
  throw new Error("The application is cut short.");
}
export function entries(d, base, key) {
  const h = area(d, base, base + 0x400, key), r = {};
  for (let o = 32; o < 0x400; o += 32) { const e = entry(h.subarray(o, o + 32)); if (!e.ok) break; r[e.name] = e; }
  return r;
}
export function inspect(d) {                   // check every CRC of an image, and say what it is; throws if anything is wrong
  const { base, key } = find(d); let n = 0;
  for (let o = 32; o < 0x400; o += 32) {       // boot part
    const e = entry(scramble(d.subarray(o, o + 32))); if (!e.ok) break; n++;
    if (e.attr & 0x90) continue;
    let b = d.subarray(e.off, e.off + e.size); if (e.attr & 0x40) b = cat(scramble(b.subarray(0, 16)), scramble(b.subarray(16)));
    if (b.length !== e.size || crc16(b) !== e.crc) throw new Error(`Damaged: ${e.name}`);
  }
  if (!n) throw new Error("The boot part is missing.");
  const s = sections(d, base, key), end = s.at(-1).o + s.at(-1).size, plain = area(d, base, base + end, key), es = entries(d, base, key);
  for (const { o, size, e } of s) if (crc16(plain.subarray(o + 32, o + size)) !== e.crc) throw new Error(`Damaged: ${e.name}`);
  for (const e of Object.values(es)) if (!(e.attr & 0x10) && (e.off + e.size > s[0].size || crc16(plain.subarray(e.off, e.off + e.size)) !== e.crc)) throw new Error(`Damaged: ${e.name}`);
  for (const k of ["app.bin", "VM", "BTIF"]) if (!es[k]) throw new Error(`Not a BL-1 image: no ${k}`);
  let all = ""; for (let i = 0; i < plain.length; i += 8192) all += String.fromCharCode(...plain.subarray(i, i + 8192));
  const kiss = /\+KISSVER: (\d+\.\d+\.\d+(?:-[a-z0-9]+)?)/.exec(all), stock = /TID BLE SLAVE Module (Ver\d+)/.exec(all);
  return { base, key, entries: es, end: base + end, kiss: kiss && kiss[1], stock: stock && stock[1] };
}

// ---- update packages (.ufw) ----
export function files(u) {
  const h = scramble(u.subarray(0, 64)), v = view(h), n = v.getUint16(8, true), list = [];
  if (u.length < 64 || v.getUint16(0, true) !== crc16(h.subarray(2)) || v.getUint32(4, true) !== u.length || v.getUint16(2, true) !== crc16(u.subarray(64, 64 + 80 * n))) throw new Error("The firmware package is damaged.");
  for (let i = 0; i < n; i++) {
    const e = scramble(u.subarray(64 + 80 * i, 144 + 80 * i)), w = view(e), off = w.getUint32(8, true), full = w.getUint32(16, true);
    const f = { name: text(e.subarray(64)), off, size: w.getUint32(12, true), full, e }; list.push(f);
    // the small files' CRCs are made some other way; nothing here needs them
    if (/^(flash.*|ota)\.bin$/.test(f.name) && ![f.size, full].some(l => crc16(u.subarray(off, off + l)) === w.getUint16(4, true))) throw new Error("The firmware package is damaged.");
  }
  return { h, list };
}
const seal = h => { view(h).setUint16(0, crc16(h.subarray(2)), true); return scramble(h); };
const pad = (d, n) => cat(d, new Uint8Array((n - d.length % n) % n).fill(255));
function withBoot(d, boot) {                   // the unit's own boot part: the loader then leaves the chip's alone
  const { base } = find(d);
  if (boot.length !== base || !same(d.subarray(0, 64), boot.subarray(0, 64))) throw new Error("This BL-1 has another boot loader, so the firmware can't be used on it.");
  return cat(boot, d.subarray(base));
}
export function packKiss(u, key, boot) {       // our firmware, for a unit's chip key and boot part
  u = u.slice(); const { h, list } = files(u); let done = 0;
  list.forEach((f, i) => {
    if (!/^flash.*\.bin$/.test(f.name)) return;
    let d = u.slice(f.off, f.off + f.size); const { base, key: k } = find(d), s = sections(d, base, k).at(-1), n = s.o + s.size;
    d.set(area(area(d, base, base + n, k), 0, n, key), base);
    if (f.name === "flash.bin") { d = withBoot(d, boot); done++; }
    u.set(d, f.off); view(f.e).setUint16(4, crc16(u.subarray(f.off, f.off + f.full)), true); u.set(scramble(f.e), 64 + 80 * i);
  });
  if (!done) throw new Error("No firmware in the package.");
  view(h).setUint16(2, crc16(u.subarray(64, 64 + 80 * list.length)), true); u.set(seal(h), 0); return u;
}
export function packApp(u, image, boot) {      // the application of a backup of the same unit, in the frame of our package
  const i = inspect(image), fresh = withBoot(image.subarray(0, i.entries.VM.off), boot);
  const { h, list } = files(u), fs = list.filter(f => f.name === "flash.bin" || !/^flash/.test(f.name)), off = Math.min(...fs.map(f => f.off));
  let es = new Uint8Array(0), body = new Uint8Array(0);
  for (const f of fs) {
    const ours = f.name === "flash.bin", d = ours ? pad(fresh, 64) : u.subarray(f.off, f.off + f.full), w = view(f.e);
    w.setUint16(4, crc16(d), true); w.setUint32(8, off + body.length, true); w.setUint32(12, ours ? fresh.length : f.size, true); w.setUint32(16, d.length, true);
    es = cat(es, scramble(f.e)); body = cat(body, pad(d, 32));
  }
  const head = cat(es, new Uint8Array(off - 64 - es.length).fill(255)), v = view(h);
  v.setUint16(2, crc16(es), true); v.setUint32(4, 64 + head.length + body.length, true); v.setUint16(8, fs.length, true);
  return cat(seal(h), head, body);
}
