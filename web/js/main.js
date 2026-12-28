import { h, $, btn, icon, api, app, toast, fail, dialog, confirmBox, DEPTS, debounce, go, field, ago, first, day, showDay } from './core.js';
import { jobList, jobPage, jobForm, minePage } from './jobs.js';
import { recordList, quotePage } from './quotes.js';
import { reportPage } from './report.js';
import { accountsPage } from './accounts.js';
import { dueState } from './logic.js';
import { journeysPage } from './journeys.js';
import { hsPage } from './hscodes.js';
import { adminPage, bookPage, passwordForm } from './admin.js';

const ROUTES = [
  [/^$/, home], [/^mine$/, minePage], [/^track(?:\/(\w+))?$/, journeysPage], [/^accounts(?:\/(\w+))?$/, accountsPage], [/^jobs(?:\/(\w+))?(?:\?(.*))?$/, jobList], [/^job\/(\d+)$/, jobPage], [/^job\/(\d+)\/edit$/, id => jobForm(id)], [/^new\/(\w+)$/, t => jobForm(null, t)],
  [/^quotes$/, () => recordList('quote')], [/^quote\/(\w+)(?:\?(.*))?$/, quotePage], [/^plans$/, () => recordList('plan')],
  [/^plan\/(\w+)(?:\?(.*))?$/, async (...a) => (await import('./planner.js')).plannerPage(...a)], [/^reports$/, () => recordList('report')], [/^report\/(\w+)(?:\?(.*))?$/, reportPage],
  [/^hs$/, hsPage], [/^book$/, bookPage], [/^admin(?:\/(\w+))?$/, adminPage],
];
let view = null, shownHash = null, source = null, main, side, bars, seen = false;

// ---- frame ----
function navLink(hash, label, ic, dept) {
  return h('a', { href: '#/' + hash, title: label, 'data-at': hash }, dept ? h('i.dot', { style: `background:var(--${dept});box-shadow:0 0 0 2px rgba(255,255,255,.55)` }) : icon(ic), h('span.t', label));
}
function frame() {
  side = h('nav.side', { 'aria-label': 'Main' },
    h('div.brand', h('img.full', { src: 'logo.png', alt: 'Leadking Air Services' }), h('img.mini', { src: 'icon.svg', alt: 'Leadking' })),
    navLink('', 'Home', 'home'), navLink('mine', 'My work', 'person'), navLink('track', 'Track and plan', 'pin'), h('div.gap'), ...Object.entries(DEPTS).map(([k, t]) => navLink('jobs/' + k, t, null, k)), h('div.gap'),
    navLink('quotes', 'Quotations', 'quote'), navLink('plans', 'Container loading', 'cube'), navLink('reports', 'Stuffing reports', 'report'), navLink('accounts', 'Accounts', 'money'), navLink('hs', 'HS codes', 'tag'), navLink('book', 'Address book', 'book'),
    app.user.role === 'Admin' && navLink('admin', 'Administration', 'gear'), h('div.gap'),
    h('button.link', { type: 'button', title: 'Light or dark', onclick: () => { const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = t; localStorage.setItem('theme', t); } }, icon('moon'), h('span.t', 'Light or dark')),
    h('button.link', { type: 'button', title: 'Change password', onclick: () => passwordForm() }, icon('key'), h('span.t', 'Change password')),
    h('button.link', { type: 'button', title: 'Sign out', onclick: async () => { if (!await mayLeave()) return; await api('logout', {}).catch(() => {}); location.hash = ''; location.reload(); } }, icon('out'), h('span.t', 'Sign out')),
    h('div.who.t', h('b', app.user.name), h('div', { id: 'online' })));
  main = h('main'); bars = h('div');
  $(document.body, h('div', { id: 'app' }, side, main));
  drawPeople();
}
function drawPeople() {
  const others = app.people.filter(p => p.name !== app.user.name).map(p => p.name), el = document.getElementById('online');
  if (el) el.textContent = others.length ? 'Also here: ' + others.join(', ') : 'Nobody else is signed in';
}
function searchBox() {
  const hits = h('div.hits', { hidden: true });
  const look = debounce(async () => {
    const q = input.value.trim(); if (!q) { hits.hidden = true; return; }
    try {
      const [j, qs] = await Promise.all([api('jobs?limit=8&q=' + encodeURIComponent(q)), api('records?kind=quote&q=' + encodeURIComponent(q))]);
      if (input.value.trim() !== q) return;
      const rows = [...j.jobs.map(x => h('a', { href: '#/job/' + x.id }, h('b', x.job_no), ' ', h('span.small', { style: `color:var(--${x.type})` }, DEPTS[x.type]), h('div.small.muted.clip', [x.shipper, x.consignee].filter(Boolean).join(' to ')))),
        ...qs.records.slice(0, 4).map(x => h('a', { href: '#/quote/' + x.id }, h('b', x.ref), ' ', h('span.small.muted', 'Quotation'), h('div.small.muted.clip', x.title)))];
      $(hits, rows.length ? rows : h('div.empty', 'Nothing matches. Try a job, invoice, BL or container number.')); hits.hidden = false;
    } catch (e) { fail(e); }
  }, 200);
  const input = h('input', { type: 'search', placeholder: 'Find a job, invoice, container, party', 'aria-label': 'Search', oninput: look, onfocus: look, onkeydown: e => { if (e.key === 'Escape') hits.hidden = true; if (e.key === 'Enter') { const a = hits.querySelector('a'); if (a && !hits.hidden) a.click(); } } });
  const box = h('div.search', icon('search'), input, hits);
  box.addEventListener('focusout', e => { if (!box.contains(e.relatedTarget)) setTimeout(() => { hits.hidden = true; }, 150); });
  return box;
}

// ---- moving between pages ----
async function mayLeave() {
  if (!view || !view.dirty || !view.dirty()) return true;
  return !!await confirmBox('Leave without saving?', 'Your changes are not on the main PC yet. A copy stays on this PC, and you can pick it up when you open this page again.', 'Leave');
}
let turn = 0;
async function route() {
  const hash = location.hash.replace(/^#\/?/, '');
  if (hash === shownHash || !side) return;  // not signed in yet
  if (view && !await mayLeave()) { history.replaceState(null, '', '#/' + shownHash); return; }
  await show(hash);
}
async function show(hash) {
  const mine = ++turn;
  if (view && view.close) view.close();
  view = null; shownHash = hash;
  side.querySelectorAll('a').forEach(a => { const at = a.dataset.at; a.classList.toggle('on', at === hash.split('?')[0] || at !== '' && (at.startsWith('jobs/') ? false : hash.startsWith(at.replace(/s$/, '')))); });
  try {
    const hit = ROUTES.map(([re, fn]) => [re.exec(hash), fn]).find(([m]) => m);
    const v = hit ? await hit[1](...hit[0].slice(1)) : { title: 'Page not found', body: h('div.empty', h('p', 'This page does not exist.'), h('a.btn', { href: '#/' }, 'Go to Home')) };
    if (mine !== turn) { v.close && v.close(); return; }
    view = v;
    if (v.dept) { const a = side.querySelector(`[data-at="jobs/${v.dept}"]`); if (a) a.classList.add('on'); }
    document.title = (typeof v.title === 'string' ? v.title : v.name) + ' - Leadking Suite';
    $(main, bars, h('div.top', typeof v.title === 'string' ? h('h1', v.title) : v.title, h('div.grow'), v.search === false ? null : searchBox(), v.tools), h('div.page', v.body));
    main.scrollTop = 0;
  } catch (e) {
    if (mine !== turn) return;
    $(main, bars, h('div.top', h('h1', 'This page could not be opened')), h('div.page', h('div.empty', h('p', e.message), btn('Try again', () => show(hash), { class: 'main' }))));
    if (!e.data) console.error(e);
  }
}
app.reload = () => show(shownHash);
addEventListener('hashchange', route);
addEventListener('beforeunload', e => { if (view && view.dirty && view.dirty()) { e.preventDefault(); e.returnValue = ''; } });
addEventListener('signedout', async () => { source && source.close(); await signIn('You were signed out. Sign in to carry on.'); });

// ---- live updates ----
const spread = e => { try { view && view.onEvent && view.onEvent(e); } catch (x) { console.error(x); } };
function listen() {
  if (source) source.close();
  source = new EventSource('/api/events');
  source.onmessage = async m => {
    const e = JSON.parse(m.data);
    if (e.t === 'hello') {
      $(bars); app.cid = e.cid; if (view && view.presence) view.presence();
      if (seen) spread({ t: 'resync' }); seen = true;
      if (e.version !== app.version) $(bars, h('div.bar', h('div.grow', 'The main PC has a newer version of this app.'), btn('Reload now', () => location.reload())));
    } else if (e.t === 'people') { app.people = e.people; drawPeople(); spread(e); }
    else if (e.t === 'reload') { toast('A backup was restored on the main PC. Reloading.'); setTimeout(() => location.reload(), 1500); }
    else if (e.t === 'settings') { Object.assign(app, await api('boot')); spread(e); }
    else if (e.t === 'mail') dispatchEvent(new CustomEvent('mailopened', { detail: e.id }));
    else spread(e);
  };
  source.onerror = () => {
    if (!bars.querySelector('.bad')) $(bars, h('div.bar.bad', { role: 'alert' }, 'Lost contact with the main PC. Trying again. You can keep typing, but wait before saving.'));
    if (source.readyState === 2) setTimeout(async () => { try { const b = await api('boot'); if (b.user) listen(); else dispatchEvent(new Event('signedout')); } catch { source.onerror(); } }, 3000);
  };
}
// Browsers allow only six connections per address, so tabs left in the background let go of theirs.
let rest;
document.addEventListener('visibilitychange', () => {
  clearTimeout(rest);
  if (document.hidden) rest = setTimeout(() => { source && source.close(); source = null; }, 60000);
  else if (!source && app.user) listen();
});

// ---- home ----
const attention = x => {
  const today = new Date(new Date().toDateString()), out = [], imp = x.type.endsWith('import'), d = day(imp ? x.eta : x.etd);
  if (x.is_flagged) out.push([0, 'red', x.flag_remarks || 'Marked as delayed']);
  for (const x2 of x.deadlines) { const s = dueState(x2.due); if (s && s.days <= 7) out.push([s.late ? -1 : s.days, s.tone, `${x2.name}: ${s.text}`]); }
  if (d) { const n = Math.round((d - today) / 864e5), word = imp ? 'Arrives' : 'Departs'; if (n >= 0 && n <= 7) out.push([1 + n, '', n === 0 ? word + ' today' : n === 1 ? word + ' tomorrow' : `${word} ${showDay(iso2(d))}`]); }
  return out;
};
const iso2 = d => `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`;
async function home() {
  const body = h('div.stack', { style: 'gap:18px' });
  const load = async () => {
    const o = await api('overview');
    const lines = Object.entries(DEPTS).map(([k, name]) => {
      const c = o.counts[k], at = {}; o.active.filter(j => j.type === k).forEach(j => { at[j.next || 'Job Closed'] = (at[j.next || 'Job Closed'] || 0) + 1; });
      const names = [...new Set([...app.steps[k], ...Object.keys(at)])].filter(n => n !== 'Job Created' || at[n]);
      return h('div.deptrow', { style: `--tone:var(--${k})` },
        h('a', { href: '#/jobs/' + k }, h('b', { style: `font:600 17px var(--head);color:var(--${k})` }, name), h('div.small.muted', c.active === 1 ? '1 shipment open' : c.active + ' shipments open'), c.delayed ? h('span.tag.red', c.delayed + ' delayed') : null),
        h('div.line', names.map(n => at[n] ? h('button.stop.busy', { type: 'button', title: `${n}: ${at[n]} waiting`, onclick: () => go(`jobs/${k}?next=${encodeURIComponent(n)}`) }, h('b', at[n]), h('span', n)) : h('div.stop.none', { title: n }, h('b'), h('span', n)))));
    });
    const list = o.active.flatMap(j => attention(j).map(a => [j, ...a])).sort((a, b) => a[1] - b[1]).slice(0, 20);
    const total = o.active.length;
    $(body,
      h('section.card', h('header', h('h2', 'Where every shipment is waiting'), h('span.muted.small', total ? 'Click a number to see those shipments' : '')), total ? lines : h('div.empty', h('p', 'No open shipments yet. Start one, or drop a checklist PDF on the new shipment page and most of it fills in.'), h('a.btn.main', { href: '#/new/sea_export' }, icon('plus'), 'New shipment'))),
      h('div.split', { style: 'grid-template-columns:minmax(0,3fr) minmax(0,2fr)' },
        h('section.card', h('header', h('h2', 'Needs attention')), list.length ? list.map(([j, , tone, text]) => h('a.item', { href: '#/job/' + j.id, style: 'color:inherit;text-decoration:none' }, h('div.grow', h('b', j.job_no), ' ', h('span.small', { style: `color:var(--${j.type})` }, DEPTS[j.type]), h('div.small.muted.clip', [j.type.endsWith('import') ? j.consignee : j.shipper, j.final_destination || j.port_of_discharge].filter(Boolean).join(', '))), h('span.tag', { class: tone, style: 'white-space:normal;max-width:50%' }, text))) : h('div.empty', 'Nothing is delayed, no deadline is near, and nothing sails, flies or lands in the next 7 days.')),
        h('section.card', h('header', h('h2', 'Latest activity')), o.recent.length ? o.recent.slice(0, 12).map(l => h('div.item.small', h('div.grow', h('b', l.user), ' ', l.job_no ? h('a', { href: '#/job/' + l.job_id }, l.job_no) : null, h('div.muted', l.message)), h('span.muted', { style: 'white-space:nowrap' }, ago(l.at)))) : h('div.empty', 'What people do appears here.'))));
  };
  await load();
  const soon = debounce(() => load().catch(() => {}), 400);
  const clock = setInterval(soon, 600000);  // days and hours left change by themselves
  return { title: 'Home', body, close: () => clearInterval(clock), tools: newMenu(), onEvent: e => { if (['job', 'record', 'resync', 'settings'].includes(e.t)) soon(); } };
}
const newMenu = () => { const b = h('div.menu'); b.append(btn('New shipment', async () => { const t = await dialog('Which department?', close => ({ body: Object.entries(DEPTS).map(([k, n]) => btn(n, () => close(k), { class: 'dept' })) })); if (t) go('new/' + t); }, { icon: 'plus', class: 'main' })); return b; };

// ---- signing in ----
function gate(form) {
  const stops = ['Booked', 'Checklist', 'Stuffed', 'Sailed', 'Billed'];
  return h('div.gate', h('div.art', h('img', { src: 'logo.png', alt: 'Leadking Air Services Pvt. Ltd.', style: 'width:min(360px,80%)' }), h('div.line', { style: '--tone:#C12026' }, stops.map(s => h('div.stop', h('b'), h('span', s)))), h('p', { style: 'color:#6B5D5F;max-width:44ch' }, 'Shipments, documents, quotations and container loading, shared by every PC in the office.')), form);
}
function signIn(note) {
  return new Promise(done => {
    const v = { username: localStorage.getItem('lastuser') || '', password: '' }, msg = h('p', { role: 'alert', style: 'color:var(--red)' });
    const form = h('form', { onsubmit: async e => {
      e.preventDefault(); msg.textContent = '';
      try { await api('login', v); localStorage.setItem('lastuser', v.username); if (over) { const b = await api('boot'); if (b.user.id !== lastId) return location.reload(); Object.assign(app, b); box.remove(); listen(); done(); } else location.reload(); } catch (x) { msg.textContent = x.message; }
    } }, h('h2', { style: 'font-size:24px' }, 'Sign in'), note && h('p.muted', note), field('Username', v, 'username', { autocomplete: 'username' }), field('Password', v, 'password', { type: 'password', autocomplete: 'current-password' }), msg, h('button.btn.main', { type: 'submit' }, 'Sign in'), h('p.small.muted', 'Forgot it? An administrator can set a new password under Administration.'));
    const over = !!main, lastId = app.lastId, box = over ? h('div.veil', h('div.dialog', { style: 'padding:22px' }, form)) : gate(form);
    form.style.cssText = over ? 'display:grid;gap:12px' : '';
    over ? document.body.append(box) : $(document.body, box);
    form.querySelectorAll('input')[v.username ? 1 : 0].focus();
  });
}
function firstRun(b) {
  if (!b.local) return $(document.body, gate(h('form', h('h2', 'Almost ready'), h('p', 'Open Leadking Suite on the main PC once to set it up. Then reload this page.'), btn('Reload', () => location.reload(), { class: 'main' }))));
  const v = { name: '', username: 'admin', password: '', again: '', desks: true }, msg = h('p', { role: 'alert', style: 'color:var(--red)' });
  $(document.body, gate(h('form', { onsubmit: async e => {
    e.preventDefault(); msg.textContent = '';
    if (v.password !== v.again) { msg.textContent = 'The two passwords are not the same.'; return; }
    try { await api('setup', { ...v, staff: v.desks ? [1, 2, 3, 4].map(n => ({ username: 'desk' + n, name: 'Desk ' + n, password: 'desk' + n })) : [] }); location.reload(); } catch (x) { msg.textContent = x.message; }
  } }, h('h2', { style: 'font-size:24px' }, 'Set up the main PC'), h('p.muted', 'Create the administrator account. It can add people, change settings and restore backups.'),
    field('Your name', v, 'name'), field('Username', v, 'username'), field('Password', v, 'password', { type: 'password', autocomplete: 'new-password' }), field('Password again', v, 'again', { type: 'password', autocomplete: 'new-password' }),
    field('Also add Desk 1 to Desk 4 (first password is the username, then each person must choose their own)', v, 'desks', { type: 'checkbox' }), msg, h('button.btn.main', { type: 'submit' }, 'Start using the app'), h('button.btn.flat', { type: 'button', onclick: async () => { const o = { folder: '' }; if (await dialog('Replace an old main PC', close => ({ body: [h('p', 'Enter the USB drive with the second copy, or a copy of the old PC’s data folder. All people, shipments and files continue from there.'), field('Folder', o, 'folder', { placeholder: 'E:\\' })], foot: [btn('Cancel', () => close()), btn('Continue from it', async () => { await api('takeover', o); close(true); }, { class: 'main' })] }))) location.reload(); } }, 'This PC replaces an old main PC'))));
}

(async () => {
  try {
    const b = await api('boot'); Object.assign(app, b);
    if (b.setup) return firstRun(b);
    if (!b.user) return signIn();
    app.lastId = b.user.id;
    if (b.user.must_change) { $(document.body, gate(passwordForm(true))); return; }
    frame(); listen(); await show(location.hash.replace(/^#\/?/, ''));
  } catch (e) { $(document.body, h('div.empty', { style: 'padding-top:20vh' }, h('h2', 'Cannot reach the main PC'), h('p', e.message), btn('Try again', () => location.reload(), { class: 'main' }))); if (!e.data) console.error(e); }
})();
