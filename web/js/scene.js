// The turnable 3D view. It draws only when something changes, so an old PC stays quiet while it is on screen.
import * as T from '../vendor/three.js';
import { cartons } from './packing.js';

export function makeScene(host) {
  const gl = new T.WebGLRenderer({ antialias: devicePixelRatio < 1.5, powerPreference: 'low-power' });
  gl.setPixelRatio(Math.min(devicePixelRatio, 1.5)); host.replaceChildren(gl.domElement);
  const scene = new T.Scene(), cam = new T.PerspectiveCamera(38, 1, 0.1, 200), ctl = new T.OrbitControls(cam, gl.domElement);
  scene.add(new T.HemisphereLight(0xffffff, 0x8899aa, 2.1)); const sun = new T.DirectionalLight(0xffffff, 1.6); sun.position.set(8, 12, 9); scene.add(sun);
  let queued = false, alive = true, group = null, state = null;
  const paint = () => { if (queued || !alive) return; queued = true; requestAnimationFrame(() => { queued = false; if (alive) gl.render(scene, cam); }); };
  ctl.addEventListener('change', paint); ctl.maxPolarAngle = 1.62;
  const fit = () => { const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return; gl.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix(); paint(); };
  const ro = new ResizeObserver(fit); ro.observe(host);
  const face = (() => { const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, 128, 128); g.strokeStyle = 'rgba(0,0,0,.55)'; g.lineWidth = 5; g.strokeRect(0, 0, 128, 128); g.fillStyle = 'rgba(0,0,0,.07)'; g.fillRect(0, 56, 128, 16); const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4; return t; })();
  const wipe = () => { if (group) { scene.remove(group); group.traverse(o => { o.geometry && o.geometry.dispose(); o.material && o.material.dispose(); o.isInstancedMesh && o.dispose(); }); group = null; } };
  const home = box => { const l = box.l / 100, w = box.w / 100, h = box.h / 100, d = l * 0.78 + 3.4; ctl.target.set(l / 2, h * .4, w / 2); cam.position.set(l / 2 + d * .55, h + d * .42, w / 2 + d * .85); ctl.update(); paint(); };
  function show(box, load, items) {
    const fresh = !state || state.box.l !== box.l || state.box.h !== box.h; wipe(); group = new T.Group(); scene.add(group);
    const l = box.l / 100, w = box.w / 100, h = box.h / 100, dark = document.documentElement.dataset.theme === 'dark', shell = new T.LineSegments(new T.EdgesGeometry(new T.BoxGeometry(l, h, w)), new T.LineBasicMaterial({ color: dark ? 0x9fb1c1 : 0x54677a }));
    scene.background = new T.Color(dark ? 0x0b151e : 0xe9eef2); shell.position.set(l / 2, h / 2, w / 2); group.add(shell);
    const floor = new T.Mesh(new T.BoxGeometry(l, .04, w), new T.MeshLambertMaterial({ color: dark ? 0x3a4c5b : 0xb9a88c })); floor.position.set(l / 2, -.022, w / 2); group.add(floor);
    const back = new T.Mesh(new T.BoxGeometry(.03, h, w), new T.MeshLambertMaterial({ color: dark ? 0x2a3d4e : 0xc9d4dd })); back.position.set(-.016, h / 2, w / 2); group.add(back);
    const m = new T.Matrix4(), meshes = items.map((it, t) => {
      const total = load.blocks.reduce((s, b) => s + (b.type === t ? b.n : 0), 0); if (!total) return null;
      const drum = it.kind === 'drum', mesh = new T.InstancedMesh(drum ? new T.CylinderGeometry(.5, .5, 1, 20) : new T.BoxGeometry(1, 1, 1), new T.MeshLambertMaterial(drum ? {} : { map: face }), total), base = new T.Color(it.color), marks = [0]; let n = 0;
      load.blocks.forEach(b => { if (b.type === t) for (const [x, y, z] of cartons(b)) { const g = drum ? .99 : .996; m.makeScale(b.size[0] / 100 * g, b.size[2] / 100 * g, b.size[1] / 100 * g); m.setPosition((x + b.size[0] / 2) / 100, (z + b.size[2] / 2) / 100, (y + b.size[1] / 2) / 100); mesh.setMatrixAt(n, m); mesh.setColorAt(n, base); n++; } marks.push(n); });
      mesh.frustumCulled = false; group.add(mesh); return { mesh, marks, base };
    });
    state = { box, load, meshes, lit: null }; fit(); if (fresh) home(box); paint();
  }
  function step(n, highlight) {
    if (!state) return; const gold = new T.Color('#F2B705');
    state.meshes.forEach((e, t) => { if (!e) return; e.mesh.count = e.marks[Math.min(n, e.marks.length - 1)];
      if (state.lit && state.lit.t === t) for (let i = state.lit.a; i < state.lit.b; i++) e.mesh.setColorAt(i, e.base);
      const b = state.load.blocks[n - 1]; if (highlight && b && b.type === t) for (let i = e.marks[n - 1]; i < e.marks[n]; i++) e.mesh.setColorAt(i, gold);
      e.mesh.instanceColor.needsUpdate = true; });
    const b = state.load.blocks[n - 1]; state.lit = highlight && b ? { t: b.type, a: state.meshes[b.type].marks[n - 1], b: state.meshes[b.type].marks[n] } : null; paint();
  }
  return { show, step, home: () => state && home(state.box), end: () => { alive = false; ro.disconnect(); wipe(); ctl.dispose(); gl.dispose(); gl.forceContextLoss(); } };
}
