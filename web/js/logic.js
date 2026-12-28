// Rules without any screen: deadlines, wording for customers, and turning a quotation into charges.
export const DEADLINES = {
  sea_export: [['SI cut-off', 1], ['VGM cut-off', 1], ['Gate closing', 1]],
  sea_import: [['Bill of Entry filing', 0, 'Usually the day before the ship arrives'], ['Last free day at the terminal', 0], ['Return empty container by', 0]],
  air_export: [['Cargo cut-off at the airport', 1]],
  air_import: [['Bill of Entry filing', 0], ['Last free day at the warehouse', 0]],
};
const parse = t => { const m = /^(\d{4})-(\d\d)-(\d\d)(?:T(\d\d):(\d\d))?/.exec(t || ''); return m && { at: new Date(+m[1], m[2] - 1, +m[3], m[4] ? +m[4] : 23, m[5] ? +m[5] : 59), day: new Date(+m[1], m[2] - 1, +m[3]), time: m[4] ? `${m[4]}:${m[5]}` : '' }; };
/** -> { late, days, tone, text } or null when the date cannot be read */
export function dueState(due, now = new Date()) {
  const d = parse(due); if (!d) return null;
  const days = Math.round((d.day - new Date(now.getFullYear(), now.getMonth(), now.getDate())) / 864e5), late = d.at < now, at = d.time ? ' at ' + d.time : '';
  const text = late ? (days === 0 ? `passed today${at}` : days === -1 ? 'passed yesterday' : `passed ${-days} days ago`) : days === 0 ? `today${at}` : days === 1 ? `tomorrow${at}` : `${days} days left`;
  return { late, days, tone: late || days <= 1 ? 'red' : days <= 3 ? 'yellow' : '', text };
}
const line1 = t => String(t || '').split('\n')[0].trim();
const nice = t => { const d = parse(t) || parse(String(t || '').replace(/^(\d\d?)[./-](\d\d?)[./-](\d{4}).*/, (_, a, b, c) => `${c}-${b.padStart(2, '0')}-${a.padStart(2, '0')}`)); return d ? d.day.toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' }) : ''; };

export function statusChoices(j) {
  const air = j.type.startsWith('air'), imp = j.type.endsWith('import'), to = j.final_destination || j.port_of_discharge, past = t => { const d = parse(t); return d && d.day <= new Date(); };
  const free = (j.deadlines || []).find(d => /free day|empty/i.test(d.name) && !d.done);
  return Object.fromEntries((imp ? [
    ['received', 'Papers received', 'We have received your papers and have started on this shipment.'],
    ['arrive', 'Arriving', `The shipment is due to arrive${j.port_of_discharge ? ' at ' + j.port_of_discharge : ''}${nice(j.eta) ? ' on ' + nice(j.eta) : ' soon'}.`],
    ['filed', 'Bill of Entry filed', 'The Bill of Entry has been filed with customs.'],
    ['duty', 'Duty to be paid', 'Customs has assessed the shipment and the duty can be paid now. Please arrange the payment so that we can clear the cargo without delay.'],
    ['ooc', 'Cleared by customs', 'Customs has cleared the shipment (out of charge). We are arranging the delivery.'],
    free && ['free', 'Free days ending', `Please note this date: ${free.name.toLowerCase()} ${nice(free.due)}. Charges apply after that.`],
    ['delivered', 'Delivered', 'The cargo has been delivered.'],
  ] : [
    ['received', 'Papers received', 'We have received your papers and have started on this shipment.'],
    ['cargo', 'Cargo received', 'We have received the cargo.'],
    ['cleared', 'Cleared by customs', 'Customs has cleared the shipment for export.'],
    !air && ['stuffed', 'Container stuffed', 'The cargo has been stuffed into the container.'],
    ['sailed', air ? 'Flight departed' : 'Ship sailed', `The ${air ? 'flight has departed' : 'ship has sailed'}${past(j.etd) ? ' on ' + nice(j.etd) : ''}${to ? ' for ' + to : ''}.${nice(j.eta) ? ` It is expected to arrive on ${nice(j.eta)}.` : ''}`],
  ]).concat([
    ['delay', 'Delayed', `The shipment is delayed${j.flag_remarks ? ': ' + line1(j.flag_remarks).replace(/\.$/, '') : ''}. We will write again as soon as this changes.`],
    ['docs', 'Documents attached', 'The documents for this shipment are attached. Please check them and tell us if anything needs to be corrected.'],
  ]).filter(Boolean).map(([k, label, text]) => [k, { label, text }]));
}
const TOLD_BY = [[/sailing completed|flight status|egm/i, 'sailed'], [/stuffing/i, 'stuffed'], [/let export|leo copy|shipping bill eir/i, 'cleared'], [/cargo movement|cargo ready/i, 'cargo'], [/deliver/i, 'delivered'], [/^ooc|out of charge/i, 'ooc'], [/bill filing|first copy/i, 'filed'], [/invoice|shipping instruction|kyc/i, 'received']];
/** The most fitting choice, from the steps that are done. */
export function statusNow(j) {
  const has = statusChoices(j); if (j.is_flagged) return 'delay';
  const next = (j.steps || []).find(s => s.status === 'Pending');
  if (has.duty && next && /duty/i.test(next.name)) return 'duty';
  for (const s of (j.steps || []).filter(s => s.status === 'Completed').reverse()) for (const [re, k] of TOLD_BY) if (re.test(s.name) && has[k]) return k;
  return 'received';
}
export function shipmentLines(j) {
  const air = j.type.startsWith('air');
  return [['Our reference', j.job_no], ['Invoice', j.invoice_no_date], ['Order', j.buyer_order_no_date], [air ? 'Air waybill' : 'Bill of lading', air ? j.hawb_no_date || j.mawb_no_date : j.mbl_no], ['Container', (j.containers || []).map(c => c.container_no).filter(Boolean).join(', ')], [air ? 'Flight' : 'Vessel', j.vessel_voyage], ['From', j.port_of_loading], ['To', j.final_destination || j.port_of_discharge], ['Departure', nice(j.etd)], ['Arrival', nice(j.eta)]]
    .filter(([, v]) => v).map(([k, v]) => `${k}: ${String(v).replace(/\s*\n\s*/g, ', ')}`).join('\n');
}
export const letter = (parts, me, company) => ['Dear Sir or Madam,', ...parts.filter(Boolean), `Regards,\n${me}\n${company}`].join('\n\n');

/** One column of a quotation as billing charges. What cannot be worked out keeps its wording and gets amount 0, to be filled in. */
export function quoteCharges(q, col, boxes = 1) {
  const out = [];
  for (const r of q.rows) {
    const t = String((r.cells || [])[col] || '').trim();
    if (!r.show || !r.name || !t || /^(n\.?\s*a\.?|nil|-+|not applicable)$/i.test(t) || /shipper'?s? scope|consignee'?s? scope/i.test(t)) continue;
    const usd = /(?:usd|us\$|\$)\s*([\d,]+(?:\.\d+)?)/i.exec(t), inr = /(?:rs\.?|inr|₹)\s*([\d,]+(?:\.\d+)?)/i.exec(t), n = m => parseFloat(m[1].replace(/,/g, ''));
    const by = /per\s*(20|40|45|cont|ctr|teu|feu|box)/i.test(t) ? boxes : 1, sum = (usd || inr) && !/per\s*(kg|kilo|cbm|cft|ton|mt|pkg|package|carton|pallet|day)|\+|%/i.test(t);
    out.push(sum ? { description: r.name, usd: usd ? n(usd) * by : 0, amount: usd ? 0 : n(inr) * by } : { description: `${r.name} (${t.toLowerCase() === t.toUpperCase() ? t : t.charAt(0).toUpperCase() + t.slice(1).toLowerCase()})`, usd: 0, amount: 0 });
  }
  return out;
}
/** Unpaid bills by customer, the largest sum first. */
export function byCustomer(bills) {
  const m = new Map();
  for (const b of bills) { const k = b.customer.toUpperCase(), c = m.get(k) || { name: b.customer, left: 0, ages: [0, 0, 0, 0], bills: [] }; c.left += b.left; c.ages[b.days <= 30 ? 0 : b.days <= 60 ? 1 : b.days <= 90 ? 2 : 3] += b.left; c.bills.push(b); m.set(k, c); }
  return [...m.values()].sort((a, b) => b.left - a.left);
}
