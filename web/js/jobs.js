import { h, $, btn, icon, api, app, toast, fail, dialog, confirmBox, menu, DEPTS, FILE_KINDS, debounce, go, field, rowsEditor, ago, first, num, money, size, showDay, draft, pickFile, iso, ApiError } from './core.js';
import { hsDialog } from './hscodes.js';
import { dueState } from './logic.js';
import { handler, deadlineCard, paperCard, billPart, billFields, billStart, billTo, deadlineFields, person } from './care.js';
import { trackCard } from './journeys.js';
import { mailStatus, mailPapers } from './mail.js';

const q = s => Object.fromEntries(new URLSearchParams(s || ''));
const deptTag = t => h('span.dept', { style: `color:var(--${t})` }, DEPTS[t]);
const LAST = 'Job Closed';

// ---- lists ----
export async function jobList(type, qs) {
  type = type || Object.keys(DEPTS)[0];
  const f = { status: 'Active', q: '', next: q(qs).next || '', look: localStorage.getItem('joblook') || 'list', limit: 100 }, body = h('div.stack');
  const list = h('div');
  const load = async () => {
    const p = new URLSearchParams({ type, limit: f.next || f.look === 'board' ? 1000 : f.limit, q: f.q });
    if (f.status === 'Archived') p.set('archived', 1); else if (f.status === 'Delayed') { p.set('flagged', 1); p.set('status', 'Active'); } else p.set('status', f.status);
    const r = await api('jobs?' + p), jobs = f.next ? r.jobs.filter(j => j.next === f.next || !j.next && f.next === LAST) : r.jobs;
    if (!jobs.length) return $(list, h('div.card', h('div.empty', h('p', f.q ? `No ${f.status.toLowerCase()} shipment matches “${f.q}”.` : f.next ? 'No shipment is waiting at this step any more.' : `No ${f.status.toLowerCase()} ${DEPTS[type].toLowerCase()} shipments.`), f.status === 'Active' && !f.q && !f.next ? h('a.btn.main', { href: '#/new/' + type }, icon('plus'), 'New shipment') : null)));
    if (f.look === 'board') {
      const cols = {}; app.steps[type].forEach(s => { cols[s] = []; }); jobs.forEach(j => (cols[j.next || LAST] = cols[j.next || LAST] || []).push(j));
      return $(list, h('div.board', Object.entries(cols).filter(([, v]) => v.length).map(([s, v]) => h('div', h('div.row', h('h3.grow', s), h('span.muted', v.length)), v.map(j => h('a', { href: '#/job/' + j.id }, h('div.row', h('b.grow', j.job_no), j.is_flagged && h('span.tag.red', 'Delayed')), h('div.small.clip', j.shipper), h('div.small.muted.clip', j.final_destination || j.port_of_discharge)))))));
    }
    const imp = type.endsWith('import');
    $(list, h('div.card.scroll', h('table.list', h('thead', h('tr', ['Job number', imp ? 'Consignee' : 'Shipper', 'Going to', type.startsWith('air') ? 'Flight' : 'Vessel', imp ? 'ETA' : 'ETD', 'Next step', 'Updated'].map(t => h('th', t)))),
      h('tbody', jobs.map(j => h('tr', { onclick: e => { if (!e.target.closest('a')) go('job/' + j.id); } },
        h('td', h('a', { href: '#/job/' + j.id, style: 'font-weight:600;text-decoration:none' }, j.job_no), h('div.small.muted', [j.file_ref_no, person(j.assigned) && person(j.assigned).name].filter(Boolean).join(', ')), j.is_flagged && h('span.tag.red', { title: j.flag_remarks }, 'Delayed')),
        h('td', imp ? j.consignee : j.shipper, h('div.small.muted', imp ? j.shipper : j.consignee)), h('td', j.final_destination || j.port_of_discharge), h('td', j.vessel_voyage, h('div.small.muted', j.carrier)), h('td', { style: 'white-space:nowrap' }, showDay(imp ? j.eta : j.etd)),
        h('td', h('div', j.next || 'All done'), h('div.row.small.muted', h('div.meter', h('i', { style: `width:${j.done / Math.max(1, j.steps) * 100}%` })), `${j.done} of ${j.steps}`)), h('td.small.muted', { style: 'white-space:nowrap' }, ago(j.updated_at), h('div', j.updated_by))))))),
      r.total > r.jobs.length ? h('div.row', { style: 'justify-content:center;margin-top:12px' }, btn(`Show more (${r.total - r.jobs.length} left)`, () => { f.limit += 200; return load(); })) : null);
  };
  const again = debounce(() => load().catch(fail), 220), tabs = h('div.tabs', { role: 'group', 'aria-label': 'Which shipments' }), looks = h('div.tabs');
  const drawTabs = () => {
    $(tabs, ['Active', 'Delayed', 'Closed', 'Archived'].map(s => h('button', { type: 'button', class: f.status === s ? 'on' : '', 'aria-pressed': String(f.status === s), onclick: () => { f.status = s; drawTabs(); again(); } }, s)));
    $(looks, [['list', 'List'], ['board', 'By step']].map(([k, t]) => h('button', { type: 'button', class: f.look === k ? 'on' : '', onclick: () => { f.look = k; localStorage.setItem('joblook', k); drawTabs(); again(); } }, t)));
  };
  drawTabs(); await load();
  $(body, h('div.row', tabs, looks, h('input', { type: 'search', style: 'max-width:280px', placeholder: 'Filter this list', 'aria-label': 'Filter this list', oninput: e => { f.q = e.target.value; again(); } }), f.next && h('span.tag.yellow', 'Waiting at: ' + f.next, h('a', { href: '#/jobs/' + type, 'aria-label': 'Show all' }, 'Show all'))), list);
  return { title: DEPTS[type], body, tools: h('a.btn.main', { href: '#/new/' + type }, icon('plus'), 'New shipment'), onEvent: e => { if (['job', 'resync'].includes(e.t)) again(); } };
}

// ---- my work ----
export async function minePage() {
  const f = { who: String(app.user.id) }, body = h('div.stack'), list = h('div');
  const load = async () => {
    const { jobs } = await api('jobs?status=Active&limit=1000&assigned=' + f.who), near = j => j.deadlines.map(d => ({ ...d, s: dueState(d.due) })).filter(d => d.s).sort((a, b) => a.due.localeCompare(b.due))[0];
    const rows = jobs.map(j => [j, near(j)]).sort(([a, x], [b, y]) => (x ? x.due : '9') .localeCompare(y ? y.due : '9') || b.is_flagged - a.is_flagged || a.updated_at.localeCompare(b.updated_at));
    $(list, rows.length ? h('div.card.scroll', h('table.list', h('thead', h('tr', ['Shipment', 'Next step', 'Nearest deadline', 'Papers missing', 'Updated'].map(t => h('th', t)))), h('tbody', rows.map(([j, d]) => h('tr', { onclick: e => { if (!e.target.closest('a')) go('job/' + j.id); } },
      h('td', h('a', { href: '#/job/' + j.id, style: 'font-weight:600;text-decoration:none' }, j.job_no), ' ', deptTag(j.type), h('div.small.muted', (j.type.endsWith('import') ? j.consignee : j.shipper) || ''), j.is_flagged && h('span.tag.red', 'Delayed')), h('td', j.next || 'All done'), h('td', d ? [h('div', d.name), h('span.tag', { class: d.s.tone }, d.s.text)] : h('span.muted', 'None set')), h('td', j.missing.length ? h('span', { title: j.missing.join(', ') }, j.missing.length === 1 ? j.missing[0] : j.missing.length + ' papers') : h('span.muted', 'None')), h('td.small.muted', { style: 'white-space:nowrap' }, ago(j.updated_at)))))))
      : h('div.card', h('div.empty', f.who ? 'No open shipment here. On a shipment, choose a name under “Handled by”.' : 'Every open shipment has somebody.')));
  };
  await load(); const again = debounce(() => load().catch(fail), 250);
  $(body, h('div.row', h('label.row', h('span.muted', 'Shipments of'), h('select', { style: 'width:auto', value: f.who, onchange: e => { f.who = e.target.value; again(); } }, app.staff.map(u => h('option', { value: String(u.id) }, u.id === app.user.id ? `${u.name} (me)` : u.name)), h('option', { value: '' }, 'Nobody yet')))), list);
  return { title: 'My work', body, onEvent: e => { if (['job', 'resync'].includes(e.t)) again(); } };
}

// ---- one shipment ----
const facts = pairs => { const p = pairs.filter(([, v]) => v); return p.length ? h('dl.facts', p.map(([k, v]) => h('div', h('dt', k), h('dd.pre', v)))) : h('p.muted', 'Nothing entered yet.'); };
const card = (title, tools, ...inner) => h('section.card', h('header', h('h2', title), tools), ...inner);

export function totals(charges) {
  let taxable = 0, half = 0; const r2 = x => Math.round((x + 1e-9) * 100) / 100;
  for (const c of charges) { const a = r2(num(c.amount)); taxable += a; half += r2(a * num(c.gst) / 200); }
  taxable = r2(taxable); half = r2(half); const grand = r2(taxable + 2 * half), tds = r2(taxable * app.tds_percent / 100);
  return { taxable, half, grand, tds, payable: r2(grand - tds) };
}
const totalsTable = c => { const t = totals(c); return h('table', { style: 'width:auto;margin-left:auto' }, [['Taxable value', t.taxable], ['CGST', t.half], ['SGST', t.half], ['Total with GST', t.grand], [`TDS at ${app.tds_percent}%`, -t.tds], ['Payable', t.payable]].map(([k, v], i) => h('tr', { style: i === 5 ? 'font-weight:600' : '' }, h('td', { style: 'padding:3px 10px;border:0' }, k), h('td.num', { style: 'padding:3px 10px;border:0' }, money(v))))); };

function routeLine(j, extra) {
  const now = j.steps.find(s => s.status === 'Pending');
  return h('section.card.route', { style: `--tone:var(--${j.type})` },
    h('div.ends', h('div', j.port_of_loading || 'Origin not entered', h('small', j.etd ? 'Leaves ' + showDay(j.etd) : 'Leaving date not entered')), h('div', j.final_destination || j.port_of_discharge || 'Destination not entered', h('small', j.eta ? 'Arrives ' + showDay(j.eta) : 'Arrival date not entered'))),
    h('div.line', j.steps.map(s => h('div.stop', { class: s === now ? 'now' : s.status === 'Completed' ? 'done' : s.status === 'N/A' ? 'na' : '', title: s.name }, h('b')))),
    h('div.row', h('div.grow', now ? ['Next: ', h('b', now.name)] : h('b', 'Closed' + (j.closing_bill_no ? ', bill ' + j.closing_bill_no : ''))), extra));
}

async function closing(j) {
  const v = billStart(j, totals(j.billing_charges));
  return dialog('Close this job', close => ({ body: [h('p.muted', j.billing_charges.length ? 'The amounts come from the billing charges. Change them if the bill differs.' : 'This job has no billing charges, so enter the amounts from the bill.'), ...billFields(v)], foot: [btn('Cancel', () => close()), btn('Close job', () => { if (!String(v.bill_no || '').trim()) throw new Error('Enter the bill number.'); close(v); }, { class: 'main' })] }));
}

/** The notice is also an invoice, so its date, heading and kind of GST are confirmed first. */
function makeNotice(j, make) {
  if (!j.billing_charges.length) return dialog('Add your charges first', close => ({ body: [
    h('p', 'The notice is also your invoice, so it lists what ', h('b', 'you charge the customer'), ': freight, handling, documentation and so on.'),
    h('p.muted', 'The item lines under Goods are what the customer is shipping. They are not used here.'),
  ], foot: [btn('Cancel', () => close()), btn('Add charges', () => { close(); sessionStorage.setItem('tobilling', '1'); go(`job/${j.id}/edit`); }, { class: 'main' })] }));
  const sum = totals(j.billing_charges).grand, bill = num(j.closing_bill_amount);
  const v = { heading: `CARGO ${j.type.endsWith('export') ? 'DEPARTURE' : 'ARRIVAL'} NOTICE CUM INVOICE`, date: j.bill_date || iso(new Date()), tax: 'igst' };
  return dialog('Notice cum invoice', close => ({ body: [
    h('p', 'To: ', h('b', billTo(j) || 'nobody entered yet')), field('Heading', v, 'heading'),
    h('div.grid', field('Date', v, 'date', { type: 'date' }), field('GST shown as', v, 'tax', { options: { igst: 'IGST', split: 'CGST and SGST' } })),
    h('p.small.muted', 'The charges and GST rates come from Billing on this shipment.' + (app.gstin ? '' : ' Our GST number is missing: an administrator enters it under Administration, Settings.')),
    bill && Math.abs(bill - sum) > 1 ? h('div.bar', `The charges come to Rs. ${money(sum)} with GST, but the bill entered is Rs. ${money(bill)}. The notice uses the charges.`) : null,
  ], foot: [btn('Cancel', () => close()), btn('Make it', async () => { await make(v); close(true); }, { class: 'main' })] }));
}

export async function jobPage(id) {
  id = +id; let j = await api('jobs/' + id), busy = h('div');
  const body = h('div.stack', { style: 'gap:18px' });
  const step = async (s, status) => {
    let c; if (s.name === LAST && status === 'Completed' && !(c = await closing(j))) return;
    if (s.name === LAST && status === 'Pending' && !await confirmBox('Reopen this job?', 'The bill and its payments stay as they are.', 'Reopen')) return;
    j = await api(`jobs/${id}/steps/${s.id}`, { status, closing: c }); draw();
  };
  const put = async (what, data) => { j = await api(`jobs/${id}/${what}`, data); draw(); };
  const make = async (kinds, notice) => { j = await api(`jobs/${id}/generate`, { kinds, notice }); draw(); toast(kinds.length > 1 ? 'Documents ready under Files.' : FILE_KINDS[kinds[0]] + ' ready under Files.'); };
  const addFile = async (file, kind) => { if (!file) return; const f = new FormData(); f.append('kind', kind || (/check/i.test(file.name) ? 'checklist' : 'other')); f.append('file', file); j = await api(`jobs/${id}/files`, f); draw(); toast('File added.'); };
  const who = () => { const p = app.people.filter(p => p.name !== app.user.name && p.editing.includes(id)).map(p => p.name); $(busy, p.length ? h('div.bar', { style: 'border:1px solid var(--signal);border-radius:8px' }, p.join(' and ') + (p.length > 1 ? ' are' : ' is') + ' editing this shipment right now.') : null); };
  const draw = () => {
    const air = j.type.startsWith('air'), now = j.steps.find(s => s.status === 'Pending');
    who();
    $(body, busy, j.archived ? h('div.bar', h('div.grow', 'This shipment is in the archive.'), btn('Restore it', async () => { await api(`jobs/${id}/restore`, {}); app.reload(); })) : null,
      j.is_flagged && h('div.bar.bad', { style: 'border-radius:8px' }, icon('flag'), h('div.grow', 'Delayed: ' + (j.flag_remarks || 'no reason given'))),
      routeLine(j, handler(j, put)),
      h('div.split', h('div.stack', { style: 'gap:18px' },
        card('Steps', h('span.muted.small', `${j.steps.filter(s => s.status === 'Completed').length} of ${j.steps.filter(s => s.status !== 'N/A').length} done`), h('div.in.steps', j.steps.map(s => h('div.step', { class: s === now ? 'now' : s.status === 'Completed' ? 'done' : s.status === 'N/A' ? 'na' : '' },
          h('button.tick', { type: 'button', 'aria-label': (s.status === 'Completed' ? 'Reopen ' : 'Complete ') + s.name, 'aria-pressed': String(s.status === 'Completed'), onclick: () => step(s, s.status === 'Completed' ? 'Pending' : 'Completed').catch(fail) }, icon('check')),
          h('div.grow', h('div', s.name), s.at && h('div.small.muted', `${s.by}, ${ago(s.at)}`)),
          s.name !== LAST && s.status !== 'Completed' && btn(s.status === 'N/A' ? 'Needed' : 'Not needed', () => step(s, s.status === 'N/A' ? 'Pending' : 'N/A'), { class: 'tiny flat' }))))),
        card('Shipment', null, h('div.in', facts([['Reference', j.file_ref_no], [j.type.endsWith('import') ? 'Bill of entry' : 'Shipping bill', j.sb_no_date], ['Invoice', j.invoice_no_date], ['Buyer’s order', j.buyer_order_no_date], ['Booking', j.booking_ref], ...(air ? [['MAWB', j.mawb_no_date], ['HAWB', j.hawb_no_date]] : [['MBL', j.mbl_no], ['HBL', j.hbl_no]]), [air ? 'Flight' : 'Vessel and voyage', j.vessel_voyage], [air ? 'Airline' : 'Shipping line', j.carrier], ['Port of discharge', j.port_of_discharge], ['Packages', j.total_pkgs], ['Gross weight', j.gross_weight], ['Net weight', j.net_weight], ['Chargeable weight', j.chargeable_weight], ['CBM', j.cbm], ['Freight', j.payment_mode], ['HS codes', j.hs_code], ['Marks and numbers', j.marks_nos], ['Exchange rate', j.exchange_rate], ['Remarks', j.remarks]]))),
        card('Parties', null, h('div.in', facts([['Shipper', j.shipper], ['Consignee', j.consignee], ['Notify', j.notify], ['Also notify', j.also_notify], ['Customs broker', j.cha], ['Forwarding agent', j.forwarding_agent], ['Buyer', j.buyer_if_other]]))),
        (j.containers.length || !air) && card('Containers', null, j.containers.length ? h('div.scroll', h('table', h('thead', h('tr', ['Container', 'Size', 'Seal', 'Packages', 'Net kg', 'Gross kg', 'CBM'].map((t, i) => h('th', { class: i > 3 ? 'num' : '' }, t)))), h('tbody', j.containers.map(c => h('tr', h('td', h('b', c.container_no), checkBox(c.container_no) && h('div.small', { style: 'color:var(--red)' }, checkBox(c.container_no))), h('td', c.size), h('td', c.seal_no), h('td', c.pkgs), ...['net_wt', 'gross_wt', 'cbm'].map(k => h('td.num', c[k] || ''))))))) : h('div.in.muted', 'No containers entered.')),
        card('Goods', null, h('div.in', h('p.pre', j.cargo_desc || 'No description entered.')), j.cargo_items.length ? h('details', { style: 'padding:0 16px 12px' }, h('summary', { style: 'cursor:pointer' }, `${j.cargo_items.length} item lines`), h('div.scroll', h('table', h('thead', h('tr', ['Description', 'HS code', 'Quantity', 'Rate', 'Amount'].map((t, i) => h('th', { class: i > 1 ? 'num' : '' }, t)))), h('tbody', j.cargo_items.map(c => h('tr', h('td', c.description), h('td', c.hs_code), h('td.num', `${c.qty} ${c.unit}`), h('td.num', c.rate || ''), h('td.num', c.rate ? money(c.qty * c.rate) : ''))))))) : null),
        card('Billing', null, j.billing_charges.length ? h('div.in.stack', h('div.scroll', h('table', h('thead', h('tr', h('th', 'Charge'), h('th.num', 'GST'), h('th.num', 'Amount'), h('th.num', 'With GST'))), h('tbody', j.billing_charges.map(c => h('tr', h('td', c.description), h('td.num', c.gst + '%'), h('td.num', money(c.amount)), h('td.num', money(c.amount * (1 + c.gst / 100)))))))), totalsTable(j.billing_charges)) : h('div.in.muted', 'No charges entered.'), billPart(j, put, totals(j.billing_charges)))),
      h('div.stack', { style: 'gap:18px' },
        deadlineCard(j, put), trackCard(j), paperCard(j, put, addFile, () => mailPapers(j)),
        h('section.card.files', { ondragover: e => { e.preventDefault(); e.currentTarget.style.borderColor = 'var(--primary)'; }, ondragleave: e => { e.currentTarget.style.borderColor = ''; }, ondrop: async e => { e.preventDefault(); e.currentTarget.style.borderColor = ''; for (const f of e.dataTransfer.files) await addFile(f).catch(fail); } },
          h('header', h('h2', 'Files'), btn('Add', async () => addFile(await pickFile('')), { icon: 'up', class: 'tiny' })),
          j.files.length ? j.files.map(f => h('div.item', icon('file'), h('div.grow', h('a', { href: '/api/files/' + f.id, target: /\.(pdf|png|jpe?g)$/i.test(f.name) ? '_blank' : null }, f.name), h('div.small.muted', `${FILE_KINDS[f.kind] || 'File'}, ${size(f.size)}, ${f.by}, ${ago(f.at)}`), f.job_rev && f.job_rev < j.rev ? h('div.row', h('span.tag.yellow', 'Older than the shipment'), btn('Remake', () => f.kind === 'notice' ? makeNotice(j, v => make(['notice'], v)) : make([f.kind]), { class: 'tiny' })) : null),
            btn('', async () => { if (await confirmBox('Delete this file?', f.name + ' will be removed for everyone.', 'Delete', true)) { await api('files/' + f.id, {}, 'DELETE'); j = await api('jobs/' + id); draw(); } }, { icon: 'trash', class: 'flat tiny', title: 'Delete ' + f.name }))) : h('div.empty', 'Make a document, or drop files here.')),
        j.records.length ? card('Linked work', null, j.records.map(r => h('div.item', icon(r.kind === 'plan' ? 'cube' : r.kind), h('div.grow', h('a', { href: `#/${r.kind}/${r.id}` }, r.ref || r.title), h('div.small.muted', ago(r.updated_at)))))) : null,
        card('History', null, j.logs.slice(0, 40).map(l => h('div.item.small', h('div.grow', h('b', l.user), h('div.muted', l.message)), h('span.muted', { style: 'white-space:nowrap' }, ago(l.at))))))));
    $(title, h('a.btn.flat', { href: '#/jobs/' + j.type, title: 'Back to ' + DEPTS[j.type] }, icon('back')), h('h1', j.job_no), deptTag(j.type), j.status === 'Closed' && h('span.tag.green', 'Closed'));
    $(tools, btn('Tell the customer', () => mailStatus(j), { icon: 'mail' }), menu('Make documents', [[air ? 'AWB instruction' : 'BL instruction', 'file', () => make([air ? 'awb' : 'bl'])], ['Billing sheet', 'file', () => make(['billing'])], [(j.type.endsWith('export') ? 'Departure' : 'Arrival') + ' notice cum invoice', 'file', () => makeNotice(j, v => make(['notice'], v))], ['Invoice', 'file', () => make(['invoice'])], ['Packing list', 'file', () => make(['packing'])], ['All four', 'copy', () => make([air ? 'awb' : 'bl', 'billing', 'invoice', 'packing'])]], { icon: 'file' }),
      menu('', [['Stuffing report', 'report', () => go('report/new?job=' + id)], ['Container loading plan', 'cube', () => go('plan/new?job=' + id)], [j.is_flagged ? 'Clear the delay' : 'Mark as delayed', 'flag', flag], ['Copy to a new job', 'copy', () => { sessionStorage.setItem('copyjob', JSON.stringify(j)); go('new/' + j.type); }], [j.archived ? 'Restore from archive' : 'Archive', 'trash', async () => { if (j.archived || await confirmBox('Archive this shipment?', 'It leaves the lists but nothing is deleted. You can restore it from the Archived tab.', 'Archive')) { await api(`jobs/${id}/${j.archived ? 'restore' : 'archive'}`, {}); go('jobs/' + j.type); } }]], { icon: 'more', title: 'More' }),
      h('a.btn.main', { href: `#/job/${id}/edit` }, icon('edit'), 'Edit'));
  };
  const flag = async () => {
    const v = { flag_remarks: j.flag_remarks };
    if (!j.is_flagged && !await dialog('Mark as delayed', close => ({ body: field('What is holding it up?', v, 'flag_remarks', { rows: 3 }), foot: [btn('Cancel', () => close()), btn('Mark as delayed', () => close(true), { class: 'main' })] }))) return;
    j = await api('jobs/' + id, { rev: j.rev, info: { is_flagged: !j.is_flagged, flag_remarks: j.is_flagged ? '' : v.flag_remarks } }, 'PUT'); draw();
  };
  const title = h('div.row', { style: 'flex-wrap:nowrap' }), tools = h('div.row', { style: 'flex-wrap:nowrap' });
  draw();
  const again = debounce(async () => { try { const n = await api('jobs/' + id); if (n.updated_at !== j.updated_at || n.rev !== j.rev || n.logs.length !== j.logs.length || n.files.length !== j.files.length) { const y = document.querySelector('main').scrollTop; j = n; draw(); document.querySelector('main').scrollTop = y; } } catch (e) { fail(e); } }, 250);
  return { title, name: j.job_no, dept: j.type, tools, body, search: false, onEvent: e => { if (e.t === 'people') who(); if (e.t === 'resync' || (e.t === 'job' && e.id === id) || (e.t === 'record' && e.job === id)) again(); } };
}

/** ISO 6346: the last digit of a container number is worked out from the rest, so typing slips can be caught. */
export function checkBox(no) {
  const t = String(no || '').toUpperCase().replace(/[^A-Z0-9]/g, ''); if (!t) return '';
  if (!/^[A-Z]{4}\d{7}$/.test(t)) return 'Should be 4 letters and 7 digits';
  let v = 0; for (let i = 0; i < 10; i++) { const c = t.charCodeAt(i); let n = c - 48; if (c > 64) { n = c - 55; n += Math.floor((n - 1) / 10); } v += n * 2 ** i; }
  return v % 11 % 10 === +t[10] ? '' : 'Check digit does not match. Is a digit mistyped?';
}

// ---- entering and editing ----
const CHARGES = [['O/F', 20, 0], ['FUEL SURCHARGE', 65, 0], ['BL CHARGES', 0, 4500], ['SURRENDER BL CHARGES', 0, 3500], ['SEAL CHARGES/WEIGHMENT CHARGES', 0, 1250], ['SSR CHARGES', 0, 1500], ['CONTAINER TRANSPORTATION CHARGES', 0, 9500], ['LOADING INTO CONT. CHARGES', 0, 1000], ['CFS CHARGES', 0, 5782], ['SURVEY CHARGES', 0, 650], ['DOCUMENTATION CHARGES', 0, 500], ['EIR AMENDMENT CHARGES', 0, 250], ['HANDLING CHARGES', 0, 4000], ['TRANSHIPMENT', 0, 750], ['SERVICE CHARGES', 0, 1620]];
const AIR_CHARGES = [['A/F', 0, 85000], ['AIRPORT TERMINAL HANDLING CHARGES', 0, 6500], ['AWB AND DOCUMENTATION', 0, 3500]];
const gstFor = d => /^\s*o[/ ]?f\b|ocean freight/i.test(d) ? 5 : 18;
const NAMES = { job_no: 'Job number', file_ref_no: 'Reference', sb_no_date: 'Shipping bill', is_flagged: 'Delayed', flag_remarks: 'Delay reason', cargo_desc: 'Description of goods', cargo_items: 'Item lines', containers: 'Containers', billing_charges: 'Billing charges', eta: 'ETA', etd: 'ETD' };
const human = k => NAMES[k] || (k[0].toUpperCase() + k.slice(1)).replace(/_/g, ' ');
const same = (a, b) => JSON.stringify(a ?? '') === JSON.stringify(b ?? '');
const LISTS = ['cargo_items', 'containers', 'billing_charges', 'deadlines'];
const show = v => Array.isArray(v) ? (v.length ? v.map(r => Object.values(r).filter(Boolean).join(', ')).join('\n') : '(none)') : v === true ? 'Yes' : v === false ? 'No' : v || '(empty)';

export async function jobForm(id, type) {
  id = id ? +id : null;
  if (!id && !DEPTS[type]) throw new Error('Unknown department.');
  let base = id ? await api('jobs/' + id) : { type, country_of_origin: type.endsWith('export') ? 'INDIA' : '', payment_mode: '', cargo_items: [], containers: [], billing_charges: [], deadlines: [], assigned: String(app.user.id) };
  let job = JSON.parse(JSON.stringify(base)), files = [], saved = false, touched = false, quote; type = base.type;
  const air = type.startsWith('air'), imp = type.endsWith('import'), key = id ? 'job' + id : 'new' + type, body = h('div.stack', { style: 'gap:18px' });
  const copyOf = !id && sessionStorage.getItem('copyjob');
  if (copyOf) { sessionStorage.removeItem('copyjob'); const c = JSON.parse(copyOf); for (const k of ['shipper', 'consignee', 'notify', 'also_notify', 'cha', 'forwarding_agent', 'buyer_if_other', 'port_of_loading', 'port_of_discharge', 'final_destination', 'country_of_origin', 'country_of_dest', 'carrier', 'payment_mode', 'hs_code', 'cargo_desc', 'marks_nos', 'type_of_packing', 'ad_code', 'iec_no', 'bank_ac_drawback', 'bl_template', 'billing_charges', 'terms_delivery_payment']) if (c[k] !== undefined) job[k] = c[k]; Object.assign(job, c.trip); quote = c.quote; touched = true; }
  const parties = (await api('parties')).parties;
  const changes = () => Object.fromEntries(Object.keys(job).filter(k => !['steps', 'files', 'logs', 'records', 'rev', 'id', 'status', 'type', 'archived', 'created_at', 'updated_at', 'updated_by', 'papers', 'payments', 'assigned', 'bill_date', 'bill_to', 'closing_bill_no', 'closing_bill_amount', 'closing_sgst', 'closing_cgst'].includes(k) && !same(job[k], base[k])).map(k => [k, job[k]]));
  const keep = debounce(() => { if (!saved && touched) draft.save(key, { info: id ? changes() : job, files, rev: base.rev }); }, 400);
  const touch = () => { touched = true; keep(); };
  const F = (label, k, o = {}) => field(label, job, k, { ...o, on: v => { touch(); o.on && o.on(v); } });
  const who = h('div');
  let lastFilled = [];
  const codeNote = h('div.small', { role: 'status', style: 'color:var(--red)', hidden: true });
  const checkCodes = debounce(async () => {
    try { const { unknown } = await api('hs/check', { text: [job.hs_code, ...job.cargo_items.map(c => c.hs_code)].join(' , ') }); codeNote.hidden = !unknown.length; codeNote.textContent = `Not in the present tariff list: ${unknown.join(', ')}. Check for a typing mistake or a code that was replaced.`; } catch {}
  }, 500);
  async function findCode() {
    const got = await hsDialog(job.cargo_items, job.cargo_items.length ? '' : (job.cargo_desc || '').slice(0, 300)); if (!got) return;
    if (got.row) got.row.hs_code = got.code;
    if (!String(job.hs_code || '').replace(/[ .]/g, '').includes(got.code)) job.hs_code = [job.hs_code, got.code].filter(Boolean).join(', ');
    touch(); draw(); toast(`${got.code} was put on this shipment.`);
  }

  function party(label, k, rows = 6) {
    const wrap = h('div', { style: 'display:grid;gap:4px;align-content:start' }), pick = h('select', { style: 'min-height:28px;padding:2px 6px;font-size:12.5px;max-width:170px', 'aria-label': 'Fill ' + label + ' from the address book', onchange: e => { const p = parties[e.target.value]; if (p) { job[k] = p.address; wrap.querySelector('textarea').value = p.address; touch(); } e.target.value = ''; } }, h('option', { value: '' }, 'From address book'), parties.map((p, i) => h('option', { value: i }, p.name)));
    pick.value = '';
    const f = F('', k, { rows }); f.setAttribute('aria-label', label);
    wrap.append(h('div.row', { style: 'justify-content:space-between' }, h('span.small.muted', label), parties.length ? pick : null), f); return wrap;
  }
  function draw() {
    const sum = h('div'), drawSum = () => $(sum, job.billing_charges.length ? totalsTable(job.billing_charges) : null);
    let bills;
    const inr = c => { if (c.usd && num(job.exchange_rate)) c.amount = Math.round(c.usd * num(job.exchange_rate) * 100) / 100; };
    const label = c => { if (c.usd && num(job.exchange_rate)) c.description = c.description.replace(/\s*[-x]*\s*USD.*$/i, '').trim() + ` - USD ${c.usd} x Rs.${num(job.exchange_rate)}`; };
    const charges = rowsEditor([{ key: 'description', label: 'Charge', w: '44%', list: 'charges', on: c => { c.gst = gstFor(c.description); } }, { key: 'usd', label: 'USD', number: true, on: inr }, { key: 'amount', label: 'Amount, Rs.', number: true, on: c => { c.usd = 0; } }, { key: 'gst', label: 'GST %', number: true }, { label: 'With GST', number: true, calc: c => money(num(c.amount) * (1 + num(c.gst) / 100)) }], job.billing_charges, () => ({ description: '', usd: 0, amount: 0, gst: 18 }), () => { touch(); drawSum(); }, {
      calc: true, add: 'Add charge', extra: job.billing_charges.length ? null : btn('Add the usual charges', () => { (air ? AIR_CHARGES : CHARGES).forEach(([d, u, a]) => { const c = { description: d, usd: u, amount: a, gst: gstFor(d) }; inr(c); label(c); job.billing_charges.push(c); }); draw(); touch(); }, { class: 'tiny' }) });
    const reprice = () => { job.billing_charges.forEach(c => { inr(c); label(c); }); charges.draw(); drawSum(); };
    drawSum(); checkCodes();
    const mark = lastFilled; lastFilled = [];
    $(body, who,
      h('datalist', { id: 'charges' }, [...CHARGES, ...AIR_CHARGES].map(c => h('option', { value: c[0] }))), h('datalist', { id: 'sizes' }, ["20'GP", "40'GP", "40'HC", "45'HC", "20'OT", "40'OT", "20'RF", "40'RF"].map(v => h('option', { value: v }))), h('datalist', { id: 'freight' }, ['PREPAID', 'COLLECT'].map(v => h('option', { value: v }))),
      h('div.drop', { ondragover: e => { e.preventDefault(); e.currentTarget.classList.add('over'); }, ondragleave: e => e.currentTarget.classList.remove('over'), ondrop: async e => { e.preventDefault(); e.currentTarget.classList.remove('over'); for (const f of e.dataTransfer.files) await read(f).catch(fail); } },
        icon('up'), h('div.grow', h('b', 'Fill this in from a file'), h('div.small.muted', 'Drop a checklist, invoice or packing list (PDF or Excel). Empty boxes are filled; what you typed stays.'), files.length ? h('div.small', 'Will be saved with this shipment: ' + files.map(f => f.name).join(', ')) : null), btn('Choose a file', async () => { const f = await pickFile('.pdf,.xlsx,.xls,.xlsm,.xltx,.xlt'); if (f) await read(f); })),
      card('Shipment', null, h('div.in.grid', F('Job number', 'job_no'), F('Reference', 'file_ref_no'), F(imp ? 'Bill of entry number and date' : 'Shipping bill number and date', 'sb_no_date'), F('Invoice number and date', 'invoice_no_date'), F('Buyer’s order number and date', 'buyer_order_no_date'), F('Booking reference', 'booking_ref'), ...(air ? [F('MAWB number and date', 'mawb_no_date'), F('HAWB number and date', 'hawb_no_date')] : [F('MBL number', 'mbl_no'), F('HBL number', 'hbl_no')]), F('Other reference', 'other_ref'))),
      card('Route', null, h('div.in.grid', F('Port of loading', 'port_of_loading'), F('Port of discharge', 'port_of_discharge'), F('Final destination', 'final_destination'), F(air ? 'Flight' : 'Vessel and voyage', 'vessel_voyage'), F(air ? 'Airline' : 'Shipping line', 'carrier'), F('ETD, leaves', 'etd', { type: 'date' }), F('ETA, arrives', 'eta', { type: 'date' }), F('Country of origin', 'country_of_origin'), F('Country of destination', 'country_of_dest'), F('Pre-carriage by', 'pre_carriage'), F('Place of receipt', 'place_of_receipt'), F('Freight', 'payment_mode', { list: 'freight', placeholder: 'PREPAID or COLLECT' }), !id && F('Handled by', 'assigned', { options: { '': 'Nobody yet', ...Object.fromEntries(app.staff.map(u => [u.id, u.name])) } }))),
      card('Deadlines', h('span.small.muted', 'Home warns everyone a week ahead'), h('div.in', deadlineFields(job, touch))),
      card('Parties', null, h('div.in.grid.wide', party('Shipper', 'shipper'), party('Consignee', 'consignee'), party('Notify', 'notify'), party('Also notify', 'also_notify'), party('Customs broker (CHA)', 'cha', 3), party('Forwarding agent', 'forwarding_agent', 3), party('Buyer, if not the consignee', 'buyer_if_other', 3))),
      card('Goods', btn('Find HS code', () => findCode(), { icon: 'tag', class: 'tiny' }), h('div.in.stack', codeNote, h('div.grid', F('Packages', 'total_pkgs', { placeholder: '432 PACKAGES' }), F('Type of packing', 'type_of_packing'), F('Gross weight', 'gross_weight', { placeholder: '5800.000 KGS' }), F('Net weight', 'net_weight'), air && F('Chargeable weight', 'chargeable_weight'), F('CBM', 'cbm'), F('HS codes', 'hs_code', { on: checkCodes }), air && F('Dimensions, cm', 'dimensions'), !air && F('Dimensions', 'dimensions')), h('div.grid.wide', F('Description of goods', 'cargo_desc', { rows: 5 }), F('Marks and numbers', 'marks_nos', { rows: 5 })),
        h('details', { open: job.cargo_items.length > 0 && job.cargo_items.length <= 12 || null }, h('summary', { style: 'cursor:pointer;margin-bottom:8px' }, `Item lines for the invoice and packing list (${job.cargo_items.length})`), rowsEditor([{ key: 'description', label: 'Description', w: '36%' }, { key: 'hs_code', label: 'HS code' }, { key: 'qty', label: 'Quantity', number: true }, { key: 'unit', label: 'Unit' }, { key: 'rate', label: 'Rate, USD', number: true }, { label: 'Amount', number: true, calc: c => money(num(c.qty) * num(c.rate)) }, { key: 'net_wt', label: 'Net kg', number: true }, { key: 'gross_wt', label: 'Gross kg', number: true }], job.cargo_items, () => ({ description: '', hs_code: '', qty: 0, unit: 'PCS', rate: 0, net_wt: 0, gross_wt: 0 }), () => { touch(); checkCodes(); }, { calc: true, add: 'Add item' })))),
      !air && card('Containers', null, h('div.in', rowsEditor([{ key: 'container_no', label: 'Container number', check: checkBox }, { key: 'size', label: 'Size', list: 'sizes' }, { key: 'seal_no', label: 'Seal number' }, { key: 'pkgs', label: 'Packages' }, { key: 'net_wt', label: 'Net kg', number: true }, { key: 'gross_wt', label: 'Gross kg', number: true }, { key: 'cbm', label: 'CBM', number: true }], job.containers, () => ({ container_no: '', size: '', seal_no: '', pkgs: '', net_wt: 0, gross_wt: 0, cbm: 0 }), touch, { add: 'Add container' }))),
      bills = card('Billing: what you charge the customer', null, h('div.in.stack', h('div.row', { style: 'align-items:end' }, F('Exchange rate, Rs. for 1 USD', 'exchange_rate', { on: debounce(reprice, 300) }), btn('Get today’s rate', async () => { job.exchange_rate = String((await api('usd')).rate); touch(); reprice(); body.querySelector('[data-key=exchange_rate]').value = job.exchange_rate; }), h('p.small.muted.grow', 'Enter USD and the rupee amount follows the rate. Ocean freight is taxed at 5%, everything else at 18%, and you can change any line.')), charges, sum)),
      card('For the documents', null, h('div.in.stack', h('div.grid', !air && F('BL format', 'bl_template', { options: { '': 'By shipper name', cotton: 'Cotton Home', pemi: 'PEMI', sakthi: 'Sri Sakthi', standard: 'Standard' } }), F('IEC number', 'iec_no'), F('AD code', 'ad_code'), F('Bank account for drawback', 'bank_ac_drawback')), h('div.grid.wide', F('Terms of delivery and payment', 'terms_delivery_payment', { rows: 3 }), F('Special instructions (printed)', 'special_instructions', { rows: 3 }), F('Remarks (on the billing sheet)', 'remarks', { rows: 3 })))),
      h('div.row', { style: 'justify-content:flex-end' }, h('a.btn', { href: id ? '#/job/' + id : '#/jobs/' + type }, 'Cancel'), btn(id ? 'Save changes' : 'Create shipment', save, { class: 'main' })));
    mark.forEach(k => { const el = body.querySelector(`[data-key="${k}"]`); if (el) el.classList.add('filled'); });
    if (sessionStorage.getItem('tobilling')) { sessionStorage.removeItem('tobilling'); setTimeout(() => bills.scrollIntoView({ block: 'start' }), 100); }
  }
  async function read(file) {
    const f = new FormData(); f.append('file', file); const note = toast('Reading ' + file.name + '…');
    const r = await api('parse', f).finally(() => note.remove()), filled = [], differ = [];
    if (r.info.type && r.info.type !== type && !id) toast(`This looks like a ${DEPTS[r.info.type].toLowerCase()} file, but this is a ${DEPTS[type].toLowerCase()} shipment.`, null, true);
    delete r.info.type;
    for (const [k, v] of Object.entries(r.info)) {
      const list = LISTS.includes(k), cur = job[k];
      if (list ? !(cur || []).length : !cur) { job[k] = v; filled.push(k); }
      else if (!list && !same(String(cur).trim(), v) && !(k === 'notify' && /^same as/i.test(v)) && k !== 'country_of_origin') differ.push([k, v]);
    }
    files.push(r.file); lastFilled = filled; touch(); draw();
    toast(filled.length ? `Filled ${filled.length} boxes, marked in yellow. Please check them.` : 'Nothing new was found in this file.');
    if (differ.length) {
      const pick = Object.fromEntries(differ.map(([k]) => [k, false]));
      if (await dialog('Some boxes were already filled', close => ({ body: [h('p.muted', 'Tick the ones to replace with what the file says.'), ...differ.map(([k, v]) => h('div.card.in', { style: 'padding:10px 12px' }, field(human(k), pick, k, { type: 'checkbox' }), h('div.grid.small', { style: 'margin-top:6px' }, h('div.pre', h('span.muted', 'Now: '), String(job[k])), h('div.pre', h('span.muted', 'File: '), String(v)))))], foot: [btn('Keep what I have', () => close()), btn('Replace ticked', () => close(true), { class: 'main' })] }), { big: true })) { differ.forEach(([k, v]) => { if (pick[k]) { job[k] = v; lastFilled.push(k); } }); touch(); draw(); }
    }
  }
  async function save() {
    if (!String(job.job_no || '').trim()) { body.querySelector('[data-key=job_no]').focus(); throw new Error('Enter a job number.'); }
    const ids = files.map(f => f.id);
    if (!id) { const j = await api('jobs', { info: { ...job, type }, files: ids }); if (quote) await api(`records/${quote}/link`, { job_id: j.id }).catch(fail); return done(j.id, 'Shipment created.'); }
    for (;;) {
      const mine = changes(); if (!Object.keys(mine).length && !ids.length) return done(id, 'Nothing had changed.');
      try { await api('jobs/' + id, { rev: base.rev, info: mine, files: ids }, 'PUT'); return done(id, 'Changes saved.'); }
      catch (e) { if (!(e instanceof ApiError) || e.status !== 409) throw e; if (!await merge(e.data.conflict, mine)) return; }
    }
  }
  /** Someone saved in between. Different boxes combine silently; the same box is shown side by side. */
  async function merge(theirs, mine) {
    const clash = Object.keys(mine).filter(k => !same(theirs[k], base[k]) && !same(theirs[k], mine[k])), pick = Object.fromEntries(clash.map(k => [k, 'mine']));
    if (clash.length && !await dialog(`${theirs.updated_by} changed the same thing`, close => ({ body: [h('p', 'Choose which to keep. All other changes from both of you are kept.'), ...clash.map(k => h('fieldset', { style: 'border:1px solid var(--line);border-radius:8px' }, h('legend', human(k)), h('div.grid.wide', [['mine', 'Yours', mine[k]], ['theirs', theirs.updated_by, theirs[k]]].map(([w, t, v]) => h('label', { style: 'display:block' }, h('span.row', h('input', { type: 'radio', name: k, checked: w === 'mine', onchange: () => { pick[k] = w; } }), h('b', t)), h('div.pre.small', { style: 'max-height:150px;overflow:auto;padding:4px 24px' }, show(v)))))))], foot: [btn('Back to editing', () => close()), btn('Save with these', () => close(true), { class: 'main' })] }), { big: true })) return false;
    const next = JSON.parse(JSON.stringify(theirs));
    for (const k in mine) if (pick[k] !== 'theirs') next[k] = mine[k];
    base = theirs; job = next; draw(); keep(); return true;
  }
  function done(jid, text) { saved = true; keep.cancel(); draft.drop(key); toast(text); go('job/' + jid); }
  const drawWho = () => { const p = app.people.filter(p => p.name !== app.user.name && p.editing.includes(id)).map(p => p.name); $(who, id && p.length ? h('div.bar', { style: 'border:1px solid var(--signal);border-radius:8px' }, p.join(' and ') + (p.length > 1 ? ' are' : ' is') + ' editing this too. Both sets of changes will be combined when you save.') : null); };
  const presence = on => app.cid && api('presence', { cid: app.cid, job: on ? id : null }).catch(() => {});
  const old = draft.load(key);
  if (old) setTimeout(() => toast('You have unsaved typing from last time.', btn('Bring it back', () => { Object.assign(job, old.info); files = old.files || []; if (id && old.rev !== base.rev) toast('This shipment was changed since then. Check before you save.', null, true); touched = true; draw(); }, { class: 'tiny' })));
  draw(); drawWho(); if (id) presence(true);
  return {
    title: id ? 'Edit ' + base.job_no : 'New ' + DEPTS[type].toLowerCase() + ' shipment', dept: type, body, search: false, tools: btn(id ? 'Save changes' : 'Create shipment', save, { class: 'main' }),
    dirty: () => !saved && touched, close: () => { keep.cancel(); if (id) presence(false); }, presence: () => id && presence(true),
    onEvent: e => { if (e.t === 'people') drawWho(); if (e.t === 'job' && e.id === id && !saved && e.by !== app.user.name) toast(`${e.by} just changed this shipment. Your changes will be combined when you save.`); },
  };
}
