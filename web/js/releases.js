// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// The versions this page can install: vX.Y.Z, and betas vX.Y.Z-betaNN, which come before the X.Y.Z they lead to.
const rank = v => { const m = /^(\d+)\.(\d+)\.(\d+)(?:-beta(\d+))?$/.exec(v); return m ? [+m[1], +m[2], +m[3], m[4] === undefined ? Infinity : +m[4]] : [-1, 0, 0, 0]; };   // a build of one's own is older than any
export function compare(a, b) { const x = rank(a), y = rank(b); for (let i = 0; i < 4; i++) if (x[i] !== y[i]) return x[i] < y[i] ? -1 : 1; return 0; }
export const latest = list => list.find(r => !r.beta)?.version ?? null;
export function suggest(list, has) {           // what to offer: the newest stable one, but never older than what is on it
  const l = latest(list); return has && (!l || compare(has, l) > 0) ? list.find(r => r.version === has)?.version ?? null : l;
}
const get = async p => { const r = await fetch("firmware/" + p, { cache: "no-cache" }); if (!r.ok) throw new Error("The firmware couldn't be loaded from this site."); return r; };
export const load = async () => (await (await get("releases.json")).json()).releases.sort((a, b) => compare(b.version, a.version));
const kept = {};
export async function packages(r) {            // {version, kiss, backup}, checked
  if (r.data) return r.data;
  return kept[r.version] ||= { version: r.version, ...Object.fromEntries(await Promise.all(["kiss", "backup"].map(async k => {
    const d = new Uint8Array(await (await get(r[k].file)).arrayBuffer()), h = [...new Uint8Array(await crypto.subtle.digest("SHA-256", d))].map(b => b.toString(16).padStart(2, "0")).join("");
    if (h !== r[k].sha256) throw new Error("The firmware didn't load completely. Reload the page."); return [k, d];
  }))) };
}
