// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// The login of JieLi's RCSP protocol: Bluetooth's E1 function, from the Core specification (Vol 2 Part H 6.1-6.3), with the SDK's default key.
const EXP = [], LOG = []; for (let i = 0, v = 1; i < 256; i++) { EXP[i] = v & 255; LOG[v & 255] = i; v = v * 45 % 257; }
const X = i => [0, 3, 4, 7, 8, 11, 12, 15].includes(i), PERM = [8, 11, 12, 15, 2, 1, 6, 5, 10, 9, 14, 13, 0, 7, 4, 3];
const pow = (b, e) => { let r = 1; while (e--) r = r * b % 257; return r; };
const bias = (p, i) => pow(45, pow(45, 17 * p + i + 1)) & 255;
function schedule(key) {
  let reg = [...key, key.reduce((a, b) => a ^ b, 0)]; const keys = [[...key]];
  for (let p = 2; p < 18; p++) { reg = reg.map(b => (b << 3 | b >> 5) & 255); keys.push(Array.from({ length: 16 }, (_, i) => reg[(p - 1 + i) % 17] + bias(p, i) & 255)); }
  return keys;
}
function mix(x) {
  for (let l = 0; l < 4; l++) { const y = []; for (let j = 0; j < 16; j += 2) y.push(2 * x[j] + x[j + 1] & 255, x[j] + x[j + 1] & 255); x = l === 3 ? y : PERM.map(i => y[i]); }
  return x;
}
function ar(key, block, prime) {
  const k = schedule(key); let x = [...block];
  for (let r = 0; r < 8; r++) {
    if (prime && r === 2) x = x.map((b, i) => X(i) ? b ^ block[i] : b + block[i] & 255);
    x = x.map((b, i) => X(i) ? EXP[b ^ k[2 * r][i]] : LOG[b + k[2 * r][i] & 255]);
    x = mix(x.map((b, i) => X(i) ? b + k[2 * r + 1][i] & 255 : b ^ k[2 * r + 1][i]));
  }
  return x.map((b, i) => X(i) ? b ^ k[16][i] : b + k[16][i] & 255);
}
const hex = s => s.match(/../g).map(b => parseInt(b, 16)), KEY = hex("06775f87918dd423005df1d8cf0c142b"), ADDR = hex("112233332211");
const OFF = [233, 229, 223, 193, 179, 167, 149, 131], KEY2 = KEY.map((b, i) => (i < 8) === (i % 2 === 0) ? b + OFF[i % 8] & 255 : b ^ OFF[i % 8]);
export function reply(challenge) {             // 00 and 16 random bytes in, 01 and 16 bytes out
  const r = [...challenge.subarray(1)], t = ar(KEY, r);
  return Uint8Array.from([1, ...ar(KEY2, t.map((b, i) => (b ^ r[i]) + ADDR[i % 6] & 255), true)]);
}
