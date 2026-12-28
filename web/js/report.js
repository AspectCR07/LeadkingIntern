import { h, $, btn, icon, api, app, toast, menu, field, debounce, copy, download, esc, iso, plainDay, first, num } from './core.js';
import { keeper, preview } from './quotes.js';

const R = (k1, v1 = '', k2 = '', v2 = '', blue2 = false) => ({ k1, v1, blue1: false, k2, v2, blue2, show: true });
const blank = j => {
  const c = (j && j.containers) || [], vol = c.reduce((s, x) => s + num(x.cbm), 0), sb = j ? j.sb_no_date.replace(/\s*DT\.?\s*/i, ' / ') : '';
  return { greeting: 'Dear Sir,', sub_greeting: 'Humble Greetings!', intro: 'Please find the stuffing report given below for your kind reference.', title: 'STUFFING REPORT WITH TENTATIVE VESSEL SCHEDULE', remarks: '', rows: [
    R('STUFFING', plainDay(iso(new Date()))), R('SHIPPER', j ? first(j.shipper) : '', 'FEEDER VESSEL', j ? j.vessel_voyage : ''), R('A/C', 'LEADKING', 'ETD ' + (j && first(j.port_of_loading).split('/')[0].trim() || 'KATTUPALLI'), j ? plainDay(j.etd) : ''),
    R('SHIPPING BILL NO', sb, 'ETA TRANSHIPMENT PORT'), R('PACKAGES', j ? j.total_pkgs : '', 'EGM NO & DATE'), R('GROSS WEIGHT', j ? j.gross_weight : '', 'MOTHER VESSEL', '', true),
    R('CONTAINER NO.', c.map(x => x.container_no + (x.size ? '/' + x.size : '')).join(', '), 'ETD', '', true), R('SEAL NO.', c.map(x => x.seal_no).filter(Boolean).join(', '), 'ETA ' + (j && (j.final_destination || j.port_of_discharge) || 'DESTINATION'), j ? plainDay(j.eta) : '', true), R('VOLUME', vol ? vol.toFixed(3) + ' CBM' : j && j.cbm || '')] };
};
function html(d) {
  const td = 'border:1px solid #64748b;padding:6px 10px;font-size:13px;', head = td + 'background:#fbe3e3;color:#c12026;text-align:center;font-weight:bold', rows = d.rows.filter(r => r.show);
  const pair = (k, v, blue) => { const s = td + `color:${blue ? '#1B4E8C' : '#000'};`; return k && !v ? `<td colspan="2" style="${s}"><b>${esc(k)}</b></td>` : `<td style="${s}"><b>${esc(k)}</b></td><td style="${s}">${esc(v)}</td>`; };
  return `<div style="font-family:Segoe UI,Arial,sans-serif;color:#000;font-size:14px"><p style="margin:0 0 8px">${esc(d.greeting)}</p><p style="margin:0 0 8px">${esc(d.sub_greeting)}</p><p style="margin:0 0 12px">${esc(d.intro)}</p><table cellspacing="0" cellpadding="0" style="border-collapse:collapse;border:2px solid #c12026"><tr><th colspan="5" style="${td}background:#c12026;color:#fff;font-size:15px">${esc(d.title)}</th></tr><tr><th colspan="2" style="${head}">SHIPMENT DETAILS</th><th colspan="2" style="${head}">TENTATIVE VESSEL SCHEDULE</th><th style="${head}">REMARKS</th></tr>`
    + rows.map((r, i) => `<tr>${pair(r.k1, r.v1, r.blue1)}${pair(r.k2, r.v2, r.blue2)}${i ? '' : `<td rowspan="${rows.length}" style="${td}vertical-align:top;min-width:120px">${esc(d.remarks).replace(/\n/g, '<br>')}</td>`}</tr>`).join('') + '</table></div>';
}
const text = d => [d.greeting, d.sub_greeting, '', d.intro, '', d.title, '', 'SHIPMENT DETAILS', ...d.rows.filter(r => r.show && r.k1).map(r => `  ${r.k1}: ${r.v1}`), '', 'TENTATIVE VESSEL SCHEDULE', ...d.rows.filter(r => r.show && r.k2).map(r => `  ${r.k2}: ${r.v2}`), d.remarks && '\nREMARKS: ' + d.remarks].filter(x => x !== undefined && x !== false).join('\n');

export async function reportPage(id, qs) {
  const p = new URLSearchParams(qs || ''); let rec = {}, d, job = null;
  if (id !== 'new') { rec = await api('records/' + id); d = rec.data; } else if (p.get('copy')) d = (await api('records/' + p.get('copy'))).data; else { job = p.get('job') ? await api('jobs/' + p.get('job')) : null; d = blank(job); }
  const jobId = rec.job_id || (job && job.id) || null, val = k => (d.rows.find(r => r.k1 === k) || {}).v1;
  const title = () => ['Stuffing', val('SHIPPER'), (val('CONTAINER NO.') || '').split('/')[0]].filter(Boolean).join(' ');
  const k = keeper('report', rec, () => ({ title: title(), job_id: jobId, data: d })), pv = h('div'), form = h('div'), table = h('table.edit');
  const show = debounce(() => $(pv, preview(html(d))), 120), touch = () => { k.touch(); show(); };
  const inp = (r, key, label, blue) => h('input', { class: blue && r[blue] ? 'blue' : '', style: blue && r[blue] ? 'color:var(--primary)' : '', value: r[key], 'aria-label': label, oninput: e => { r[key] = e.target.value; touch(); } });
  const tint = (r, key) => btn(r[key] ? 'Blue' : 'Black', () => { r[key] = !r[key]; draw(); touch(); }, { class: 'flat tiny', title: 'Switch text colour' });
  const draw = () => $(table, h('thead', h('tr', ['Shipment detail', 'Value', '', 'Vessel schedule', 'Value', '', ''].map(t => h('th', t)))), h('tbody', d.rows.map((r, i) => h('tr', { style: r.show ? '' : 'opacity:.45' }, h('td', inp(r, 'k1', 'Shipment label', 'blue1')), h('td', inp(r, 'v1', r.k1 || 'Value', 'blue1')), h('td', tint(r, 'blue1')), h('td', inp(r, 'k2', 'Vessel label', 'blue2')), h('td', inp(r, 'v2', r.k2 || 'Value', 'blue2')), h('td', tint(r, 'blue2')), h('td', { style: 'white-space:nowrap' }, btn('', () => { r.show = !r.show; draw(); touch(); }, { icon: 'eye', class: 'flat tiny', title: r.show ? 'Hide row' : 'Show row' }), btn('', () => { d.rows.splice(i, 1); draw(); touch(); }, { icon: 'x', class: 'flat tiny', title: 'Delete row' }))))));
  const drawForm = () => $(form, h('div.in.stack', h('div.grid', field('Greeting', d, 'greeting', { on: touch }), field('Second line', d, 'sub_greeting', { on: touch }), field('Opening line', d, 'intro', { on: touch }), field('Title', d, 'title', { on: touch })), field('Remarks', d, 'remarks', { rows: 2, on: touch })));
  drawForm(); draw(); show(); k.offer(v => { d = v.data; drawForm(); draw(); show(); }); if (job) k.touched = true;
  return {
    title: rec.id ? rec.title : 'New stuffing report', search: false, dirty: () => k.touched, close: k.stop, onEvent: k.event,
    tools: [jobId && h('a.btn', { href: '#/job/' + jobId }, 'Open shipment'), btn('Copy for email', () => copy(text(d), html(d)), { icon: 'copy' }), menu('', [['Copy as plain text', 'copy', () => copy(text(d))], ['Download Excel', 'down', async () => download(await api('export/report', d), title() + '.xlsx')], ['Print or save as PDF', 'print', () => print()]], { icon: 'more', title: 'More' }), btn('Save', k.save, { class: 'main' })],
    body: [h('section.card.noprint', h('header', h('h2', 'Message')), form), h('section.card.noprint', h('header', h('h2', 'Details'), btn('Add row', () => { d.rows.push(R('')); draw(); touch(); }, { icon: 'plus', class: 'tiny' })), h('div.in.scroll', table)), h('h2.noprint', 'How it will look'), pv],
  };
}
