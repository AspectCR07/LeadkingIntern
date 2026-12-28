// "Track and plan": where the open shipments are, and which ships and flights go from one place to another.
import { h, $, btn, icon, api, toast, copy, dialog, field, go, iso, day, showDay, ago, rowsEditor, debounce, DEPTS } from './core.js';
import { trackers, otherWay, planners, readDate, daysBetween, AIRPORTS, PORTS } from './track.js';

const card = (title, tools, ...inner) => h('section.card', h('header', h('h2', title), tools), ...inner);
const out = (href, text, o = {}) => h('a', { href, target: '_blank', rel: 'noopener noreferrer', class: o.class, title: o.title, onclick: o.onclick }, o.icon && icon(o.icon), text);
/** One thing to look up: opens the page, with the number copied for pages that ask for it again. */
const trackLink = t => out(t.url, t.label, { class: 'btn tiny', icon: 'pin', title: t.hint, onclick: () => { if (t.copy) copy(t.copy); } });

/** New dates after looking them up. Dates are part of the shipment, so everyone sees them and older documents are marked. */
async function newDates(id) {
  const j = await api('jobs/' + id), v = { etd: j.etd, eta: j.eta };
  if (!await dialog('New dates for ' + j.job_no, close => ({ body: [h('p.muted', 'Enter what the tracking page shows. Every PC sees the new dates.'), h('div.grid', field('Leaves', v, 'etd', { type: 'date' }), field('Arrives', v, 'eta', { type: 'date' }))], foot: [btn('Cancel', () => close()), btn('Save', async () => {
    if (v.etd && v.eta && daysBetween(v.etd, v.eta) < 0) throw new Error('It would arrive before it leaves. Check the dates.');
    await api('jobs/' + id, { rev: j.rev, info: v }, 'PUT'); close(true);
  }, { class: 'main' })] }))) return;
  toast('Saved.', h('a', { href: '#/job/' + id, style: 'color:inherit' }, 'Open it to tell the customer')); return true;
}
export function trackCard(j) {
  const list = trackers(j), air = j.type.startsWith('air');
  return card('Track', btn('New dates', () => newDates(j.id), { class: 'tiny' }), list.length ? [list.map(t => h('div.item', h('div.grow', h('b', t.label), h('div.small.muted', t.hint)), otherWay(t) && out(otherWay(t), 'Other site', { class: 'small', title: 'Use this if the first page does not work', onclick: () => copy(t.copy) }), out(t.url, 'Track', { class: 'btn tiny', icon: 'pin', onclick: () => { if (t.copy) copy(t.copy); } }))),
    list.some(t => t.copy) && h('p.in.small.muted', 'The number is copied when you click. If the page asks for it, press Ctrl+V.')] : h('div.in.muted', air ? 'Enter the MAWB number or the flight, and it can be tracked here.' : 'Enter a container number, the master BL or the ship, and it can be tracked here.'));
}

export async function journeysPage(tab) {
  const plan = tab === 'plan', body = h('div.stack', { style: 'gap:18px' }), inner = h('div.stack', { style: 'gap:18px' });
  $(body, h('div.tabs', { style: 'justify-self:start' }, [['', 'Track shipments'], ['plan', 'Find a ship or flight']].map(([k, t]) => h('button', { type: 'button', class: plan === !!k ? 'on' : '', onclick: () => go('track' + (k && '/' + k)) }, t))), inner);
  const load = plan ? await planner(inner) : await tracking(inner), again = debounce(() => load().catch(() => {}), 500);
  return { title: plan ? 'Find a ship or flight' : 'Track shipments', body, onEvent: e => { if (e.t === 'resync' || e.t === (plan ? 'trip' : 'job') || plan && e.t === 'record' && e.kind === 'trip') again(); } };
}

async function tracking(inner) {
  const f = { q: '' }, list = h('div'), today = iso(new Date()); let jobs = [];
  const state = j => {
    const a = day(j.eta) && iso(day(j.eta)), d = day(j.etd) && iso(day(j.etd)), n = a && daysBetween(today, a);
    if (d && d > today) return [1, '', 'Not left yet'];
    if (a && n < 0) return [0, 'yellow', 'Should have arrived'];
    if (a && (n <= 7 || !d)) return [2, 'green', n === 0 ? 'Arrives today' : n === 1 ? 'Arrives tomorrow' : `Arrives in ${n} days`];
    return d ? [3, '', 'On the way'] : [4, '', 'No dates'];
  };
  const draw = () => {
    const q = f.q.toLowerCase(), rows = jobs.filter(j => JSON.stringify(Object.values(j)).toLowerCase().includes(q)).map(j => [j, state(j), trackers(j)]).sort((a, b) => a[1][0] - b[1][0] || String(a[0].eta).localeCompare(String(b[0].eta)));
    $(list, rows.length ? h('section.card', h('div.scroll', h('table.list', h('thead', h('tr', ['Shipment', 'Route', 'Leaves', 'Arrives', '', 'Look it up', ''].map(t => h('th', t)))), h('tbody', rows.map(([j, [, tone, text], t]) => h('tr',
      h('td', h('a', { href: '#/job/' + j.id }, h('b', j.job_no)), ' ', h('span.small', { style: `color:var(--${j.type})` }, DEPTS[j.type]), h('div.small.muted', j.type.endsWith('import') ? j.consignee : j.shipper)),
      h('td', [j.port_of_loading, j.final_destination || j.port_of_discharge].filter(Boolean).join(' to '), h('div.small.muted', [j.vessel_voyage, j.carrier].filter(Boolean).join(', '))),
      h('td', { style: 'white-space:nowrap' }, showDay(j.etd)), h('td', { style: 'white-space:nowrap' }, showDay(j.eta)), h('td', h('span.tag', { class: tone, style: 'white-space:nowrap' }, text)),
      h('td', t.length ? h('div.row', t.slice(0, 4).map(trackLink), t.length > 4 ? h('a.small', { href: '#/job/' + j.id }, `${t.length - 4} more`) : null) : h('span.small.muted', 'No number entered yet')),
      h('td.num', btn('New dates', async () => { if (await newDates(j.id)) await load(); }, { class: 'tiny' }))))))))
      : h('section.card', h('div.empty', jobs.length ? 'Nothing matches.' : 'Open shipments appear here, with links to follow the container, air waybill, ship or flight.')));
  };
  const load = async () => { jobs = (await api('moving')).jobs; draw(); };
  $(inner, h('div.row', h('input', { type: 'search', style: 'max-width:320px', placeholder: 'Job, container, ship or customer', 'aria-label': 'Filter', oninput: e => { f.q = e.target.value; draw(); } }), h('span.small.muted.grow', 'Opens the shipping line’s or airline’s own page. The number is copied: press Ctrl+V if the page asks for it.')), list);
  await load(); return load;
}

async function planner(inner) {
  let v = { mode: 'sea', from: 'Chennai', to: '', date: iso(new Date()) };
  try { v = { ...v, ...JSON.parse(sessionStorage.getItem('planner')), date: v.date }; } catch {}
  const form = h('section.card'), result = h('div.stack', { style: 'gap:18px' }), air = () => v.mode === 'air';
  const load = async () => {
    sessionStorage.setItem('planner', JSON.stringify(v));
    const ready = v.from.trim() && v.to.trim(), r = await api('trips?' + new URLSearchParams({ mode: v.mode, from: v.from, to: v.to, since: v.date || iso(new Date()) }));
    const time = r.past.map(p => daysBetween(p.etd, p.eta)).filter(n => n > 0 || n === 0 && air()).sort((a, b) => a - b), one = air() ? 'flight' : 'sailing';
    $(result,
      card(air() ? 'Flights in our list' : 'Sailings in our list', btn(air() ? 'Add flights' : 'Add sailings', () => enter(), { icon: 'plus', class: 'tiny' }),
        r.trips.length ? h('div.scroll', h('table', h('thead', h('tr', [air() ? 'Flight' : 'Ship and voyage', !ready && 'Route', 'Leaves', 'Arrives', 'Days', 'Cut-off', 'Note', ''].filter(t => t !== false).map(t => h('th', t)))), h('tbody', r.trips.map(t => h('tr',
          h('td', h('b', t.vessel || t.carrier), h('div.small.muted', t.vessel ? t.carrier : '')), ready ? null : h('td', `${t.from} to ${t.to}`), h('td', { style: 'white-space:nowrap' }, showDay(t.etd)), h('td', { style: 'white-space:nowrap' }, showDay(t.eta)), h('td', daysBetween(t.etd, t.eta) ?? ''), h('td', { style: 'white-space:nowrap' }, showDay(t.cutoff), /T/.test(t.cutoff) ? ', ' + t.cutoff.slice(11) : ''),
          h('td', t.note, h('div.small.muted', `${t.by}, ${ago(t.at)}`)), h('td.num', h('div.row', { style: 'flex-wrap:nowrap;justify-content:flex-end' }, btn('Use it', () => use(t), { class: 'tiny' }), btn('', async () => { await api('records/' + t.id, {}, 'DELETE'); await load(); }, { icon: 'trash', class: 'tiny flat', title: `Delete this ${one}` })))))))) : h('div.in.muted', ready ? `No ${one} on this route is in the list yet. Look on one of the pages below, then add what you find. Everyone in the office can use it from then on.` : 'Enter where it starts and where it goes.')),
      ready ? card('Look it up online, free', null, planners(v.mode, v.from, v.to, v.date || iso(new Date())).map(l => h('div.item', h('div.grow', h('b', l.label), h('div.small.muted', l.hint)), out(l.url, 'Open', { class: 'btn tiny', icon: 'pin' }))), h('p.in.small.muted', air() ? 'These pages show passenger flights. Freighter flights and free space are only known to the airline.' : `Search there for ${v.from.trim()} to ${v.to.trim()}. A schedule does not promise space: confirm it with the line when you book.`)) : null,
      r.past.length ? card('Used on this route before', time.length ? h('span.small.muted', `Usually ${time[Math.floor(time.length / 2)]} days`) : null, h('div.scroll', h('table', h('thead', h('tr', [air() ? 'Flight' : 'Ship and voyage', air() ? 'Airline' : 'Shipping line', 'Left', 'Days', 'Shipment'].map(t => h('th', t)))), h('tbody', r.past.map(p => h('tr', h('td', h('b', p.vessel_voyage)), h('td', p.carrier), h('td', showDay(p.etd)), h('td', daysBetween(p.etd, p.eta) ?? ''), h('td', h('a', { href: '#/job/' + p.job_id }, p.job_no)))))))) : null);
  };
  const enter = async () => {
    const blank = () => ({ carrier: '', vessel: '', etd: '', eta: '', cutoff: '', note: '' }), rows = [blank()], w = { from: v.from, to: v.to };
    const bad = t => t && !readDate(t) ? 'This date cannot be read. Write it like 12/01/2027 or 12 Jan 2027' : '';
    const cols = [{ key: 'carrier', label: air() ? 'Airline' : 'Shipping line' }, { key: 'vessel', label: air() ? 'Flight' : 'Ship and voyage', w: '24%' }, { key: 'etd', label: 'Leaves', check: bad }, { key: 'eta', label: 'Arrives', check: bad }, { key: 'cutoff', label: air() ? 'Cargo cut-off' : 'SI cut-off', check: bad }, { key: 'note', label: 'Note' }];
    const n = await dialog(air() ? 'Add flights' : 'Add sailings', close => ({
      body: [h('div.grid.wide', field('From', w, 'from', { list: 'places' }), field('To', w, 'to', { list: 'places' })), rowsEditor(cols, rows, blank, () => {}), h('p.small.muted', 'Several lines copied from an Excel schedule can be pasted into the first box, if the columns are in this order. Write dates with the day first: 12/01/2027 is 12 January.')],
      foot: [btn('Cancel', () => close()), btn('Save', async () => {
        const used = rows.filter(r => Object.values(r).some(x => String(x).trim())), wrong = used.flatMap(r => [r.etd, r.eta, r.cutoff]).find(bad); if (wrong) throw new Error(`The date “${wrong}” cannot be read. Write it like 12/01/2027.`);
        close(await api('trips', { mode: v.mode, rows: used.map(r => ({ ...r, ...w, etd: readDate(r.etd), eta: readDate(r.eta), cutoff: readDate(r.cutoff) })) }));
      }, { class: 'main' })] }), { big: true });
    if (n) { toast([n.added && `${n.added} added`, n.updated && `${n.updated} brought up to date`].filter(Boolean).join(', ') + '.'); Object.assign(v, w); draw(); await load(); }
  };
  const use = async t => {
    const jobs = (await api('moving')).jobs.filter(j => j.type.startsWith(v.mode)), o = { job: 'export' };
    const info = { vessel_voyage: t.vessel, carrier: t.carrier, etd: t.etd, eta: t.eta }, name = air() ? 'Cargo cut-off at the airport' : 'SI cut-off';
    if (!await dialog(`${t.vessel || t.carrier}, ${showDay(t.etd)}`, close => ({ body: field('Use it for', o, 'job', { options: { export: `A new ${v.mode} export shipment`, import: `A new ${v.mode} import shipment`, ...Object.fromEntries(jobs.map(j => [String(j.id), `${j.job_no}, ${j.type.endsWith('import') ? j.consignee : j.shipper}${j.port_of_loading || j.port_of_discharge ? `, ${j.port_of_loading || '?'} to ${j.port_of_discharge || '?'}` : ''}`])) } }), foot: [btn('Cancel', () => close()), btn('Continue', () => close(true), { class: 'main' })] }))) return;
    if (o.job === 'export' || o.job === 'import') {
      sessionStorage.setItem('copyjob', JSON.stringify({ port_of_loading: t.from.toUpperCase().replace(/\s*\(.*?\)/g, ''), port_of_discharge: t.to.toUpperCase().replace(/\s*\(.*?\)/g, ''), carrier: t.carrier, trip: { vessel_voyage: t.vessel, etd: t.etd, eta: t.eta, deadlines: o.job === 'export' && t.cutoff ? [{ name, due: t.cutoff, done: '' }] : [] } }));
      return go(`new/${v.mode}_${o.job}`);
    }
    const j = await api('jobs/' + o.job); if (t.cutoff && j.type.endsWith('export')) info.deadlines = [...j.deadlines.filter(d => d.name !== name), { name, due: t.cutoff, done: '' }];
    for (const k of Object.keys(info)) if (!info[k]) delete info[k];  // what the list does not say stays as it is
    await api('jobs/' + j.id, { rev: j.rev, info }, 'PUT'); toast('Put on ' + j.job_no + '.'); go('job/' + j.id);
  };
  const draw = () => $(form, h('div.in.stack', h('div.tabs', { style: 'justify-self:start' }, [['sea', 'By sea'], ['air', 'By air']].map(([k, t]) => h('button', { type: 'button', class: v.mode === k ? 'on' : '', onclick: () => { v.mode = k; draw(); load(); } }, t))),
    h('form.grid.wide', { style: 'align-items:end', onsubmit: e => { e.preventDefault(); load(); } }, field('From', v, 'from', { list: 'places', on: soon }), field('To', v, 'to', { list: 'places', on: soon }), field('Leaving on or after', v, 'date', { type: 'date', on: soon })),
    h('datalist', { id: 'places' }, (air() ? AIRPORTS.map(a => `${a.name} (${a.code})`) : PORTS).map(p => h('option', { value: p })))));
  const soon = debounce(() => load().catch(() => {}), 400);
  $(inner, form, result); draw(); await load(); return load;
}
