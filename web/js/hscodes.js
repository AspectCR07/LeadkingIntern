import { h, $, btn, api, toast, copy, dialog, field, debounce } from './core.js';

const SURE = { high: ['green', 'Strong match'], medium: ['yellow', 'Likely'], low: ['red', 'Less likely'] };
export const spaced = c => `${c.slice(0, 4)} ${c.slice(4, 6)} ${c.slice(6)}`;
const lower = t => (t === t.toUpperCase() ? t.charAt(0) + t.slice(1).toLowerCase() : t);

/** One tariff line with the headings it sits under, as in the printed tariff. */
function lineCard(r, pick, extra) {
  return h('article.hs', h('div.hs-top', h('b.hs-code', spaced(r.code)), extra, h('div.grow'), pick ? btn('Use this code', () => pick(r.code), { class: 'main tiny' }) : btn('Copy', () => { copy(r.code); }, { icon: 'copy', class: 'tiny' })),
    h('ol.hs-path', [[r.code.slice(0, 4), r.heading], [spaced(r.code).slice(0, 7), r.group], [spaced(r.code), r.text]].filter(([, t], i, all) => t && (i === 0 || t !== all[i - 1][1])).map(([c, t]) => h('li', h('span.muted', c), h('span', lower(t))))),
    r.reason && h('p', r.reason),
    r.unsettled && h('p.small.muted', `The government list shows both a general line and finer lines under ${spaced(r.code).slice(0, 7)}. Confirm on ICEGATE which is in force.`));
}

function finder(start, pick) {
  const v = { product: start || '', details: '' }, out = h('div.stack', { 'aria-live': 'polite' }); let turn = 0;
  const find = async () => {
    const mine = ++turn, t0 = Date.now(); if (v.product.trim().length < 3) throw new Error('Describe the product first.');
    const wait = h('p.muted'), tick = () => { const s = Math.round((Date.now() - t0) / 1000); wait.textContent = s < 12 ? 'Looking through the tariff…' : `Looking through the tariff… ${s} seconds. A careful answer can take up to a minute and a half.`; };
    tick(); const timer = setInterval(tick, 1000); $(out, wait);
    try { const r = await api('hs/find', v); if (mine === turn) show(r); } catch (e) { if (mine === turn) $(out); throw e; } finally { clearInterval(timer); }
  };
  const show = r => {
    const extra = {};
    const again = () => { const more = r.ask.map((q, i) => extra[i] && `${q} ${extra[i]}`).filter(Boolean); if (!more.length) throw new Error('Answer at least one question first.'); v.details = [v.details, ...more].filter(Boolean).join('. '); box.querySelector('[data-key=details]').value = v.details; return find(); };
    $(out,
      r.note && h('div.hs-note', r.note),
      r.product && h('p', h('span.muted', 'Understood as: '), r.product),
      r.before.length ? h('div.stack', h('h3', 'Used in this office before'), r.before.map(b => h('div.row', h('b.num', spaced(b.code)), h('span.grow', `${b.goods} (${b.job_no}${b.times > 1 ? ` and ${b.times - 1} more` : ''})`), b.current ? null : h('span.tag.red', 'No longer in the list'), pick ? btn('Use this code', () => pick(b.code), { class: 'tiny' }) : btn('Copy', () => copy(b.code), { icon: 'copy', class: 'tiny' })))) : null,
      r.choices.map(c => lineCard(c, pick, h('span.tag', { class: SURE[c.sure][0] }, SURE[c.sure][1]))),
      r.light && h('p.small.muted', 'Google’s stronger models were busy or used up for today, so its light model chose. Check this one with extra care, or ask again later.'),
      r.ask.length ? h('div.hs-ask', h('h3', 'These answers could change the code'), r.ask.map((q, i) => field(q, extra, i)), btn('Look again with these answers', again)) : null,
      r.words && (r.words.length ? r.words.map(c => lineCard(c, pick)) : h('p', 'No tariff line shares a word with this. Try the material or the general name of the goods.')),
      (r.choices.length || r.words) && h('p.small.muted', 'A suggestion, not a ruling. The customs broker confirms the code before filing.'));
  };
  const box = h('div.stack', field('What is the product?', v, 'product', { rows: 3, placeholder: 'Cotton terry bath towels, 70 x 140 cm, dyed, made on powerloom' }),
    field('Anything else that helps', v, 'details', { placeholder: 'Material and percentage, use, size, how it is packed' }),
    h('div.row', btn('Find the HS code', find, { icon: 'search', class: 'main' }), h('span.small.muted.grow', 'Only these two boxes are sent to Google. Leave out customer names.')), out);
  return box;
}

export function hsDialog(items, text) {
  const named = items.filter(c => c.description);
  return dialog('Find HS code', close => {
    let row = named.find(c => !c.hs_code) || named[0]; const holder = h('div');
    const draw = () => $(holder, finder(row ? row.description : text, code => close({ code, row })));
    draw();
    return { body: [named.length > 1 ? h('label.f', { style: 'margin-bottom:12px' }, h('span', 'For which item line?'), h('select', { value: named.indexOf(row), onchange: e => { row = named[e.target.value]; draw(); } }, named.map((c, i) => h('option', { value: i }, c.description.slice(0, 90) + (c.hs_code ? ` (${c.hs_code})` : ''))))) : null, holder].filter(Boolean) };
  }, { big: true });
}

export async function hsPage() {
  const rows = h('div'), { total } = await api('hs/search?q='); let q = '';
  const hint = () => h('div.empty', `Search all ${total.toLocaleString('en-IN')} Indian tariff lines by word, or type the first digits of a code. This works without internet.`);
  const look = debounce(async () => {
    const mine = q; if (mine.trim().length < 2) { $(rows, hint()); return; }
    try { const r = await api('hs/search?q=' + encodeURIComponent(mine)); if (mine !== q) return; $(rows, r.rows.length ? r.rows.map(x => h('div.item', h('b.num', { style: 'width:92px;text-align:left' }, spaced(x.code)), h('div.grow', lower(x.text), h('div.small.muted', x.group && x.group !== x.text ? x.group : x.heading)), btn('', () => copy(x.code), { icon: 'copy', class: 'flat tiny', title: 'Copy ' + x.code }))) : h('div.empty', 'Nothing in the tariff matches. Try another word for the goods.')); } catch (e) { toast(e.message, null, true); }
  }, 200);
  $(rows, hint());
  return { title: 'HS codes', body: h('div.hs-page', h('section.card', h('header', h('h2', 'Find a code for a product')), h('div.in', finder())),
    h('section.card', h('header', h('h2', 'Look up the tariff')), h('div.in', h('input', { type: 'search', placeholder: 'towel, 6302, 63026090', 'aria-label': 'Word or code', oninput: e => { q = e.target.value; look(); } })), rows)) };
}
