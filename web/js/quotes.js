import { quoteCharges, letter } from './logic.js';
import { mailDialog } from './mail.js';
import { h, $, btn, icon, api, app, toast, fail, confirmBox, dialog, menu, go, field, ago, debounce, copy, download, DEPTS, esc, iso, plainDay, draft, ApiError } from './core.js';

const NAMES = { quote: ['Quotations', 'quotation'], plan: ['Container loading', 'loading plan'], report: ['Stuffing reports', 'stuffing report'] };
export async function recordList(kind) {
  const [title, one] = NAMES[kind], f = { q: '' }, list = h('div');
  const load = async () => {
    const { records } = await api(`records?kind=${kind}&q=${encodeURIComponent(f.q)}`);
    $(list, records.length ? h('div.card.scroll', h('table.list', h('thead', h('tr', [kind === 'quote' ? 'Reference' : 'Name', kind === 'quote' && 'For', 'Shipment', 'Saved by', 'Saved', ''].filter(t => t !== false).map(t => h('th', t)))), h('tbody', records.map(r => h('tr', { onclick: e => { if (!e.target.closest('a,button')) go(`${kind}/${r.id}`); } },
      h('td', h('a', { href: `#/${kind}/${r.id}`, style: 'font-weight:600;text-decoration:none' }, kind === 'quote' ? r.ref : r.title)), kind === 'quote' && h('td', r.title), h('td', r.job_no ? h('a', { href: '#/job/' + r.job_id }, r.job_no) : ''), h('td', r.updated_by), h('td.muted', ago(r.updated_at)),
      h('td', { style: 'text-align:right;white-space:nowrap' }, btn('', () => go(`${kind}/new?copy=${r.id}`), { icon: 'copy', class: 'flat tiny', title: 'Start a new one from this' }), btn('', async () => { if (await confirmBox('Delete this ' + one + '?', `${r.ref || r.title} will be deleted for everyone.`, 'Delete', true)) { await api('records/' + r.id, {}, 'DELETE'); await load(); } }, { icon: 'trash', class: 'flat tiny', title: 'Delete' })))))))
      : h('div.card', h('div.empty', f.q ? 'Nothing matches.' : `No saved ${one}s yet.`)));
  };
  const again = debounce(() => load().catch(fail), 220); await load();
  const tools = kind === 'quote' ? [h('a.btn', { href: '#/quote/new?kind=import' }, icon('plus'), 'Import quotation'), h('a.btn.main', { href: '#/quote/new?kind=export' }, icon('plus'), 'Export quotation')] : h('a.btn.main', { href: `#/${kind}/new` }, icon('plus'), 'New ' + one);
  return { title, tools, body: [h('input', { type: 'search', style: 'max-width:320px', placeholder: 'Filter', 'aria-label': 'Filter', oninput: e => { f.q = e.target.value; again(); } }), list], onEvent: e => { if (e.t === 'resync' || e.t === 'record' && e.kind === kind) again(); } };
}

/** Saving shared records: quotations, plans and reports all behave the same way. */
export function keeper(kind, rec, get) {
  const key = kind + (rec.id || 'new'), s = { touched: false, rec };
  const auto = debounce(() => draft.save(key, get()), 400);
  s.touch = () => { s.touched = true; auto(); };
  s.save = async () => {
    const body = { ...get(), kind, rev: s.rec.rev };
    try { const isNew = !s.rec.id; s.rec = await api('records' + (isNew ? '' : '/' + s.rec.id), body, isNew ? 'POST' : 'PUT'); auto.cancel(); draft.drop(key); s.touched = false; if (isNew) go(`${kind}/${s.rec.id}`); toast('Saved.'); return s.rec; }
    catch (e) {
      if (!(e instanceof ApiError) || e.status !== 409) throw e;
      const c = e.data.conflict, v = await dialog(`${c.updated_by} saved this first`, close => ({ body: h('p', 'Your version and theirs differ. Keep both by saving yours as a separate copy, or replace theirs.'), foot: [btn('Replace theirs', () => close('over')), btn('Save mine as a copy', () => close('copy'), { class: 'main' })] }));
      if (v === 'over') { s.rec = { ...s.rec, rev: c.rev }; return s.save(); }
      if (v === 'copy') { s.rec = { ref: '' }; s.copying = true; return s.save(); }
    }
  };
  s.offer = put => { const d = draft.load(key); if (d) setTimeout(() => toast('You have unsaved work from last time.', btn('Bring it back', () => { put(d); s.touched = true; }, { class: 'tiny' }))); };
  s.stop = () => auto.cancel();
  s.event = e => { if (e.t === 'record' && s.rec.id && e.id === s.rec.id && e.by !== app.user.name) { if (s.touched) toast(e.deleted ? `${e.by} deleted this. Saving will not work; copy it first.` : `${e.by} just saved a newer version of this.`, null, true); else if (e.deleted) go(kind + 's'); else app.reload(); } };
  return s;
}

const X = (n, c, ...cells) => ({ name: n, color: 'black', show: true, cells: c.length ? c : cells });
const all = (v, n) => Array(n).fill(v);
export const DEFAULTS = {
  export: () => ({ kind: 'export', ref: '', subject: 'Quotation for Export Local Charges', customer: '', attention: '', date: iso(new Date()), validity: 'Valid for 15 Days', note: 'We are pleased to quote our best rates for your shipment details below:', footer: '** Rates are subject to change and specific terms and conditions. **',
    columns: ['Chennai - LCL', 'Chennai - 20ft', 'Chennai - 40ft', 'Tuti. LCL', 'Tuti. 20ft', 'Tuti. 40ft'].map((name, i) => ({ name, color: i < 3 ? 'green' : 'blue', show: true })),
    rows: [X('Documentation', all('Rs.1000/- per Bill', 6)), X('CFS Charges', all('AT ACTUALS', 6)), X('Container Transportation Charges', ['N.A.', 'Rs.9500/- per 20ft', 'Rs.10500/- per 40ft', 'N.A.', 'Rs.9500/- per 20ft', 'Rs.10500/- per 40ft']), X('Loading into container', ['N.A.', 'Rs.750/- per 20ft', 'Rs.1200/- per 40ft', 'N.A.', 'Rs.750/- per 20ft', 'Rs.1200/- per 40ft']),
      X('Handling Charges', ['Rs.1000/- per Bill', 'Rs.2000/- per 20ft', 'Rs.3000/- per 40ft', 'Rs.1000/- per Bill', 'Rs.3000/- per 20ft', 'Rs.4000/- per 40ft']), X('Survey Charges', ['N.A.', 'Rs.850/- per 20ft', 'Rs.950/- per 40ft', 'N.A.', 'Rs.1250/- per 20ft', 'Rs.1400/- per 40ft']), X('Service Charges', ['Rs.1620/- per Bill', 'Rs.2610/- per 20ft', 'Rs.3000/- per 40ft', 'Rs.1620/- per Bill', 'Rs.2610/- per 20ft', 'Rs.3000/- per 40ft']),
      X('Country of Origin', all('Rs.500/- per Inv.', 6)), X('Fumigation Charges', all('Will advise', 6)), X('VGM/Form13/Transshipment', ['N.A.', 'Rs.1300/- per 20ft', 'Rs.1300/- per 40ft', 'N.A.', 'Rs.1300/- per 20ft', 'Rs.1300/- per 40ft']), X('Cargo movement from factory to CFS & Unloading Charges', all('Shippers scope', 6))] }),
  import: () => ({ ...DEFAULTS.export(), kind: 'import', subject: 'Quotation for Import Local Charges', note: 'We are pleased to quote our best rates for your import shipment details below:',
    columns: [['40 FCL', 'blue'], ['20FCL', 'blue'], ['LCL', 'green']].map(([name, color]) => ({ name, color, show: true })),
    rows: [X('Customs Duty', all('At Actuals', 3)), X('Liner Delivery order charges', all('At Actuals', 3)), X('CFS Charges', all('At Actuals', 3)), X('Documentation', all('Rs.1500/- per Bill', 3)), X('Handling Charges', ['Rs.3500/- per 40ft', 'Rs.2500/- per 20ft', 'Rs.1200/- per LCL']), X('Delivery expenses', all('At Actuals', 3)), X('Service Charges', ['Rs.3000/- per 40ft', 'Rs.2500/- per 20ft', 'Rs.1800/- per LCL']),
      X('Container Transportation', ['Rs.10500/- per 40ft', 'Rs.9500/- per 20ft', 'N.A.']), X('Cargo Transportation', ['N.A.', 'N.A.', 'Rs.3500/- per LCL']), X('Loading Charges', ['Rs.1200/- per 40ft', 'Rs.800/- per 20ft', 'Rs.500/- per LCL']), X('PQ', all('At Actuals', 3)), X('Fumigation', ['Rs.1500/-', 'Rs.1200/-', 'Will advise'])] }),
};
export function quoteHtml(q) {
  const frame = q.kind === 'import' ? '#7d0c12' : '#c12026', blue = q.kind === 'import' ? '#4f46e5' : '#1565c0', cols = q.columns.map((c, i) => ({ ...c, i })).filter(c => c.show), td = 'border:1px solid #94a3b8;padding:7px 10px;font-size:13px;';
  const line = (l, v) => v ? `<div style="font-size:14px;margin-bottom:3px">${l}: <b>${esc(v)}</b></div>` : '';
  return `<div style="font-family:Segoe UI,Arial,sans-serif;color:#000"><div style="font-size:18px;font-weight:bold;color:${frame};margin-bottom:4px">${esc(q.subject)}</div><div style="font-size:13px;margin-bottom:10px">Ref: <b>${esc(q.ref || 'given when saved')}</b>&nbsp;&nbsp; ${esc(plainDay(q.date))}&nbsp;&nbsp; ${esc(q.validity)}</div>${line('To', q.customer)}${line('Attention', q.attention)}<p style="font-size:14px;margin:10px 0">${esc(q.note)}</p>`
    + `<table cellspacing="0" cellpadding="0" style="border-collapse:collapse;border:2px solid ${frame}"><tr><th style="${td}background:${frame};color:#fff;text-align:left">Particulars</th>${cols.map(c => `<th style="${td}background:${c.color === 'blue' ? '#ddebf7;color:#1565c0' : '#e2f0d9;color:#2e7d32'}">${esc(c.name)}</th>`).join('')}</tr>`
    + q.rows.filter(r => r.show).map(r => { const col = r.color === 'blue' ? blue : '#000'; return `<tr><td style="${td}color:${col}"><b>${esc(r.name)}</b></td>${cols.map(c => `<td style="${td}text-align:center;color:${col}">${esc(r.cells[c.i])}</td>`).join('')}</tr>`; }).join('') + `</table><p style="font-size:12px;color:#475569;font-style:italic;margin:10px 0 0">${esc(q.footer)}</p></div>`;
}
export const quoteText = q => { const cols = q.columns.map((c, i) => ({ ...c, i })).filter(c => c.show); return [q.subject, `Ref: ${q.ref}   ${plainDay(q.date)}   ${q.validity}`, q.customer && 'To: ' + q.customer, q.attention && 'Attention: ' + q.attention, '', q.note, '', ...q.rows.filter(r => r.show).flatMap(r => [r.name, ...cols.map(c => `   ${c.name}: ${r.cells[c.i] || ''}`)]), '', q.footer].filter(x => x !== '' && x !== undefined || x === '').join('\n'); };
export function preview(html) { const box = h('div.sheet'); box.append(new DOMParser().parseFromString(html, 'text/html').body.firstChild); return box; }

const grow = t => { t.style.height = '34px'; if (t.scrollHeight > 36) t.style.height = t.scrollHeight + 2 + 'px'; };
export async function quotePage(id, qs) {
  const p = new URLSearchParams(qs || ''); let rec = {}, d;
  if (id === 'new') { d = DEFAULTS[p.get('kind') === 'import' ? 'import' : 'export'](); if (p.get('copy')) { d = { ...(await api('records/' + p.get('copy'))).data, ref: '', date: iso(new Date()) }; } }
  else { rec = await api('records/' + id); d = { ...rec.data, ref: rec.ref }; }
  const k = keeper('quote', rec, () => ({ title: d.customer || d.subject, ref: k && k.copying ? '' : d.ref, data: d })), table = h('table.edit.q'), pv = h('div'), form = h('div');
  const show = debounce(() => $(pv, preview(quoteHtml(d))), 120), touch = () => { k.touch(); show(); };
  const ta = (o, key, label) => { const t = h('textarea', { value: o[key] || '', rows: 1, 'aria-label': label, oninput: e => { o[key] = e.target.value.replace(/\n/g, ' '); grow(t); touch(); } }); return t; };
  const draw = () => {
    $(table, h('thead', h('tr', h('th', 'Charge'), d.columns.map((c, i) => h('th', { class: c.color + (c.show ? '' : ' off') }, h('input', { value: c.name, 'aria-label': 'Column name', style: 'font-weight:600', oninput: e => { c.name = e.target.value; touch(); } }), h('div.row', { style: 'gap:0;flex-wrap:nowrap' }, btn('', () => { c.show = !c.show; draw(); touch(); }, { icon: 'eye', class: 'flat tiny', title: c.show ? 'Hide column' : 'Show column' }), btn(c.color === 'blue' ? 'Blue' : 'Green', () => { c.color = c.color === 'blue' ? 'green' : 'blue'; draw(); touch(); }, { class: 'flat tiny', title: 'Switch colour' }), btn('', () => { d.columns.splice(i, 1); d.rows.forEach(r => r.cells.splice(i, 1)); draw(); touch(); }, { icon: 'x', class: 'flat tiny', title: 'Delete column' })))), h('th'))),
      h('tbody', d.rows.map((r, i) => h('tr', { class: (r.show ? '' : 'off ') + (r.color === 'blue' ? 'blue' : '') }, h('td', { style: 'min-width:190px' }, ta(r, 'name', 'Charge name')), d.columns.map((c, ci) => h('td', { class: c.show ? '' : 'off' }, ta(r.cells, ci, `${r.name}, ${c.name}`))), h('td', { style: 'white-space:nowrap;min-width:0' }, btn('', () => { r.show = !r.show; draw(); touch(); }, { icon: 'eye', class: 'flat tiny', title: r.show ? 'Hide row' : 'Show row' }), btn(r.color === 'blue' ? 'Blue' : 'Black', () => { r.color = r.color === 'blue' ? 'black' : 'blue'; draw(); touch(); }, { class: 'flat tiny', title: 'Switch text colour' }), btn('', () => { d.rows.splice(i, 1); draw(); touch(); }, { icon: 'x', class: 'flat tiny', title: 'Delete row' }))))));
    requestAnimationFrame(() => table.querySelectorAll('textarea').forEach(grow));
  };
  const drawForm = () => $(form, h('div.in.grid', field('Customer', d, 'customer', { on: touch }), field('Attention', d, 'attention', { on: touch }), field('Date', d, 'date', { type: 'date', on: touch }), field('Validity', d, 'validity', { on: touch }), field('Subject', d, 'subject', { on: touch }), field('Opening line', d, 'note', { on: touch }), field('Closing line', d, 'footer', { on: touch })));
  const put = v => { d = v.data; drawForm(); draw(); show(); }; drawForm(); draw(); show(); k.offer(put);
  const name = () => (d.ref || 'Quotation').replace(/\//g, '-') + (d.customer ? ' ' + d.customer : '');
  // Sending a quotation without a number would leave no trace of it, so save first.
  const ready = async () => { if (!k.rec.id || k.touched) { const r = await k.save(); if (!r) return false; d.ref = r.ref; } return true; };
  const start = async () => {
    if (!await ready()) return;
    const imp = d.kind === 'import', cols = d.columns.map((c, i) => [i, c]).filter(([, c]) => c.show), v = { dept: imp ? 'sea_import' : 'sea_export', col: String(cols.length ? cols[0][0] : 0), boxes: 1 }, out = h('div');
    const see = () => { const c = quoteCharges(d, +v.col, Math.max(1, v.boxes || 1)); $(out, h('p.small.muted', { style: 'margin-bottom:6px' }, 'These charges go on the shipment. Lines without an amount are filled in there.'), h('div.scroll', { style: 'max-height:240px;overflow:auto' }, h('table', c.map(x => h('tr', h('td', { style: 'padding:3px 8px' }, x.description), h('td.num', { style: 'padding:3px 8px' }, x.usd ? 'USD ' + x.usd : x.amount ? x.amount.toLocaleString('en-IN') : 'to fill in')))))); };
    see();
    if (!await dialog('Make a shipment from ' + d.ref, close => ({ body: h('div.stack', h('div.grid', field('Department', v, 'dept', { options: Object.fromEntries(Object.entries(DEPTS).filter(([k]) => k.endsWith(imp ? 'import' : 'export'))) }), cols.length > 1 && field('Which rates did they accept?', v, 'col', { options: Object.fromEntries(cols.map(([i, c]) => [i, c.name])), on: see }), field('Containers', v, 'boxes', { number: true, on: see })), out), foot: [btn('Cancel', () => close()), btn('Continue to the shipment', () => close(true), { class: 'main' })] }), { big: true })) return;
    const { parties } = await api('parties'), p = parties.find(x => x.name.toUpperCase() === (d.customer || '').trim().toUpperCase()), port = /tuti/i.test((d.columns[+v.col] || {}).name) ? 'TUTICORIN' : /chennai/i.test((d.columns[+v.col] || {}).name) ? 'CHENNAI' : '';
    sessionStorage.setItem('copyjob', JSON.stringify({ [imp ? 'consignee' : 'shipper']: p ? p.address : d.customer || '', ...(port ? { [imp ? 'port_of_discharge' : 'port_of_loading']: port } : {}), billing_charges: quoteCharges(d, +v.col, Math.max(1, v.boxes || 1)), quote: k.rec.id }));
    go('new/' + v.dept);
  };
  const mail = async () => { if (await ready()) await mailDialog({ title: 'Send the quotation', party: (d.customer || '').trim(), subject: `${d.subject}, ${d.ref}`, text: letter(['Please find our quotation below.'], app.user.name, app.mail_sign), html: t => { const [top, ...end] = t.split(/\n\n(?=Regards)/), p = x => `<p style="font-family:Calibri,Arial,sans-serif;font-size:15px">${esc(x).replace(/\n/g, '<br>')}</p>`; return `<html><body>${top.split('\n\n').map(p).join('')}${quoteHtml(d)}<br>${end.map(p).join('')}</body></html>`; } }); };
  return {
    title: d.ref || (d.kind === 'import' ? 'New import quotation' : 'New export quotation'), search: false,
    tools: [btn('Make a shipment', start, { icon: 'plus' }), btn('Send with Outlook', mail, { icon: 'mail' }), menu('', [['Copy for email', 'copy', () => { copy(quoteText(d), quoteHtml(d)); if (!k.rec.id) toast('This quotation has no number yet. Save it to get one.'); }], ['Copy as plain text', 'copy', () => copy(quoteText(d))], ['Download Excel', 'down', async () => { if (await ready()) download(await api('export/quote', { ...d, date: plainDay(d.date) }), name() + '.xlsx'); }], ['Print or save as PDF', 'print', async () => { if (await ready()) { $(pv, preview(quoteHtml(d))); print(); } }], rec.id && ['Start a new one from this', 'copy', () => go('quote/new?copy=' + rec.id)]], { icon: 'more', title: 'More' }), btn('Save', k.save, { class: 'main' })],
    body: [h('section.card.noprint', h('header', h('h2', 'Details')), form), h('section.card.noprint', h('header', h('h2', 'Rates'), btn('Add row', () => { d.rows.push({ name: '', color: 'black', show: true, cells: d.columns.map(() => '') }); draw(); touch(); }, { icon: 'plus', class: 'tiny' }), btn('Add column', () => { d.columns.push({ name: 'New column', color: 'green', show: true }); d.rows.forEach(r => r.cells.push('')); draw(); touch(); }, { icon: 'plus', class: 'tiny' })), h('div.in.scroll', table)), h('h2.noprint', 'How it will look'), pv],
    dirty: () => k.touched, close: k.stop, onEvent: k.event,
  };
}
