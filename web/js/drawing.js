// Flat drawings of a load: used for the PDF, and on PCs whose graphics cannot do 3D.
import { cartons } from './packing.js';

const shade = (hex, f) => { const n = parseInt(hex.slice(1), 16), c = [n >> 16, n >> 8 & 255, n & 255].map(v => Math.round(f > 1 ? 255 - (255 - v) / f : v * f)); return `rgb(${c})`; };
const C = Math.cos(Math.PI / 6), S = 0.5;
const flat = (x, y, z) => [(x - y) * C, (x + y) * S - z];

/** Back-to-front order that is right for touching blocks of any size, which sorting by one number is not. */
function order(blocks) {
  const n = blocks.length, before = blocks.map(() => []), wait = new Array(n).fill(0), e = 0.01;
  const apart = (a, b) => { const r = (p, q) => [[a[p + 0] - a[q + 1], a[p + 1] - a[q + 0]], [b[p + 0] - b[q + 1], b[p + 1] - b[q + 0]]], off = ([u, v]) => u[1] <= v[0] + e || v[1] <= u[0] + e; return off(r('x', 'y')) || off(r('x', 'z')) || off(r('y', 'z')); };
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
    const a = blocks[i], b = blocks[j]; if (i === j || apart(a, b)) continue;
    if (a.x1 <= b.x0 + e || a.y1 <= b.y0 + e || a.z1 <= b.z0 + e) { before[i].push(j); wait[j]++; }
  }
  const out = [], ready = wait.flatMap((w, i) => w ? [] : [i]), done = new Set();
  while (out.length < n) { const i = ready.length ? ready.pop() : blocks.findIndex((_, k) => !done.has(k)); if (done.has(i)) continue; done.add(i); out.push(blocks[i]); before[i].forEach(j => { if (--wait[j] === 0) ready.push(j); }); }
  return out;
}

export function drawIso(cv, box, load, items, upto = Infinity, dark) {
  const g = cv.getContext('2d'), W = cv.width, H = cv.height, corners = [[0, 0, 0], [box.l, 0, 0], [0, box.w, 0], [box.l, box.w, 0], [0, 0, box.h], [box.l, 0, box.h], [0, box.w, box.h]].map(p => flat(...p));
  const xs = corners.map(p => p[0]), ys = corners.map(p => p[1]), x0 = Math.min(...xs), y0 = Math.min(...ys), k = Math.min((W - 30) / (Math.max(...xs) - x0), (H - 30) / (Math.max(...ys) - y0)), ox = (W - k * (Math.max(...xs) - x0)) / 2, oy = (H - k * (Math.max(...ys) - y0)) / 2;
  const P = (x, y, z) => { const p = flat(x, y, z); return [ox + (p[0] - x0) * k, oy + (p[1] - y0) * k]; };
  const poly = (pts, fill, stroke, w = 1) => { g.beginPath(); pts.forEach((p, i) => i ? g.lineTo(...p) : g.moveTo(...p)); g.closePath(); if (fill) { g.fillStyle = fill; g.fill(); } if (stroke) { g.strokeStyle = stroke; g.lineWidth = w; g.stroke(); } };
  g.clearRect(0, 0, W, H);
  const wall = dark ? '#22384A' : '#DCE5EC', edge = dark ? '#6F8BA1' : '#7F93A5';
  poly([P(0, 0, 0), P(box.l, 0, 0), P(box.l, box.w, 0), P(0, box.w, 0)], wall, edge); poly([P(0, 0, 0), P(box.l, 0, 0), P(box.l, 0, box.h), P(0, 0, box.h)], wall, edge); poly([P(0, 0, 0), P(0, box.w, 0), P(0, box.w, box.h), P(0, 0, box.h)], wall, edge);
  for (const b of order(load.blocks.slice(0, upto))) {
    const it = items[b.type], [l, w, h] = b.size, thin = Math.min(l, w, h) * k > 3 ? 'rgba(0,0,0,.45)' : 'rgba(0,0,0,.18)', top = shade(it.color, 1.25), left = shade(it.color, .95), right = shade(it.color, .74);
    if (it.kind === 'drum') { cartons(b).sort((a, c) => a[2] - c[2] || a[0] + a[1] - c[0] - c[1]).forEach(([x, y, z]) => { const c = P(x + l / 2, y + w / 2, z), t = P(x + l / 2, y + w / 2, z + h), rx = l / 2 * k * 1.2247, ry = rx * .577; g.strokeStyle = thin; g.fillStyle = left; g.beginPath(); g.ellipse(c[0], c[1], rx, ry, 0, 0, Math.PI); g.lineTo(t[0] - rx, t[1]); g.lineTo(t[0] + rx, t[1]); g.closePath(); g.fill(); g.stroke(); g.fillStyle = top; g.beginPath(); g.ellipse(t[0], t[1], rx, ry, 0, 0, 7); g.fill(); g.stroke(); }); continue; }
    // only the three visible faces of the whole block, ruled into cartons
    poly([P(b.x0, b.y0, b.z1), P(b.x1, b.y0, b.z1), P(b.x1, b.y1, b.z1), P(b.x0, b.y1, b.z1)], top); poly([P(b.x0, b.y1, b.z0), P(b.x1, b.y1, b.z0), P(b.x1, b.y1, b.z1), P(b.x0, b.y1, b.z1)], left); poly([P(b.x1, b.y0, b.z0), P(b.x1, b.y1, b.z0), P(b.x1, b.y1, b.z1), P(b.x1, b.y0, b.z1)], right);
    g.strokeStyle = thin; g.lineWidth = 1; g.beginPath(); const ln = (a, c) => { g.moveTo(...a); g.lineTo(...c); };
    for (let i = 0; i <= b.nx; i++) { const x = b.x0 + i * l; ln(P(x, b.y0, b.z1), P(x, b.y1, b.z1)); ln(P(x, b.y1, b.z0), P(x, b.y1, b.z1)); }
    for (let i = 0; i <= b.ny; i++) { const y = b.y0 + i * w; ln(P(b.x0, y, b.z1), P(b.x1, y, b.z1)); ln(P(b.x1, y, b.z0), P(b.x1, y, b.z1)); }
    for (let i = 0; i <= b.nz; i++) { const z = b.z0 + i * h; ln(P(b.x0, b.y1, z), P(b.x1, b.y1, z)); ln(P(b.x1, b.y0, z), P(b.x1, b.y1, z)); }
    g.stroke();
  }
  poly([P(box.l, box.w, 0), P(box.l, 0, 0), P(box.l, 0, box.h)], null, null); g.strokeStyle = edge; g.lineWidth = 1.5; g.beginPath(); for (const [a, c] of [[[box.l, box.w, 0], [box.l, box.w, box.h]], [[0, box.w, box.h], [box.l, box.w, box.h]], [[box.l, 0, box.h], [box.l, box.w, box.h]]]) { g.moveTo(...P(...a)); g.lineTo(...P(...c)); } g.stroke();
}

/** Side ('z') or top ('y') view, front wall on the left */
export function drawPlan(cv, box, load, items, axis) {
  const g = cv.getContext('2d'), h = axis === 'z' ? box.h : box.w, k = Math.min((cv.width - 4) / box.l, (cv.height - 4) / h), far = axis === 'z' ? b => b.y1 : b => b.z1;
  g.clearRect(0, 0, cv.width, cv.height); g.fillStyle = '#EDF2F6'; g.fillRect(2, 2, box.l * k, h * k);
  for (const b of [...load.blocks].sort((a, c) => far(a) - far(c))) {
    const n = axis === 'z' ? b.nz : b.ny, s = axis === 'z' ? b.size[2] : b.size[1], a0 = axis === 'z' ? b.z0 : b.y0;
    g.fillStyle = items[b.type].color; g.strokeStyle = 'rgba(0,0,0,.5)';
    for (let i = 0; i < b.nx; i++) for (let j = 0; j < n; j++) { const x = 2 + (b.x0 + i * b.size[0]) * k, y = axis === 'z' ? 2 + (h - a0 - (j + 1) * s) * k : 2 + (a0 + j * s) * k; g.fillRect(x, y, b.size[0] * k, s * k); g.strokeRect(x, y, b.size[0] * k, s * k); }
  }
  g.strokeStyle = '#12263A'; g.lineWidth = 2; g.strokeRect(2, 2, box.l * k, h * k);
}
