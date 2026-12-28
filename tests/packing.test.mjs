// node tests/packing.test.mjs : checks that every plan is physically possible
import assert from 'node:assert';
import { pack, cartons, CONTAINERS } from '../web/js/packing.js';
const E = 0.02;
function check(name, c, items, opt = { budget: 300 }) {
  const t = Date.now(), p = pack(c, items, opt), used = items.map(() => 0);
  for (const load of p.loads) {
    const all = load.blocks.flatMap(b => cartons(b).map(([x, y, z]) => ({ x0: x, x1: x + b.size[0], y0: y, y1: y + b.size[1], z0: z, z1: z + b.size[2], t: b.type })));
    assert.ok(load.kg <= c.max + E, 'too heavy');
    all.forEach((a, i) => {
      used[a.t]++;
      assert.ok(a.x0 > -E && a.y0 > -E && a.z0 > -E && a.x1 < c.l + E && a.y1 < c.w + E && a.z1 < c.h + E, 'outside');
      let held = a.z0 < E ? 1 : 0; const area = (a.x1 - a.x0) * (a.y1 - a.y0);
      all.forEach((b, j) => {
        const ox = Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0), oy = Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0);
        if (i === j || ox < E || oy < E) return;
        assert.ok(Math.min(a.z1, b.z1) - Math.max(a.z0, b.z0) < E, 'overlap');
        if (Math.abs(b.z1 - a.z0) < E) { held += ox * oy / area; assert.ok(j < i, 'loaded before its support'); assert.ok(!items[b.t].top, 'something on a do-not-stack carton'); }
      });
      assert.ok(held > 0.98, 'floating ' + held);
      if (items[a.t].floor) assert.ok(a.z0 < E);
    });
  }
  used.forEach((n, i) => assert.equal(n + p.left[i], items[i].qty));
  console.log(name.padEnd(30), `${Date.now() - t}ms`, p.loads.map(l => `${l.count} @${(l.fill * 100).toFixed(1)}% ${l.used.toFixed(0)}cm`).join(' | '), 'left', p.left.reduce((a, b) => a + b, 0));
  return p;
}
const [c20, c40, hc] = CONTAINERS;
const I = (length, width, height, qty, weight = 5, o = {}) => ({ name: 'x', length, width, height, qty, weight, ...o });
let p = check('one size', hc, [I(50, 40, 30, 1100, 10)]); assert.equal(p.loads.length, 1);
check('one size overflow', c20, [I(60, 40, 40, 900, 12)]);
p = check('payload limit', c20, [I(30, 30, 30, 1000, 60)]); assert.equal(p.loads.length, 3);
check('mixed', hc, [I(62, 42, 18, 100), I(76, 42, 22, 200), I(60, 60, 40, 150), I(45, 35, 30, 400), I(80, 50, 55, 60)]);
check('tipping allowed', c40, [I(120, 80, 30, 200, 9, { tip: true }), I(33, 47, 71, 300, 3, { tip: true })]);
check('do not stack', c20, [I(110, 110, 100, 6, 300, { top: true }), I(40, 40, 40, 200, 5)]);
p = check('two layers at most', c40, [I(100, 100, 60, 80, 50, { layers: 2 })]);
for (const l of p.loads) for (const b of l.blocks) assert.ok(b.z1 <= 120 + E);
check('floor only', c20, [I(120, 100, 110, 12, 500, { floor: true })]);
p = check('too big', c20, [I(300, 240, 100, 2)]); assert.equal(p.loads.length, 0);
let s = 5; const r = (a, b) => { s = (s * 16807) % 2147483647; return a + s % (b - a); };
for (let k = 0; k < 12; k++) check('random ' + k, CONTAINERS[k % 4], Array.from({ length: r(1, 15) }, () => I(r(20, 120), r(20, 110), r(15, 100), r(1, 60), r(1, 40), { tip: r(0, 2) > 0, top: r(0, 9) === 0 })), { budget: 150 });
console.log('ok');
