import { h, $, btn, icon, api, fail, DEPTS, money, showDay, iso, download, debounce, field, go } from './core.js';
import { byCustomer } from './logic.js';
import { takePayment } from './care.js';
import { mailDue } from './mail.js';

const card = (title, tools, ...inner) => h('section.card', h('header', h('h2', title), tools), ...inner);
const AGES = ['Up to 30 days', '31 to 60', '61 to 90', 'Over 90'];

export async function accountsPage(tab) {
  tab = tab === 'month' ? 'month' : 'owed'; const body = h('div.stack', { style: 'gap:18px' }), f = { q: '', month: iso(new Date()).slice(0, 7) }, inner = h('div.stack', { style: 'gap:18px' }), open = new Set();
  const owed = async () => {
    const r = await api('owed'), list = h('div.stack', { style: 'gap:18px' });
    const draw = () => {
      const all = byCustomer(r.bills), shown = all.filter(c => (c.name + ' ' + c.bills.map(b => b.bill_no + ' ' + b.job_no).join(' ')).toLowerCase().includes(f.q.toLowerCase())), ages = [0, 1, 2, 3].map(i => all.reduce((s, c) => s + c.ages[i], 0));
      $(list, h('section.card.owed', h('div', h('div.muted', 'Still to come'), h('b.big', 'Rs. ' + money(all.reduce((s, c) => s + c.left, 0)))), ages.map((a, i) => h('div', h('div.muted', AGES[i]), h('b', { style: a && i === 3 ? 'color:var(--red)' : '' }, money(a))))),
        h('input', { type: 'search', style: 'max-width:320px', placeholder: 'Customer, bill or job number', 'aria-label': 'Filter', value: f.q, oninput: e => { f.q = e.target.value; draw(); list.querySelector('input').focus(); } }),
        shown.length ? shown.map(c => h('details.card', { open: open.has(c.name) || shown.length < 4 || null, ontoggle: e => { e.target.open ? open.add(c.name) : open.delete(c.name); } }, h('summary.item', h('div.grow', h('b', c.name), h('div.small.muted', c.bills.length === 1 ? '1 bill' : c.bills.length + ' bills')), c.ages[3] ? h('span.tag.red', 'Over 90 days') : null, h('b.num', 'Rs. ' + money(c.left)), btn('Remind', e => { e.preventDefault(); return mailDue(c); }, { icon: 'mail', class: 'tiny' })),
          h('div.scroll', h('table', h('thead', h('tr', ['Bill', 'Date', 'Shipment', 'Billed', 'Received', 'To come', 'Age', ''].map((t, i) => h('th', { class: i > 2 && i < 7 ? 'num' : '' }, t)))), h('tbody', c.bills.map(b => h('tr', h('td', b.bill_no), h('td', showDay(b.bill_date)), h('td', h('a', { href: '#/job/' + b.job_id }, b.job_no)), h('td.num', money(b.amount)), h('td.num', money(b.received + b.tds)), h('td.num', h('b', money(b.left))), h('td.num', b.days < 1 ? 'Today' : b.days === 1 ? '1 day' : b.days + ' days'), h('td.num', btn('Record payment', async () => { if (await takePayment(b, v => api(`jobs/${b.job_id}/payment`, v))) await load(); }, { class: 'tiny' }))))))))) : h('div.card', h('div.empty', f.q ? 'Nothing matches.' : 'No money is outstanding. Bills appear here when you enter them on a shipment or close a job.')),
        r.undated ? h('p.small.muted', `${r.undated} older ${r.undated === 1 ? 'bill has' : 'bills have'} no date because payments were not kept before. To include one, open its shipment and choose “Change the bill”.`) : null);
    };
    draw(); $(inner, list);
  };
  const month = async () => {
    const m = await api('month?month=' + f.month), n = x => x || '';
    $(inner, h('div.row', { style: 'align-items:end' }, field('Month', f, 'month', { type: 'month', on: v => { if (v) load().catch(fail); } }), btn('Download Excel', async () => download(await api(`month?month=${f.month}&excel=1`), `Leadking report ${f.month}.xlsx`), { icon: 'down', class: 'main' })),
      card('By department', null, h('div.scroll', h('table', h('thead', h('tr', ['Department', 'New shipments', '20 ft', '40 ft', 'Billed with GST'].map((t, i) => h('th', { class: i ? 'num' : '' }, t)))), h('tbody', Object.entries(m.depts).map(([t, d]) => h('tr', h('td', h('b', { style: `color:var(--${t})` }, DEPTS[t])), h('td.num', d.shipments), h('td.num', n(d.c20)), h('td.num', n(d.c40)), h('td.num', money(d.billed)))))))),
      card('By customer', null, m.customers.length ? h('div.scroll', h('table', h('thead', h('tr', ['Customer', 'New shipments', '20 ft', '40 ft', 'Billed with GST', 'Received', 'Still to come'].map((t, i) => h('th', { class: i ? 'num' : '' }, t)))), h('tbody', m.customers.map(c => h('tr', h('td', c.name), h('td.num', n(c.shipments)), h('td.num', n(c.c20)), h('td.num', n(c.c40)), h('td.num', money(c.billed)), h('td.num', money(c.received)), h('td.num', money(c.left))))))) : h('div.empty', 'Nothing was started, billed or paid in this month.')));
  };
  const load = () => (tab === 'owed' ? owed() : month());
  await load();
  $(body, h('div.tabs', { style: 'justify-self:start' }, [['owed', 'Who owes what'], ['month', 'Monthly report']].map(([k, t]) => h('button', { type: 'button', class: tab === k ? 'on' : '', onclick: () => go('accounts/' + k) }, t))), inner);
  const again = debounce(() => load().catch(() => {}), 500);
  return { title: 'Accounts', body, onEvent: e => { if (e.t === 'resync' || e.t === 'job' && !inner.contains(document.activeElement)) again(); } };
}
