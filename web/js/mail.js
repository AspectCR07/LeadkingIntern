import { h, $, btn, api, app, toast, copy, dialog, field, size, FILE_KINDS, showDay, money } from './core.js';
import { statusChoices, statusNow, shipmentLines, letter } from './logic.js';

/** Shows a message to check, then hands it to Outlook on this PC. People press Send in Outlook themselves. */
export async function mailDialog(o) {
  const party = (await api('parties')).parties.find(p => o.party && p.name.toUpperCase() === o.party.toUpperCase());
  const v = { to: party ? party.email : '', cc: '', subject: o.subject, text: o.text, remember: true }, pick = Object.fromEntries((o.files || []).map(f => [f.id, !!o.pickAll]));
  let waiting; const heard = e => { if (e.detail === waiting) { toast('Outlook is opening. Check the message there and send it.'); shut && shut(); } }; let shut;
  addEventListener('mailopened', heard);
  const help = h('div'), textBox = field('Message', v, 'text', { rows: o.html ? 6 : 11 });
  const link = () => `mailto:${encodeURIComponent(v.to.replace(/\s*;\s*/g, ','))}?subject=${encodeURIComponent(v.subject)}${v.cc ? '&cc=' + encodeURIComponent(v.cc) : ''}&body=${encodeURIComponent(v.text.slice(0, 1500).replace(/\n/g, '\r\n'))}`;
  const open = async () => {
    const files = (o.files || []).filter(f => pick[f.id]).map(f => f.id);
    const r = await api('mail', { to: v.to, cc: v.cc, subject: v.subject, text: v.text, html: o.html ? o.html(v.text) : '', files, job_id: o.job, remember: v.remember && o.party && v.to.trim() ? o.party : '' });
    waiting = r.id;
    $(help, h('div.hs-note', h('p', h('b', 'If the browser asks, choose “Open Leadking Suite”.'), ' Outlook then opens with the message ready.'), h('p.small', { style: 'margin-top:6px' }, 'Nothing happened? This PC may not have the desktop app or Outlook. ', h('a', { href: link() }, 'Open a plain message instead'), files.length || o.html ? ' (without files and tables)' : '', ', or copy the text.')));
    help.scrollIntoView({ block: 'nearest' });
    location.href = 'leadking:mail/' + r.token;
  };
  const got = await dialog(o.title, close => {
    shut = close;
    return {
      body: h('div.stack', o.choices && field('What to tell them', o, 'choice', { options: Object.fromEntries(Object.entries(o.choices).map(([k, c]) => [k, c.label])), on: k => { v.text = o.compose(k); textBox.querySelector('textarea').value = v.text; } }),
        h('div.grid.wide', field('To', v, 'to', { placeholder: 'name@company.com; second@company.com' }), field('Copy to', v, 'cc')), o.party && field(`Remember this address for ${o.party}`, v, 'remember', { type: 'checkbox' }),
        field('Subject', v, 'subject'), textBox, o.html && h('p.small.muted', 'The table is added below this text.'),
        o.files && o.files.length ? h('fieldset.pick', h('legend.small.muted', 'Attach'), o.files.map(f => field(`${f.name} (${FILE_KINDS[f.kind] || 'File'}, ${size(f.size)})`, pick, f.id, { type: 'checkbox' }))) : null, help),
      foot: [btn('Copy the text', () => copy(v.text), { icon: 'copy' }), btn('Open in Outlook', open, { icon: 'mail', class: 'main' })],
    };
  }, { big: true });
  removeEventListener('mailopened', heard); return got;
}
const partyOf = j => (j.type.endsWith('export') ? j.shipper : j.consignee || '').split('\n')[0].trim();
const heading = j => [j.job_no, j.invoice_no_date && 'Invoice ' + j.invoice_no_date.split('\n')[0]].filter(Boolean).join(', ');

export function mailStatus(j, choice) {
  const choices = statusChoices(j), compose = k => letter([choices[k].text, shipmentLines(j)], app.user.name, app.mail_sign);
  const start = choice || statusNow(j);
  return mailDialog({ title: 'Tell the customer', job: j.id, party: partyOf(j), subject: `Your shipment ${heading(j)}`, choices, choice: start, compose, text: compose(start), files: j.files });
}
export const mailPapers = j => mailDialog({ title: 'Ask for the missing papers', job: j.id, party: partyOf(j), subject: `Papers needed for shipment ${heading(j)}`,
  text: letter(['To go ahead with this shipment we still need:', j.papers.filter(p => !p.state).map(p => '- ' + p.name).join('\n'), 'Please send them as soon as you can, to avoid delay and extra charges.', shipmentLines(j)], app.user.name, app.mail_sign) });
export const mailDue = c => mailDialog({ title: 'Payment reminder', party: c.name, subject: `Payment reminder from ${app.company}`,
  text: letter(['According to our records these bills are still open:', c.bills.map(b => `- Bill ${b.bill_no} of ${showDay(b.bill_date)}, our reference ${b.job_no}: Rs. ${money(b.left)}`).join('\n'), `Total: Rs. ${money(c.left)}`, 'Please arrange the payment, or tell us the date and reference if you have already paid.'], app.user.name, app.mail_sign) });
