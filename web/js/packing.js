// Container loading. All sizes in centimetres: x runs from the front wall to the doors, y across, z up.
// Method: maximal free spaces filled with solid blocks of equal cartons. Every carton rests fully on the floor or on
// cartons below it, and blocks are placed from the front wall outwards, which is also the order to load them in.

export const CONTAINERS = [
  { id: '20GP', name: "20' standard", l: 589, w: 235, h: 239, max: 28200 },
  { id: '40GP', name: "40' standard", l: 1203, w: 235, h: 239, max: 28800 },
  { id: '40HC', name: "40' high cube", l: 1203, w: 235, h: 269, max: 27800 },
  { id: '45HC', name: "45' high cube", l: 1355, w: 235, h: 269, max: 27700 },
  { id: '20OT', name: "20' open top", l: 589, w: 235, h: 236, max: 28200 },
  { id: '40OT', name: "40' open top", l: 1203, w: 235, h: 236, max: 26600 },
];

const E = 0.01;
const TIP = [[0, 1, 2], [1, 0, 2], [0, 2, 1], [2, 0, 1], [1, 2, 0], [2, 1, 0]];

function orientations(item) {
  const d = [item.length, item.width, item.height], out = [], seen = new Set();
  for (const p of item.tip ? TIP : TIP.slice(0, 2)) {
    const o = p.map(i => d[i]), key = o.join();
    if (!seen.has(key)) { seen.add(key); out.push(o); }
  }
  return out;
}

function random(seed) {
  return () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };
}

const overlaps = (s, b) => s.x0 < b.x1 - E && s.x1 > b.x0 + E && s.y0 < b.y1 - E && s.y1 > b.y0 + E && s.z0 < b.z1 - E && s.z1 > b.z0 + E;
const inside = (a, b) => a.x0 >= b.x0 - E && a.x1 <= b.x1 + E && a.y0 >= b.y0 - E && a.y1 <= b.y1 + E && a.z0 >= b.z0 - E && a.z1 <= b.z1 + E;

function cut(spaces, b, small) {
  const next = [];
  const add = s => { if (s.x1 - s.x0 >= small[0] - E && s.y1 - s.y0 >= small[0] - E && s.z1 - s.z0 >= small[1] - E) next.push(s); };
  for (const s of spaces) {
    if (!overlaps(s, b)) { next.push(s); continue; }
    if (b.x0 > s.x0 + E) add({ ...s, x1: b.x0 });
    if (b.x1 < s.x1 - E) add({ ...s, x0: b.x1 });
    if (b.y0 > s.y0 + E) add({ ...s, y1: b.y0 });
    if (b.y1 < s.y1 - E) add({ ...s, y0: b.y1 });
    if (b.z0 > s.z0 + E) add({ ...s, z1: b.z0 });
  }
  return next.filter((s, i) => !next.some((t, j) => i !== j && inside(s, t) && (!inside(t, s) || j < i)));
}

/** reach[k] = how much of k half-centimetres can be filled exactly by a row of these sizes */
function reach(total, sizes) {
  const n = Math.floor(total * 2 + E), can = new Uint8Array(n + 1), out = new Uint16Array(n + 1), steps = [...new Set(sizes.map(s => Math.ceil(s * 2 - E)))];
  can[0] = 1;
  for (let k = 1; k <= n; k++) { can[k] = steps.some(s => s <= k && can[k - s]) ? 1 : 0; out[k] = can[k] ? k : out[k - 1]; }
  return x => out[Math.max(0, Math.min(n, Math.floor(x * 2 + E)))] / 2;
}

/** Counts worth trying along one direction: the most, and those leaving a gap other cartons fill best. */
function counts(max, size, room, fits) {
  let top = 0; const f = [];
  for (let n = 1; n <= max; n++) { f[n] = n * size + fits(room - n * size); top = Math.max(top, f[n]); }
  const good = []; for (let n = max; n >= 1; n--) if (f[n] > top - 0.6) good.push(n);
  const out = new Set([max, good[0], good[good.length - 1]]);
  return [...out].map(n => [n, f[n] / room]);
}

/** One pass with one way of judging blocks. */
function fill(box, items, judge, rnd) {
  const left = items.map(i => i.qty), blocks = [], tops = [];
  const across = reach(box.w, items.flatMap(i => i.shapes.map(o => o[1]))), upward = reach(box.h, items.flatMap(i => i.shapes.map(o => o[2])));
  const limited = (...k) => k.some(i => i !== undefined && items[i].layers);
  let spaces = [{ x0: 0, x1: box.l, y0: 0, y1: box.w, z0: 0, z1: box.h, layers: null }], kg = 0, volume = 0;
  while (spaces.length) {
    const live = items.filter((_, i) => left[i] > 0);
    if (!live.length) break;
    const small = [Math.min(...live.map(i => i.tip ? Math.min(i.length, i.width, i.height) : Math.min(i.length, i.width))),
      Math.min(...live.map(i => i.tip ? Math.min(i.length, i.width, i.height) : i.height))];
    let at = 0;
    for (let i = 1; i < spaces.length; i++) {
      const a = spaces[i], b = spaces[at];
      if (a.x0 < b.x0 - E || (a.x0 < b.x0 + E && (a.z0 < b.z0 - E || (a.z0 < b.z0 + E && a.y0 < b.y0 - E)))) at = i;
    }
    const s = spaces[at], L = s.x1 - s.x0, W = s.y1 - s.y0, H = s.z1 - s.z0;
    let best = null;
    items.forEach((it, i) => {
      if (!left[i]) return;
      const byWeight = it.weight > 0 ? Math.floor((box.max - kg + E) / it.weight) : Infinity, n = Math.min(left[i], byWeight);
      if (n < 1) return;
      for (const o of it.shapes) {
        const mx = Math.floor((L + E) / o[0]), my = Math.floor((W + E) / o[1]);
        let mz = Math.floor((H + E) / o[2]);
        if (it.layers) mz = Math.min(mz, it.layers - (s.on === i ? s.layers : 0));
        if (it.top) mz = Math.min(mz, 1);
        if (it.floor) mz = s.z0 > E ? 0 : Math.min(mz, 1);
        if (mx < 1 || my < 1 || mz < 1) continue;
        for (const [cy, fy] of counts(my, o[1], W, across)) for (const [cz, fz] of counts(mz, o[2], H, upward)) {
          const ny = Math.min(cy, n), nz = Math.min(cz, Math.floor(n / ny)), full = Math.min(mx, Math.floor(n / (ny * nz)));
          for (const nx of full > 1 ? [full, 1] : [1]) {
            const b = { i, o, nx, ny, nz, n: nx * ny * nz };
            b.score = judge(b, it, L, W, H) * (fy * fz) ** 3 * (rnd ? 0.75 + 0.5 * rnd() : 1);
            if (!best || b.score > best.score) best = b;
          }
        }
      }
    });
    if (!best) { spaces.splice(at, 1); continue; }
    const { i, o, nx, ny, nz, n } = best, it = items[i];
    // hug whichever side wall is nearer
    const right = box.w - s.y1 < s.y0 - E, y0 = right ? s.y1 - ny * o[1] : s.y0;
    const b = { type: it.key, x0: s.x0, x1: s.x0 + nx * o[0], y0, y1: y0 + ny * o[1], z0: s.z0, z1: s.z0 + nz * o[2], size: o, nx, ny, nz, n, kg: n * it.weight };
    left[i] -= n; kg += b.kg; volume += n * o[0] * o[1] * o[2];
    blocks.push(b);
    spaces = cut(spaces, b, small);
    if (!it.top && box.h - b.z1 >= small[1] - E) {
      // the space above, plus any level neighbours it lines up with
      const made = [{ x0: b.x0, x1: b.x1, y0: b.y0, y1: b.y1, z0: b.z1, z1: box.h, on: i, layers: nz + (s.on === i ? s.layers : 0) }];
      for (let k = 0; k < made.length && made.length < 12; k++) {
        const a = made[k];
        for (const t of tops) {
          if (Math.abs(t.z0 - a.z0) > E || (t.on !== a.on && limited(t.on, a.on))) continue;
          const layers = { on: t.on === a.on ? a.on : undefined, layers: Math.max(t.layers, a.layers) };
          if (Math.abs(t.y0 - a.y0) < E && Math.abs(t.y1 - a.y1) < E && (Math.abs(t.x1 - a.x0) < E || Math.abs(a.x1 - t.x0) < E))
            made.push({ ...a, x0: Math.min(t.x0, a.x0), x1: Math.max(t.x1, a.x1), ...layers });
          else if (Math.abs(t.x0 - a.x0) < E && Math.abs(t.x1 - a.x1) < E && (Math.abs(t.y1 - a.y0) < E || Math.abs(a.y1 - t.y0) < E))
            made.push({ ...a, y0: Math.min(t.y0, a.y0), y1: Math.max(t.y1, a.y1), ...layers });
        }
      }
      for (const m of made) {
        // merged tops may already be partly used
        let parts = [{ ...m }];
        for (const u of blocks) if (parts.length && u.z1 > m.z0 + E) parts = cut(parts, u, small);
        spaces.push(...parts.filter(p => p.z0 < m.z0 + E));
        tops.push(m);
      }
      spaces = spaces.filter((a, i) => !spaces.some((t, j) => i !== j && inside(a, t) && t.on === a.on && (!inside(t, a) || j < i)));
    }
  }
  return { blocks, left, kg, volume, used: blocks.reduce((m, b) => Math.max(m, b.x1), 0) };
}

const JUDGES = [
  (b, it) => b.n * it.volume,
  (b, it, L, W, H) => (b.ny * b.o[1] * b.nz * b.o[2]) / (W * H) + b.nx * b.o[0] / L * 0.01,
  (b, it, L, W, H) => (b.ny * b.o[1] * b.nz * b.o[2]) / (W * H) + it.volume * 1e-7,
  (b, it, L, W, H) => (b.ny * b.o[1] / W) * 2 + (b.nz * b.o[2] / H) - b.o[0] * 1e-4,
  (b, it) => it.volume * 1e3 + b.n,
];

function better(a, b) {
  if (!b) return true;
  const la = a.left.reduce((x, y) => x + y, 0), lb = b.left.reduce((x, y) => x + y, 0);
  if (!la !== !lb) return !la;
  return la ? a.volume > b.volume + 1 : a.used < b.used - E;
}

/** Fill one container, then the next, until everything is in. */
export function pack(container, list, { budget = 1500, maxContainers = 30 } = {}) {
  const items = list.filter(i => i.qty > 0).map((i, k) => ({
    ...i, key: k, weight: +i.weight || 0, shapes: orientations(i), volume: i.length * i.width * i.height, layers: +i.layers || 0,
  }));
  const loads = [];
  let rest = items.map(i => i.qty);
  while (rest.some(n => n > 0) && loads.length < maxContainers) {
    const now = items.map((i, k) => ({ ...i, qty: rest[k] }));
    let best = null;
    for (const j of JUDGES) { const r = fill(container, now, j); if (better(r, best)) best = r; }
    const stop = Date.now() + budget / (loads.length ? 2 : 1), rnd = random(7 + loads.length);
    for (let k = 0; k < 400 && Date.now() < stop; k++) {
      const r = fill(container, now, JUDGES[k % JUDGES.length], rnd);
      if (better(r, best)) best = r;
    }
    if (!best.blocks.length) break;
    rest = best.left;
    loads.push(summary(container, best));
  }
  return { container, items: items.map(({ shapes, ...i }) => i), loads, left: rest };
}

/** Cut long lanes into sections and order them the way people load: front to back, bottom to top. */
function loadingOrder(blocks) {
  const cuts = blocks.flatMap(b => {
    const per = Math.max(1, Math.floor(125 / b.size[0])), out = [];
    for (let i = 0; i < b.nx; i += per) { const nx = Math.min(per, b.nx - i), x0 = b.x0 + i * b.size[0]; out.push({ ...b, nx, n: nx * b.ny * b.nz, x0, x1: x0 + nx * b.size[0], kg: b.kg * nx / b.nx }); }
    return out;
  });
  const under = cuts.map(a => cuts.filter(b => Math.abs(b.z1 - a.z0) < E && a.z0 > E && b.x0 < a.x1 - E && b.x1 > a.x0 + E && b.y0 < a.y1 - E && b.y1 > a.y0 + E));
  const wait = new Set(cuts.map((_, i) => i).sort((i, j) => cuts[i].x0 - cuts[j].x0 || cuts[i].y0 - cuts[j].y0 || cuts[i].z0 - cuts[j].z0)), done = new Set(), out = [];
  while (wait.size) for (const i of wait) if (under[i].every(b => done.has(b))) { wait.delete(i); done.add(cuts[i]); out.push(cuts[i]); break; }
  return out;
}

function summary(c, r) {
  const total = r.blocks.reduce((s, b) => s + (b.kg || b.n), 0);
  const mid = k => r.blocks.reduce((s, b) => s + (b[k + "0"] + b[k + "1"]) / 2 * (b.kg || b.n), 0) / total;
  return {
    blocks: loadingOrder(r.blocks), count: r.blocks.reduce((s, b) => s + b.n, 0), kg: r.kg, cbm: r.volume / 1e6, used: r.used,
    fill: r.volume / (c.l * c.w * c.h), balance: { x: mid('x') / c.l, y: mid('y') / c.w },
  };
}

/** Every single carton of a block, in loading order. */
export function cartons(block) {
  const out = [], [l, w, h] = block.size;
  for (let x = 0; x < block.nx; x++) for (let z = 0; z < block.nz; z++) for (let y = 0; y < block.ny; y++)
    out.push([block.x0 + x * l, block.y0 + y * w, block.z0 + z * h]);
  return out;
}
