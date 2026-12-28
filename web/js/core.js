// Small shared toolkit. Text always goes in as text nodes, never as HTML, so nothing typed into a field can run.
const PATHS = {
  home: 'M3 11l9-8 9 8v9a1 1 0 01-1 1h-5v-7H9v7H4a1 1 0 01-1-1z', search: 'M11 4a7 7 0 100 14 7 7 0 000-14zM21 21l-5-5', plus: 'M12 5v14M5 12h14', check: 'M5 12l5 5L20 7',
  x: 'M6 6l12 12M18 6L6 18', quote: 'M6 3h9l4 4v14H6zM14 3v5h5M9 13h7M9 17h5', cube: 'M12 3l8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12L4 7.5M12 12v9', report: 'M4 4h16v16H4zM4 9h16M10 9v11',
  book: 'M5 4h13v16H6a1 1 0 01-1-1zM9 9h5M9 13h5', gear: 'M12 9a3 3 0 100 6 3 3 0 000-6zM19 12l2-1-2-4-2 1-2-1-1-2h-4L9 7 7 8 5 7l-2 4 2 1v0l-2 1 2 4 2-1 2 1 1 2h4l1-2 2-1 2 1 2-4z',
  edit: 'M4 20h4L19 9l-4-4L4 16zM13 7l4 4', trash: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13', file: 'M6 3h8l4 4v14H6zM14 3v5h4', up: 'M12 16V4M7 9l5-5 5 5M4 20h16', down: 'M12 4v12M7 11l5 5 5-5M4 20h16',
  copy: 'M9 9h11v12H9zM5 15H4V3h12v1', more: 'M5 12h.01M12 12h.01M19 12h.01', moon: 'M20 14A8 8 0 1110 4a7 7 0 0010 10z', out: 'M14 4h5v16h-5M4 12h11M11 8l4 4-4 4', flag: 'M5 21V4h13l-3 4 3 4H5',
  eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 100 6 3 3 0 000-6z', print: 'M7 8V3h10v5M7 17H4V8h16v9h-3M7 14h10v7H7z', back: 'M15 5l-7 7 7 7', mail: 'M3 6h18v12H3zM3 7l9 7 9-7', pin: 'M12 21s-7-6.500-7-12a7 7 0 0114 0c0 5.500-7 12-7 12zM12 6.500a2.500 2.500 0 100 5 2.500 2.500 0 000-5z', person: 'M12 4a4 4 0 100 8 4 4 0 000-8zM4 21c0-5 4-7 8-7s8 2 8 7', money: 'M6 4h12M6 9h12M6 4h5a5 5 0 010 10H6l8 7', tag: 'M3 12V4h8l10 10-8 8zM7.5 8.5h.01', key: 'M15 4a5 5 0 11-4 8L4 19v2h3l1-2h2v-2h2l1-2', play: 'M7 4l13 8-13 8z',
};
export function icon(name) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'i'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', PATHS[name]); s.append(p);
  return s;
}
export function h(spec, attrs, ...kids) {
  const [tag, ...cls] = spec.split('.'), el = document.createElement(tag || 'div');
  if (cls.length) el.className = cls.join(' ');
  if (attrs && (typeof attrs !== 'object' || attrs instanceof Node || Array.isArray(attrs))) { kids.unshift(attrs); attrs = null; }
  let late = {};
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false && !(k in el)) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className += ' ' + v;
    else if (k === 'style') el.style.cssText = v;
    else if (k === 'value') late.value = v;
    else if (['checked', 'disabled', 'hidden', 'readOnly', 'multiple', 'required', 'selected', 'autofocus'].includes(k)) el[k] = v;
    else el.setAttribute(k, v);
  }
  el.append(...kids.flat(9).filter(k => k !== null && k !== undefined && k !== false).map(k => k instanceof Node ? k : String(k)));
  if ('value' in late) el.value = late.value;
  return el;
}
export const btn = (label, onclick, o = {}) => h('button.btn', { type: 'button', class: o.class || '', title: o.title, 'aria-label': label ? null : o.title, disabled: o.disabled, onclick: async e => {
  const b = e.currentTarget; if (b.dataset.busy) return;
  b.dataset.busy = 1; try { await onclick(e); } catch (err) { fail(err); } finally { delete b.dataset.busy; }
} }, o.icon && icon(o.icon), label);
export const $ = (el, ...kids) => { el.replaceChildren(...kids.flat(9).filter(Boolean)); return el; };

export const app = { user: null, settings: {}, people: [], cid: null };
export const DEPTS = { sea_export: 'Sea export', sea_import: 'Sea import', air_export: 'Air export', air_import: 'Air import' };
export const FILE_KINDS = { checklist: 'Checklist', bl: 'BL instruction', awb: 'AWB instruction', billing: 'Billing sheet', notice: 'Notice cum invoice', invoice: 'Invoice', packing: 'Packing list', plan: 'Loading plan', other: 'File' };

export class ApiError extends Error { constructor(data, status) { super(data.error || 'The main PC did not understand the request.'); this.data = data; this.status = status; } }
export async function api(path, data, method) {
  const form = data instanceof FormData;
  let res;
  try {
    res = await fetch('/api/' + path, { method: method || (data === undefined ? 'GET' : 'POST'), headers: { 'X-LK': '1', ...(data !== undefined && !form ? { 'Content-Type': 'application/json' } : {}) }, body: form ? data : data === undefined ? undefined : JSON.stringify(data) });
  } catch { throw new Error('The main PC is not answering. Check that it is switched on and on the same network. Nothing you typed is lost.'); }
  if (res.ok && (res.headers.get('Content-Type') || '').includes('spreadsheet')) return res.blob();
  const out = await res.json().catch(() => ({}));
  if (!res.ok) { if (out.signin && app.user) { app.user = null; dispatchEvent(new Event('signedout')); } throw new ApiError(out, res.status); }
  return out;
}

export function toast(text, action, bad) {
  let box = document.getElementById('toasts');
  if (!box) document.body.append(box = h('div', { id: 'toasts', role: 'status' }));
  const t = h('div.toast', { class: bad ? 'bad' : '' }, h('div.grow', text), action, h('button.btn.flat.tiny', { style: 'color:inherit', 'aria-label': 'Close', onclick: () => t.remove() }, icon('x')));
  while (box.children.length > 2) box.firstChild.remove();
  box.append(t); setTimeout(() => t.remove(), bad ? 9000 : 4500); return t;
}
export const fail = err => { if (!(err instanceof ApiError)) console.error(err); toast(err.message, null, true); };

/** Shows a dialog; resolves with what `close(value)` was given, or undefined when dismissed. */
export function dialog(title, build, { big } = {}) {
  return new Promise(resolve => {
    const before = document.activeElement;
    const close = v => { veil.remove(); document.removeEventListener('keydown', key, true); before && before.focus && before.focus(); resolve(v); };
    const key = e => {
      if (veil !== [...document.querySelectorAll('.veil')].pop()) return;
      if (e.key === 'Escape') { e.stopPropagation(); close(); }
      if (e.key === 'Tab') { const f = [...veil.querySelectorAll('button,input,select,textarea,a[href]')].filter(x => !x.disabled); if (f.length) { const i = f.indexOf(document.activeElement); if (e.shiftKey && i <= 0) { e.preventDefault(); f[f.length - 1].focus(); } else if (!e.shiftKey && i === f.length - 1) { e.preventDefault(); f[0].focus(); } } }
    };
    const { body, foot } = build(close);
    const veil = h('div.veil', h('div.dialog', { class: big ? 'big' : '', role: 'dialog', 'aria-modal': 'true', 'aria-label': title }, h('header', h('h2', title), btn('', () => close(), { icon: 'x', class: 'flat', title: 'Close' })), h('div.in', body), foot && h('footer', foot)));
    document.body.append(veil); document.addEventListener('keydown', key, true);
    (veil.querySelector('.in input, .in select, .in textarea') || veil.querySelector('footer .main') || veil.querySelector('button')).focus();
  });
}
export const confirmBox = (title, text, yes, bad) => dialog(title, close => ({ body: h('p', text), foot: [btn('Cancel', () => close()), btn(yes, () => close(true), { class: bad ? 'bad' : 'main' })] }));

export function menu(label, items, o = {}) {
  const box = h('div.menu'), list = h('div', { hidden: true });
  const shut = e => { if (!box.contains(e.target)) { list.hidden = true; document.removeEventListener('click', shut); } };
  box.append(btn(label, () => { list.hidden = !list.hidden; if (!list.hidden) document.addEventListener('click', shut); }, o), list);
  list.append(...items.filter(Boolean).map(([text, ic, fn]) => h('button', { type: 'button', onclick: async () => { list.hidden = true; try { await fn(); } catch (e) { fail(e); } } }, icon(ic), text)));
  return box;
}

export function download(blob, name) {
  const a = h('a', { href: URL.createObjectURL(blob), download: name.replace(/[\\/:*?"<>|]+/g, '-') });
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}
export function pickFile(accept) {
  return new Promise(res => { const i = h('input', { type: 'file', accept, style: 'display:none', onchange: () => { res(i.files[0]); i.remove(); } }); document.body.append(i); i.click(); });
}
/** Works on plain http addresses too, where the modern clipboard interface is switched off. */
export function copy(text, html) {
  const box = h('div', { style: 'position:fixed;left:-9999px;top:0;background:#fff;color:#000', contenteditable: 'true' });
  let ok = false;
  const put = e => { e.preventDefault(); e.clipboardData.setData('text/plain', text); if (html) e.clipboardData.setData('text/html', html); ok = true; };
  box.textContent = '.'; document.body.append(box);
  const r = document.createRange(); r.selectNodeContents(box); const s = getSelection(); s.removeAllRanges(); s.addRange(r);
  document.addEventListener('copy', put, { once: true }); document.execCommand('copy'); document.removeEventListener('copy', put); s.removeAllRanges(); box.remove();
  toast(ok ? html ? 'Copied. Paste it into your email.' : 'Copied.' : 'Copying was blocked by the browser.', null, !ok);
}
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const num = v => { const n = parseFloat(String(v ?? '').replace(/,/g, '')); return Number.isFinite(n) ? n : 0; };
export const money = n => (+n || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const size = b => b < 1e6 ? Math.max(1, Math.round(b / 1024)) + ' KB' : (b / 1048576).toFixed(1) + ' MB';
export const first = t => String(t || '').split('\n')[0];
export const iso = d => { const p = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`; };
/** 2026-06-20 (or 20/06/2026, 20.06.2026) as a Date; anything else is null */
export function day(t) {
  let m = /^(\d{4})-(\d\d?)-(\d\d?)/.exec(t || ''); if (m) return new Date(+m[1], m[2] - 1, +m[3]);
  m = /^(\d\d?)[./-](\d\d?)[./-](\d{4})/.exec(t || ''); return m ? new Date(+m[3], m[2] - 1, +m[1]) : null;
}
export const showDay = t => { const d = day(t); return d ? d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: d.getFullYear() === new Date().getFullYear() ? undefined : 'numeric' }) : t || ''; };
export const plainDay = t => { const d = day(t); return d ? iso(d).split('-').reverse().join('.') : t || ''; };
export function ago(t) {
  const d = new Date(t), s = (Date.now() - d) / 1000;
  if (isNaN(d)) return ''; if (s < 60) return 'just now'; if (s < 3600) return Math.floor(s / 60) + ' min ago';
  const time = d.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });
  return new Date().toDateString() === d.toDateString() ? time : d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) + ', ' + time;
}
export const debounce = (fn, ms) => { let t; const f = (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; f.cancel = () => clearTimeout(t); return f; };

/** A labelled input bound to obj[key]. */
export function field(label, obj, key, o = {}) {
  const set = e => { obj[key] = o.type === 'checkbox' ? e.target.checked : o.number ? num(e.target.value) : e.target.value; o.on && o.on(obj[key]); };
  if (o.type === 'checkbox') return h('label.c', h('input', { type: 'checkbox', checked: !!obj[key], onchange: set }), label);
  const v = obj[key] ?? '';
  const el = o.options ? h('select', { onchange: set, value: v }, Object.entries(o.options).map(([k, t]) => h('option', { value: k }, t)))
    : h(o.rows ? 'textarea' : 'input', { ...(o.rows ? { rows: o.rows } : { type: o.type === 'date' && v && !/^\d{4}-\d\d-\d\d$/.test(v) ? 'text' : o.type || 'text' }), value: o.number && !v ? '' : v, list: o.list, placeholder: o.placeholder, oninput: set, inputmode: o.number ? 'decimal' : null, autocomplete: o.autocomplete || 'off', 'data-key': key });
  if (o.list) el.setAttribute('list', o.list);
  return label ? h('label.f', { style: o.style }, h('span', label), el, o.hint && h('span', o.hint)) : el;
}

/** An editable table over an array of rows. Several cells copied from Excel can be pasted in at once. */
export function rowsEditor(cols, rows, blank, changed, o = {}) {
  const table = h('table.edit'), wrap = h('div.stack', h('div.scroll', table), h('div.row', btn(o.add || 'Add row', () => { rows.push(blank()); draw(); changed(); const r = table.rows[table.rows.length - 1]; r && r.querySelector('input').focus(); }, { icon: 'plus', class: 'tiny' }), o.extra));
  const draw = () => $(table, rows.length ? h('thead', h('tr', cols.map(c => h('th', { class: c.number ? 'num' : '', style: c.w ? `width:${c.w}` : '' }, c.label)), h('th'))) : null, h('tbody', rows.map((r, i) => h('tr', cols.map((c, ci) => h('td', c.calc ? h('div.num', { style: 'padding:7px' }, c.calc(r)) :
    h('input', { value: c.number && !r[c.key] ? '' : r[c.key] ?? '', class: c.number ? 'num' : '', 'aria-label': `${c.label}, row ${i + 1}`, list: c.list, title: c.check ? c.check(r[c.key]) : null, style: c.check && c.check(r[c.key]) ? 'border-color:var(--red)' : '',
      oninput: e => { r[c.key] = c.number ? num(e.target.value) : e.target.value; c.on && c.on(r); changed(); if (c.on || o.calc) recalc(e.target); },
      onchange: () => { if (c.check) draw(); },
      onpaste: e => {
        const t = e.clipboardData.getData('text/plain'); if (!/[\t\n]./.test(t.trim())) return;
        e.preventDefault();
        t.replace(/\r/g, '').replace(/\n+$/, '').split('\n').forEach((line, k) => { const row = rows[i + k] || (rows[i + k] = blank()); line.split('\t').forEach((v, n) => { const cc = cols.filter(x => !x.calc)[cols.slice(0, ci).filter(x => !x.calc).length + n]; if (cc) row[cc.key] = cc.number ? num(v) : v.trim(); }); });
        draw(); changed();
      } }))), h('td', btn('', () => { rows.splice(i, 1); draw(); changed(); }, { icon: 'x', class: 'flat tiny', title: `Remove row ${i + 1}` }))))));
  const recalc = input => { const tr = input.closest('tr'), i = tr.sectionRowIndex; cols.forEach((c, ci) => { const td = tr.cells[ci]; if (c.calc) td.firstChild.textContent = c.calc(rows[i]); else if (td.firstChild !== input) td.firstChild.value = c.number && !rows[i][c.key] ? '' : rows[i][c.key] ?? ''; }); };
  wrap.draw = draw; draw();
  return wrap;
}

/** Autosaved copy of unfinished typing, on this PC only. */
export const draft = {
  save: (k, v) => { try { localStorage.setItem('draft:' + k, JSON.stringify({ at: Date.now(), by: app.user.id, v })); } catch {} },
  load: k => { try { const d = JSON.parse(localStorage.getItem('draft:' + k)); return d && d.by === app.user.id && Date.now() - d.at < 14 * 864e5 ? d.v : null; } catch { return null; } },
  drop: k => localStorage.removeItem('draft:' + k),
};
export const go = hash => { location.hash = '/' + hash; };
