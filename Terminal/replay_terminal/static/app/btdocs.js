// The documentation popup for backtests: a guide (what a strategy is, seeing only the past, how a trade happens, what the numbers mean, tiers, controls, limits), the API tables (ctx, Plan,
// Exits, Size, engine settings), and examples (the source of the strategies that ship and the template). The content comes from /api/backtest/docs (backtest/docs.py) and a test runs every
// example through the strategy self-test, so it cannot drift from the code. It shares its look with the composite documentation (compdocs.js).
import { close, copy, ensureStyle, el, onKeyHandler, rich } from './compdocs.js';
import { icon } from './icons.js';

let DOC = null;

async function load() {
  if (DOC) return DOC;
  const r = await fetch('/api/backtest/docs');
  if (!r.ok) throw new Error(`the documentation could not be loaded (${r.status})`);
  DOC = await r.json();
  return DOC;
}

function guide(d) {
  const f = document.createDocumentFragment();
  for (const s of d.guide) { f.append(el('h3', { textContent: s.title })); for (const p of s.paragraphs) f.append(el('p', {}, rich(p))); }
  return f;
}

const table = (heads, rows) => {
  const t = el('table', {}, el('tr', {}, ...heads.map((h) => el('th', { textContent: h }))));
  for (const r of rows) t.append(el('tr', {}, ...r.map((c, i) => el('td', { className: i === 0 ? 'k' : '', textContent: c == null ? '' : String(c) }))));
  return t;
};

function api(d) {
  const f = document.createDocumentFragment(), a = d.api;
  f.append(el('h3', { textContent: 'ctx: what a strategy can read' }), table(['Name', 'What it is'], a.ctx.map((x) => [x.name, x.doc])));
  f.append(el('h3', { textContent: 'Plan: what signals() returns' }), table(['Field', 'Default', 'Meaning'], a.plan.map((x) => [x.name, x.default, x.doc])));
  f.append(el('h3', { textContent: 'Exits' }), el('p', { className: 'dim' }, rich('Every rule that is set can fire; the earliest wins. Stops, targets, trails and give-backs are checked on every quote (the exit pays the bid it meets).')), table(['Field', 'Meaning'], a.exits.map((x) => [x.name, x.doc])));
  f.append(el('h3', { textContent: 'Size' }), table(['Field', 'Default', 'Meaning'], a.size.map((x) => [x.name, x.default, x.doc])));
  f.append(el('h3', { textContent: 'Engine settings (per run; a strategy may set its own defaults)' }), table(['Setting', 'Default', 'Meaning'], a.settings.map((x) => [x.name, x.default, x.doc])));
  f.append(el('p', { className: 'dim', textContent: `Fill models: ${a.fill_models.join(', ')}. Sessions: ${a.sessions.join(', ')}. Cost stack of record: ${a.cost_stack.round_trip_bp} bp / ${a.cost_stack.round_trip_cents} ¢ round trip (${a.cost_stack.source}).` }));
  return f;
}

function examples(d) {
  const f = document.createDocumentFragment();
  f.append(el('p', { className: 'dim' }, 'These are the strategy files that ship (and the template `backtest new` writes), each checked by the same self-test every strategy passes on load.'));
  for (const x of d.examples) {
    const row = el('div', { className: 'row' });
    const c = el('button', { className: 'b', textContent: 'Copy' }); c.onclick = () => copy(x.code, c); row.append(c);
    f.append(el('div', { className: 'ex' }, el('b', { textContent: x.title }), el('div', { className: 'dim', textContent: x.note }), el('pre', { textContent: x.code, style: 'max-height:340px;overflow:auto' }), row));
  }
  if (d.errors && Object.keys(d.errors).length) {
    f.append(el('h3', { textContent: 'Strategy files that are not offered' }));
    for (const [k, m] of Object.entries(d.errors)) f.append(el('pre', { textContent: `${k}\n${m}` }));
  }
  return f;
}

const TABS = [['guide', 'Guide', guide], ['api', 'API & settings', api], ['examples', 'Examples', examples]];

export async function openStrategyDocs(opts = {}) {
  close();
  ensureStyle();
  const back = el('div', { id: 'cdocs-back' }), box = el('div', { id: 'cdocs' });
  back.setAttribute('data-keep-popover', '');
  const x = el('button', { className: 'b', title: 'close (Esc)' }); x.append(icon('x')); x.onclick = close;
  const main = el('main', { textContent: 'Loading…' }), nav = el('nav');
  box.append(el('header', {}, el('b', { textContent: 'Backtests: documentation' }), el('span', { className: 'dim', textContent: 'strategies, fills, costs, tiers, controls' }), el('span', { className: 'sp' }), x), nav, main);
  back.append(box);
  back.addEventListener('mousedown', (e) => { if (e.target === back) close(); });
  onKeyHandler((e) => { if (e.key === 'Escape') { e.stopPropagation(); close(); } });
  document.body.append(back);
  let d;
  try { d = await load(); } catch (e) { main.textContent = String(e.message || e); return; }
  const show = (name) => {
    for (const b of nav.children) b.classList.toggle('on', b.dataset.tab === name);
    const t = TABS.find((r) => r[0] === name) || TABS[0];
    main.textContent = ''; main.append(t[2](d)); main.scrollTop = 0;
  };
  for (const [k, label] of TABS) { const b = el('button', { textContent: label }); b.dataset.tab = k; b.onclick = () => show(k); nav.append(b); }
  show(opts.tab || 'guide');
}
