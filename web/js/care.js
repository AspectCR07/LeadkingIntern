// The parts of a shipment that are kept beside the form: who handles it, deadlines, papers to collect, bill and payments.
import { h, $, btn, api, app, toast, dialog, confirmBox, field, money, num, showDay, iso, pickFile, fail } from './core.js';
import { DEADLINES, dueState } from './logic.js';

const card = (title, tools, ...inner) => h('section.card', h('header', h('h2', title), tools), ...inner);
export const person = id => (app.staff || []).find(u => String(u.id) === String(id));
export const dueText = d => { const s = dueState(d.due), t = /T(\d\d:\d\d)/.exec(d.due); return s ? [showDay(d.due) + (t ? ', ' + t[1] : ''), s] : [d.due, null]; };

export function handler(j, put) {
  return h('label.row.small', { style: 'gap:6px' }, h('span.muted', 'Handled by'), h('select', { style: 'width:auto;min-height:28px;padding:2px 6px', value: person(j.assigned) ? j.assigned : '', onchange: async e => { try { await put('assign', { user: +e.target.value || null }); } catch (x) { fail(x); } } }, h('option', { value: '' }, 'Nobody yet'), app.staff.map(u => h('option', { value: String(u.id) }, u.name))));
}
export function deadlineCard(j, put) {
  return card('Deadlines', h('a.btn.tiny', { href: `#/job/${j.id}/edit` }, 'Set dates'), j.deadlines.length ? [...j.deadlines].sort((a, b) => !!a.done - !!b.done || a.due.localeCompare(b.due)).map(d => {
    const [when, s] = dueText(d);
    return h('div.item', h('div.grow', h('b', { style: d.done ? 'font-weight:400;color:var(--soft)' : '' }, d.name), h('div.small.muted', when + (d.done ? `, done by ${d.done}` : ''))), !d.done && s && h('span.tag', { class: s.tone }, s.text), btn(d.done ? 'Undo' : 'Done', () => put('deadline', { name: d.name, done: !d.done }), { class: 'tiny' + (d.done ? ' flat' : '') }));
  }) : h('div.in.muted', 'No dates set. Enter the cut-off dates or last free days, and Home warns everyone in time.'));
}
export function paperCard(j, put, addFile, ask) {
  const wait = j.papers.filter(p => !p.state).length;
  return card('Papers from the customer', wait ? btn('Ask for them', ask, { icon: 'mail', class: 'tiny' }) : j.papers.length ? h('span.tag.green', 'Complete') : null,
    j.papers.map(p => h('div.item', { class: p.state ? 'dim' : '' }, h('div.grow', p.name, p.state && h('div.small.muted', p.state === 'na' ? 'Not needed' : `Received, ${p.by}`)),
      p.state ? btn('Undo', () => put('paper', { name: p.name, state: '' }), { class: 'tiny flat' }) : [btn('', async () => { const f = await pickFile(''); if (f) { await addFile(f); await put('paper', { name: p.name, state: 'received' }); } }, { icon: 'up', class: 'tiny flat', title: 'Add the file for ' + p.name }), btn('Received', () => put('paper', { name: p.name, state: 'received' }), { class: 'tiny' }), btn('', () => put('paper', { name: p.name, state: 'na' }), { icon: 'x', class: 'tiny flat', title: p.name + ' is not needed' })])),
    h('div.in', btn('Add another', async () => { const v = { name: '' }; if (await dialog('Another paper', close => ({ body: field('Which paper?', v, 'name', { placeholder: 'Certificate of origin' }), foot: [btn('Cancel', () => close()), btn('Add', () => { if (!v.name.trim()) throw new Error('Enter its name.'); close(true); }, { class: 'main' })] }))) await put('paper', { name: v.name, state: '' }); }, { icon: 'plus', class: 'tiny' })));
}

export const billTo = j => (j.bill_to || (j.type.endsWith('export') ? j.shipper : j.consignee) || '').split('\n')[0].trim();
export function billFields(v) { return [h('div.grid.wide', field('Bill number', v, 'bill_no'), field('Bill date', v, 'bill_date', { type: 'date' })), field('Customer who pays', v, 'bill_to'), h('div.grid', field('Bill amount with GST', v, 'bill_amount', { number: true }), field('SGST in that', v, 'sgst', { number: true }), field('CGST in that', v, 'cgst', { number: true }))]; }
export const billStart = (j, t) => ({ bill_no: j.closing_bill_no, bill_date: j.bill_date || iso(new Date()), bill_to: billTo(j), bill_amount: num(j.closing_bill_amount) || t.grand || '', sgst: num(j.closing_sgst) || t.half || '', cgst: num(j.closing_cgst) || t.half || '' });
const enterBill = (j, put, t) => { const v = billStart(j, t); return dialog(j.closing_bill_no ? 'Change the bill' : 'Enter the bill', close => ({ body: [h('p.muted', 'The amounts come from the billing charges. Change them if the bill differs.'), ...billFields(v)], foot: [btn('Cancel', () => close()), btn('Save bill', async () => { await put('bill', v); close(true); }, { class: 'main' })] })); };

/** b: { left, amount, gst, tds, bill_no } */
export function takePayment(b, send) {
  const tds = b.tds ? 0 : Math.round((b.amount - b.gst) * app.tds_percent) / 100, v = { date: iso(new Date()), amount: Math.max(0, Math.round((b.left - tds) * 100) / 100), tds, note: '' };
  return dialog('Payment for bill ' + b.bill_no, close => ({ body: [h('p', 'Still to come: ', h('b', 'Rs. ' + money(b.left))), h('div.grid', field('Date', v, 'date', { type: 'date' }), field('Amount received', v, 'amount', { number: true }), field('TDS kept back', v, 'tds', { number: true })), field('Reference', v, 'note', { placeholder: 'NEFT or cheque number' }), h('p.small.muted', `TDS starts at ${app.tds_percent}% of the amount before GST. Enter 0 if the customer paid in full.`)], foot: [btn('Cancel', () => close()), btn('Record payment', async () => { await send(v); close(true); toast('Payment recorded.'); }, { class: 'main' })] }));
}
export function billPart(j, put, t) {
  const amount = num(j.closing_bill_amount), got = j.payments.reduce((s, p) => s + p.amount, 0), tds = j.payments.reduce((s, p) => s + p.tds, 0), left = Math.round((amount - got - tds) * 100) / 100;
  if (!j.closing_bill_no) return h('div.in.row', h('span.grow.muted', 'No bill entered yet.'), btn('Enter the bill', () => enterBill(j, put, t)));
  return h('div', { style: 'border-top:1px solid var(--line)' }, h('div.item', h('div.grow', h('b', `Bill ${j.closing_bill_no}`), h('div.small.muted', [j.bill_date && showDay(j.bill_date), billTo(j)].filter(Boolean).join(', '))), h('div.num', h('b', 'Rs. ' + money(amount)), h('div', left < 1 ? h('span.tag.green', 'Paid') : h('span.small', `Rs. ${money(left)} to come`)))),
    j.payments.map(p => h('div.item.small', h('div.grow', `${showDay(p.date)}, received by ${p.by}`, p.note && h('span.muted', ', ' + p.note)), h('span.num', money(p.amount) + (p.tds ? ` and TDS ${money(p.tds)}` : '')), btn('', async () => { if (await confirmBox('Remove this payment?', `Rs. ${money(p.amount)} of ${showDay(p.date)} will count as not received.`, 'Remove', true)) await put('payment-remove', { id: p.id }); }, { icon: 'trash', class: 'flat tiny', title: 'Remove this payment' }))),
    h('div.in.row', left >= 1 && btn('Record payment', () => takePayment({ left, amount, tds, bill_no: j.closing_bill_no, gst: num(j.closing_sgst) + num(j.closing_cgst) }, v => put('payment', v)), { icon: 'plus', class: 'main' }), btn('Change the bill', () => enterBill(j, put, t))));
}

/** Date boxes on the shipment form: the usual ones for the department, then any others. */
export function deadlineFields(job, touch) {
  const box = h('div.stack'), usual = DEADLINES[job.type] || [];
  const input = (d, time) => h('input', { type: time || /T/.test(d.due) ? 'datetime-local' : 'date', value: time && d.due && !/T/.test(d.due) ? d.due + 'T00:00' : d.due, 'aria-label': d.name || 'Deadline', oninput: e => { d.due = e.target.value; d.done = ''; if (!job.deadlines.includes(d)) job.deadlines.push(d); touch(); } });
  const draw = () => {
    const more = job.deadlines.filter(d => !usual.some(([n]) => n === d.name));
    $(box, h('div.grid.wide', usual.map(([n, time, hint]) => h('label.f', h('span', n), input(job.deadlines.find(d => d.name === n) || { name: n, due: '', done: '' }, time), hint && h('span', hint)))),
      more.map(d => h('div.row', h('input', { value: d.name, placeholder: 'Name of the deadline', 'aria-label': 'Name of the deadline', style: 'flex:1;max-width:340px', oninput: e => { d.name = e.target.value; touch(); } }), h('div', { style: 'width:210px' }, input(d)), btn('', () => { job.deadlines.splice(job.deadlines.indexOf(d), 1); draw(); touch(); }, { icon: 'x', class: 'flat tiny', title: 'Remove this deadline' }))),
      h('div', btn('Add another deadline', () => { job.deadlines.push({ name: '', due: '', done: '' }); draw(); const r = box.querySelectorAll('input[placeholder]'); r[r.length - 1].focus(); }, { icon: 'plus', class: 'tiny' })));
  };
  draw(); return box;
}
