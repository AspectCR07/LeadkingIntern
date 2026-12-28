import { h, $, btn, icon, api, app, toast, fail, dialog, menu, field, debounce, num, first, pickFile, download, go } from './core.js';
import { CONTAINERS, pack } from './packing.js';
import { drawIso, drawPlan } from './drawing.js';
import { keeper } from './quotes.js';

const COLORS = ['#2F7FC1', '#D9822B', '#3E9B6E', '#B5486B', '#7C68C4', '#C2A21B', '#2A9D9A', '#A5653A', '#6E8B3D', '#8D99A6', '#D1605E', '#4C6FBF'];
const KINDS = { carton: 'Carton or crate', pallet: 'Pallet', bag: 'Jumbo bag', drum: 'Drum' };
const SIZES = { pallet: { 'Euro 120 x 80': [120, 80], 'Euro 120 x 100': [120, 100], 'US 121.9 x 101.6': [121.9, 101.6], 'Half 80 x 60': [80, 60] }, bag: { '110 x 90': [110, 90], '100 x 100': [100, 100], '90 x 90': [90, 90] }, drum: { '55 gallon': [58.4, 58.4, 88], '30 gallon': [46, 46, 74] } };
const UNITS = { cm: 1, in: 2.54, mm: .1 };

export async function plannerPage(id, qs) {
  const p = new URLSearchParams(qs || ''); let rec = {}, d, job = null;
  const item = o => ({ name: '', kind: 'carton', length: 60, width: 40, height: 40, weight: 10, qty: 100, tip: false, top: false, floor: false, layers: 0, color: COLORS[d ? d.items.length % COLORS.length : 0], ...o });
  if (id !== 'new') { rec = await api('records/' + id); d = rec.data; }
  else if (p.get('copy')) d = (await api('records/' + p.get('copy'))).data;
  else {
    d = { container: { ...CONTAINERS[2] }, unit: 'cm', items: [], plan: null };
    if (p.get('job')) {
      job = await api('jobs/' + p.get('job')); const c = (job.containers[0] || {}).size || '', hit = CONTAINERS.find(x => x.id === c.replace(/\W/g, '')); if (hit) d.container = { ...hit };
      const m = /([\d.]+)\s*[xX*]\s*([\d.]+)\s*[xX*]\s*([\d.]+)/.exec(job.dimensions), n = num(job.total_pkgs);
      if (m) d.items.push(item({ name: first(job.cargo_desc) || 'Cartons', length: +m[1], width: +m[2], height: +m[3], qty: n || 1, weight: n ? Math.round(num(job.gross_weight) / n * 1000) / 1000 : 0 }));
    }
  }
  const jobId = rec.job_id || (job && job.id) || null; let name = { v: rec.title || (job ? 'Loading for ' + job.job_no : '') };
  const k = keeper('plan', rec, () => ({ title: name.v || summaryName(), job_id: jobId, data: d }));
  const summaryName = () => `${d.container.name}, ${d.items.reduce((s, i) => s + i.qty, 0)} packages`;
  const U = () => UNITS[d.unit], left = h('div.stack'), right = h('div.stack'), listBox = h('div'), view = h('div.view3d'), stats = h('div'), stepBar = h('div'), tabs = h('div');
  let worker = null, scene = null, at = 0, step = 0, timer = null, simple = localStorage.getItem('simple3d') === '1', cv = null, planning = false;

  // ---- working it out ----
  const run = debounce(() => {
    if (worker) worker.terminate(); const items = d.items.filter(i => i.qty > 0 && i.length > 0 && i.width > 0 && i.height > 0);
    if (!items.length) { d.plan = null; planning = false; return draw(); }
    planning = true; drawStats();
    const done = plan => { planning = false; d.plan = { ...plan, items: plan.items.map(({ name, color, kind, qty, length, width, height, weight }) => ({ name, color, kind, qty, length, width, height, weight })) }; at = 0; step = plan.loads.length ? plan.loads[0].blocks.length : 0; draw(); };
    try { worker = new Worker('js/packworker.js', { type: 'module' }); worker.onmessage = e => { done(e.data.plan); worker.terminate(); worker = null; }; worker.onerror = () => { worker = null; done(pack(d.container, items, { budget: 400 })); }; worker.postMessage({ id: 1, container: d.container, items }); }
    catch { done(pack(d.container, items, { budget: 400 })); }
  }, 450);
  const touch = () => { k.touch(); run(); };

  // ---- the picture ----
  const paint = () => {
    const load = d.plan && d.plan.loads[at]; if (!load) { if (scene) { scene.end(); scene = null; } cv = null; $(view, h('div.empty', { style: 'padding-top:120px' }, d.items.length ? (planning ? 'Working out the loading…' : 'Nothing fits. Check the sizes and the unit.') : 'Add what has to be loaded, or read it from an Excel packing list.')); return; }
    if (!simple && !scene) { ready = ready || import('./scene.js'); ready.then(m => { if (closed || simple || scene || !d.plan) return; try { scene = m.makeScene(view); paint(); } catch (e) { console.warn('3D view:', e); simple = true; drawStep(); toast('This PC cannot show 3D, so the flat drawing is used instead.'); paint(); } }).catch(() => { simple = true; paint(); }); return; }
    if (simple) { if (scene) { scene.end(); scene = null; } if (!cv) $(view, cv = h('canvas')); const r = Math.min(devicePixelRatio, 2); cv.width = view.clientWidth * r; cv.height = view.clientHeight * r; drawIso(cv, d.plan.container, load, d.plan.items, step, document.documentElement.dataset.theme === 'dark'); }
    else { if (scene.of !== load) { scene.show(d.plan.container, load, d.plan.items); scene.of = load; } scene.step(step, step < load.blocks.length); }
  };
  let ready = null, closed = false;
  const drawStep = () => {
    const load = d.plan && d.plan.loads[at]; if (!load) return $(stepBar);
    const n = load.blocks.length, b = load.blocks[step - 1], say = h('div.small', { style: 'min-height:20px' });
    const tell = () => { const b = load.blocks[step - 1]; say.textContent = b ? `Step ${step} of ${n}: ${describe(b)}` : 'Empty container. The front wall is at the far end.'; };
    const range = h('input', { type: 'range', min: 0, max: n, value: step, 'aria-label': 'Loading step', oninput: e => { step = +e.target.value; tell(); paint(); } });
    const play = btn('', () => { if (timer) { clearInterval(timer); timer = null; return; } if (step >= n) step = 0; timer = setInterval(() => { step++; range.value = step; tell(); paint(); if (step >= n) { clearInterval(timer); timer = null; } }, 550); }, { icon: 'play', title: 'Play or pause the loading' });
    tell(); $(stepBar, h('div.row', { style: 'flex-wrap:nowrap' }, play, range, btn('', () => scene && scene.home(), { icon: 'cube', title: 'Reset the view' }), btn(simple ? '3D view' : 'Flat view', () => { simple = !simple; localStorage.setItem('simple3d', simple ? '1' : ''); cv = null; drawStep(); paint(); })), say);
  };
  const describe = b => { const it = d.plan.items[b.type], turned = Math.abs(b.size[2] - it.height) > .01 ? ', laid on another side' : ''; return `${b.n} x ${it.name || KINDS[it.kind]} (${b.nx} deep, ${b.ny} across, ${b.nz} high${turned}), ${b.z0 > 1 ? 'on top at ' + Math.round(b.z0) + ' cm' : 'on the floor'}, ${Math.round(b.x0)} to ${Math.round(b.x1)} cm from the front wall`; };
  const drawStats = () => {
    if (!d.plan || !d.plan.loads.length) return $(stats, planning && d.items.length ? h('p.muted', 'Working out the loading…') : null);
    const L = d.plan.loads, load = L[at], c = d.plan.container, out = d.plan.left.reduce((a, b) => a + b, 0), warn = [];
    if (load.balance.x < .4 || load.balance.x > .6) warn.push(`Weight sits towards the ${load.balance.x < .5 ? 'front wall' : 'doors'} (centre at ${Math.round(load.balance.x * 100)}% of the length).`);
    if (Math.abs(load.balance.y - .5) > .07) warn.push('One side is heavier than the other.');
    if (c.l - load.used > 40) warn.push(`${Math.round(c.l - load.used)} cm is free at the doors. Brace the last row.`);
    $(stats, h('div.stack', planning && h('p.muted', 'Updating…'), out ? h('div.bar.bad', { style: 'border-radius:8px' }, `${out} packages could not be loaded because they do not fit in this container or are over its weight limit.`) : null,
      h('dl.facts', [[L.length > 1 ? 'Containers needed' : 'Container', L.length > 1 ? `${L.length} x ${c.name}` : c.name], ['Packages in this one', load.count], ['Space used', `${load.cbm.toFixed(2)} of ${(c.l * c.w * c.h / 1e6).toFixed(1)} CBM (${Math.round(load.fill * 100)}%)`], ['Weight', `${Math.round(load.kg).toLocaleString('en-IN')} of ${c.max.toLocaleString('en-IN')} kg`], ['Length used', `${Math.round(load.used)} of ${c.l} cm`]].map(([t, v]) => h('div', h('dt', t), h('dd', h('b', v))))),
      warn.length ? h('ul.small', { style: 'margin:0;padding-left:18px' }, warn.map(w => h('li', w))) : null,
      h('div.row.small', d.plan.items.map((it, i) => { const n = load.blocks.reduce((s, b) => s + (b.type === i ? b.n : 0), 0); return n ? h('span.row', { style: 'gap:5px' }, h('i.swatch', { style: 'background:' + it.color }), `${it.name || KINDS[it.kind]}: ${n}`) : null; }))));
  };
  const drawTabs = () => $(tabs, d.plan && d.plan.loads.length > 1 ? h('div.tabs', { style: 'flex-wrap:wrap;justify-self:start;width:max-content;max-width:100%' }, d.plan.loads.map((l, i) => h('button', { type: 'button', class: i === at ? 'on' : '', onclick: () => { at = i; step = l.blocks.length; draw(); } }, 'Container ' + (i + 1)))) : null);
  const draw = () => { if (timer) { clearInterval(timer); timer = null; } drawTabs(); drawStep(); drawStats(); paint(); };

  // ---- what to load ----
  const len = (it, key, label) => h('input', { value: +(it[key] / U()).toFixed(2) || '', inputmode: 'decimal', 'aria-label': label, title: label, oninput: e => { it[key] = num(e.target.value) * U(); if (it.kind === 'drum' && key === 'length') it.width = it.length; touch(); } });
  const drawItems = () => $(listBox, d.items.length ? d.items.map((it, i) => h('div.cartonrow',
    h('div.row', { style: 'flex-wrap:nowrap' }, h('input', { type: 'color', value: it.color, 'aria-label': 'Colour', oninput: e => { it.color = e.target.value; touch(); } }), h('input', { value: it.name, placeholder: KINDS[it.kind], 'aria-label': 'Name', oninput: e => { it.name = e.target.value; touch(); } }), btn('', () => edit(it), { icon: 'edit', class: 'flat tiny', title: 'Type and stacking rules' }), btn('', () => { d.items.splice(i, 1); drawItems(); touch(); }, { icon: 'x', class: 'flat tiny', title: 'Remove' })),
    h('div.dims', it.kind === 'drum' ? [len(it, 'length', 'Diameter'), h('span.small.muted', { style: 'align-self:center' }, 'across'), len(it, 'height', 'Height')] : [len(it, 'length', 'Length'), len(it, 'width', 'Width'), len(it, 'height', 'Height')], h('input', { value: it.weight || '', inputmode: 'decimal', 'aria-label': 'Weight of one, kg', title: 'Weight of one, kg', oninput: e => { it.weight = num(e.target.value); touch(); } }), h('input', { value: it.qty || '', inputmode: 'numeric', 'aria-label': 'Quantity', title: 'Quantity', style: 'font-weight:600', oninput: e => { it.qty = Math.min(20000, Math.max(0, Math.floor(num(e.target.value)))); touch(); } })),
    (it.kind !== 'carton' || it.tip || it.top || it.floor || it.layers) ? h('div.small.muted', [it.kind !== 'carton' && KINDS[it.kind], it.tip && 'may be laid on its side', it.top && 'nothing on top', it.floor && 'floor only', it.layers && `at most ${it.layers} high`].filter(Boolean).join(', ')) : null)) : h('p.muted', 'Nothing added yet.'));
  const edit = async it => {
    const v = { ...it }, box = h('div.stack');
    const body = () => $(box, field('Type', v, 'kind', { options: KINDS, on: () => { if (v.kind !== 'carton') v.tip = false; if (v.kind === 'drum') v.width = v.length; body(); } }), SIZES[v.kind] && h('label.f', h('span', 'Standard size'), h('select', { onchange: e => { const s = SIZES[v.kind][e.target.value]; if (s) { [v.length, v.width] = s; if (s[2]) v.height = s[2]; } } }, h('option', { value: '' }, 'As entered'), Object.keys(SIZES[v.kind]).map(s => h('option', { value: s }, s + ' cm')))), v.kind === 'carton' && field('May be laid on its side', v, 'tip', { type: 'checkbox' }), field('Fragile: put nothing on top', v, 'top', { type: 'checkbox' }), field('Only on the floor', v, 'floor', { type: 'checkbox' }), field('Most layers allowed (empty for no limit)', v, 'layers', { number: true }));
    body(); if (await dialog(it.name || KINDS[it.kind], close => ({ body: box, foot: [btn('Cancel', () => close()), btn('Apply', () => close(true), { class: 'main' })] }))) { Object.assign(it, v); drawItems(); touch(); }
  };
  const palletise = async () => {
    const v = { name: '', length: 40, width: 30, height: 25, weight: 8, qty: 400, size: '120x100', high: 150, tare: 22 }, says = h('p'), calc = () => { const [l, w] = v.size.split('x').map(Number), r = pack({ l, w, h: Math.max(0, v.high - 14.4), max: 1500 }, [{ ...v, qty: 999, layers: 0 }], { budget: 60, maxContainers: 1 }), one = r.loads[0]; if (!one) { says.textContent = 'These cartons do not fit on that pallet.'; return null; } const per = Math.min(one.count, v.qty), top = Math.max(...one.blocks.map(b => b.z1)); says.textContent = `${per} cartons on each pallet, ${Math.ceil(v.qty / per)} pallets, each ${Math.round(top + 14.4)} cm high and ${Math.round(per * v.weight + v.tare)} kg.`; return { l, w, per, h: top + 14.4 }; }, o = { number: true, on: debounce(() => calc(), 200) };
    calc();
    if (await dialog('Put cartons on pallets', close => ({ body: [field('What is in the cartons', v, 'name'), h('div.grid', field('Length, cm', v, 'length', o), field('Width, cm', v, 'width', o), field('Height, cm', v, 'height', o), field('Weight of one, kg', v, 'weight', o), field('Number of cartons', v, 'qty', o), field('Highest a pallet may be, cm', v, 'high', o), field('Pallet', v, 'size', { options: { '120x100': '120 x 100 cm', '120x80': '120 x 80 cm', '121.9x101.6': 'US 121.9 x 101.6 cm', '80x60': '80 x 60 cm' }, on: () => calc() }), field('Empty pallet, kg', v, 'tare', o)), says], foot: [btn('Cancel', () => close()), btn('Add the pallets', () => { if (!calc()) throw new Error('These cartons do not fit on that pallet.'); close(true); }, { class: 'main' })] }))) {
      const r = calc(), full = Math.floor(v.qty / r.per), rest = v.qty - full * r.per, base = { kind: 'pallet', length: r.l, width: r.w, height: Math.round(r.h * 10) / 10 }, label = v.name || 'cartons';
      if (full) d.items.push(item({ ...base, name: `Pallet of ${r.per} ${label}`, qty: full, weight: r.per * v.weight + v.tare })); if (rest) d.items.push(item({ ...base, name: `Pallet of ${rest} ${label}`, qty: 1, weight: rest * v.weight + v.tare, top: true })); drawItems(); touch();
    }
  };
  const fromExcel = async () => { const f = await pickFile('.xlsx,.xls,.xlsm'); if (!f) return; const fd = new FormData(); fd.append('file', f); const { items } = await api('cartons', fd); if (d.items.length && d.items.every(i => !i.name)) d.items = []; items.forEach(i => d.items.push(item(i))); drawItems(); touch(); toast(`${items.reduce((s, i) => s + i.qty, 0)} packages in ${items.length} sizes were read. Check the first few against the packing list.`); };
  const drawLeft = () => {
    const c = d.container, custom = { container: CONTAINERS.some(x => x.id === c.id) ? c.id : 'own' };
    $(left, h('section.card', h('header', h('h2', 'Container')), h('div.in.stack', field('Plan name', name, 'v', { placeholder: 'For example, 40HC to Genoa', on: k.touch }), field('Type', custom, 'container', { options: { ...Object.fromEntries(CONTAINERS.map(x => [x.id, x.name])), own: 'Own size (truck, room)' }, on: v => { d.container = v === 'own' ? { ...c, id: 'own', name: 'Own size' } : { ...CONTAINERS.find(x => x.id === v) }; drawLeft(); touch(); } }), h('div.grid', { style: 'grid-template-columns:repeat(4,1fr)' }, [['l', 'Length, cm'], ['w', 'Width, cm'], ['h', 'Height, cm'], ['max', 'Limit, kg']].map(([key, t]) => { const f = field(t, c, key, { number: true, on: touch }); f.querySelector('input').readOnly = custom.container !== 'own'; return f; })))),
      h('section.card', h('header', h('h2', 'What to load'), h('select', { style: 'width:auto', 'aria-label': 'Unit', value: d.unit, onchange: e => { d.unit = e.target.value; drawItems(); drawHead(); k.touch(); } }, Object.keys(UNITS).map(u => h('option', { value: u }, u)))), h('div.in', heads, listBox, h('div.row', { style: 'margin-top:12px' }, btn('Add cartons', () => { d.items.push(item()); drawItems(); touch(); }, { icon: 'plus' }), btn('From Excel', fromExcel, { icon: 'up' }), btn('Build pallets', palletise)))));
    drawHead(); drawItems();
  };
  const heads = h('div.dims.small.muted', { style: 'display:grid;grid-template-columns:repeat(5,1fr);gap:6px' }), drawHead = () => $(heads, ['Length', 'Width', 'Height', 'Weight', 'Quantity'].map((t, i) => h('span', i < 3 ? `${t}, ${d.unit}` : i === 3 ? 'kg each' : t)));

  // ---- paper ----
  const pdf = async () => {
    if (!d.plan || !d.plan.loads.length) throw new Error('There is no loading to print yet.');
    if (!window.jspdf) await new Promise((ok, no) => document.head.append(h('script', { src: 'vendor/jspdf.js', onload: ok, onerror: () => no(new Error('The PDF part of the app could not be loaded.')) })));
    const doc = new window.jspdf.jsPDF({ unit: 'mm', format: 'a4', compress: true }), c = d.plan.container, clean = s => String(s).replace(/[^\x20-\xFF]/g, '');
    d.plan.loads.forEach((load, i) => {
      if (i) doc.addPage(); let y = 16; const line = (t, x, s = 9, b) => { doc.setFont('helvetica', b ? 'bold' : 'normal'); doc.setFontSize(s); doc.text(clean(t), x, y); };
      line(app.company, 14, 9); y += 7; line('Container loading plan' + (d.plan.loads.length > 1 ? `, container ${i + 1} of ${d.plan.loads.length}` : ''), 14, 15, true); y += 6; line(name.v || summaryName(), 14, 10); y += 6;
      line(`${c.name}, inside ${c.l} x ${c.w} x ${c.h} cm    ${load.count} packages    ${load.cbm.toFixed(3)} CBM (${Math.round(load.fill * 100)}%)    ${load.kg.toFixed(1)} kg of ${c.max}    length used ${Math.round(load.used)} cm`, 14); y += 3;
      const pic = (w, hh, fn) => { const cv = h('canvas'); cv.width = w; cv.height = hh; const g = cv.getContext('2d'); fn(cv); g.globalCompositeOperation = 'destination-over'; g.fillStyle = '#fff'; g.fillRect(0, 0, w, hh); return cv.toDataURL('image/jpeg', .88); };
      doc.addImage(pic(1500, 800, cv => drawIso(cv, c, load, d.plan.items)), 'JPEG', 14, y, 182, 97); y += 101;
      for (const [t, ax, hgt] of [['From the side (front wall on the left, doors on the right)', 'z', c.h], ['From above', 'y', c.w]]) { line(t, 14, 8); y += 1.5; const k2 = Math.min(182 / c.l, 34 / Math.max(c.h, c.w)), w = c.l * k2, hh = hgt * k2; doc.addImage(pic(Math.round(w * 8), Math.round(hh * 8), cv => drawPlan(cv, c, load, d.plan.items, ax)), 'JPEG', 14, y, w, hh); y += hh + 5; }
      line('What is inside', 14, 10, true); y += 5;
      const row = cells => { cells.forEach(([t, x, b]) => line(t, x, 8.5, b)); y += 4.6; if (y > 284) { doc.addPage(); y = 16; } };
      row([['Package', 20, true], ['Size, cm', 112, true], ['Each, kg', 146, true], ['Packed', 166, true], ['Total', 184, true]]);
      d.plan.items.forEach((it, t) => { const n = load.blocks.reduce((s, b) => s + (b.type === t ? b.n : 0), 0); if (!n) return; doc.setFillColor(it.color); doc.rect(14, y - 3, 3.5, 3.5, 'F'); row([[(it.name || KINDS[it.kind]).slice(0, 56), 20], [[it.length, it.width, it.height].map(v => +(+v).toFixed(1)).join(' x '), 112], [String(it.weight || ''), 146], [String(n), 166], [String(it.qty), 184]]); });
      y += 3; if (y > 262) { doc.addPage(); y = 16; } line('Loading order, starting at the front wall', 14, 10, true); y += 5;
      load.blocks.forEach((b, n) => { const parts = doc.setFont('helvetica', 'normal').setFontSize(8.5).splitTextToSize(clean(describe(b)), 172); parts.forEach((t, q) => row([[q ? '' : String(n + 1), 14], [t, 22]])); });
    });
    const pages = doc.getNumberOfPages(); for (let i = 1; i <= pages; i++) { doc.setPage(i); doc.setFontSize(8); doc.text(`Page ${i} of ${pages}`, 196, 291, { align: 'right' }); doc.text('Sizes are theoretical. Check cartons for bulging before loading.', 14, 291); }
    return doc.output('blob');
  };
  drawLeft(); $(right, tabs, h('section.card', h('div.in.stack', view, stepBar)), h('section.card', h('div.in', stats)));
  if (d.plan) step = d.plan.loads.length ? d.plan.loads[0].blocks.length : 0; else if (d.items.length) run();
  setTimeout(draw); const ro = new ResizeObserver(debounce(() => { if (simple) paint(); }, 150)); ro.observe(view);
  k.offer(v => { d = v.data; name.v = v.title; at = 0; drawLeft(); d.plan ? (step = (d.plan.loads[0] || { blocks: [] }).blocks.length, draw()) : run(); });
  const filename = () => (name.v || summaryName()) + '.pdf';
  return {
    title: rec.id ? rec.title : 'New loading plan', search: false, body: h('div.plan', left, right),
    tools: [jobId && h('a.btn', { href: '#/job/' + jobId }, 'Open shipment'), btn('PDF', async () => download(await pdf(), filename()), { icon: 'down' }), jobId && btn('Attach PDF to shipment', async () => { const f = new FormData(); f.append('kind', 'plan'); f.append('file', new File([await pdf()], filename().replace(/[\\/:*?"<>|]+/g, '-'), { type: 'application/pdf' })); await api(`jobs/${jobId}/files`, f); toast('Attached. It is under Files on the shipment.'); }, { icon: 'up' }), btn('Save', async () => { if (planning) throw new Error('Wait a moment until the loading is worked out.'); return k.save(); }, { class: 'main' })],
    dirty: () => k.touched, close: () => { closed = true; k.stop(); run.cancel(); ro.disconnect(); if (timer) clearInterval(timer); if (worker) worker.terminate(); if (scene) scene.end(); }, onEvent: k.event,
  };
}
