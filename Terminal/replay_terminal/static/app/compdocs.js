// The documentation popup for composite indicators: a guide, the functions and builtins (with windows in seconds or ticks), runnable examples, and every indicator that can be a
// building block. One module for both pages (the chart's Indicators menu and the Relate page); it styles itself from the pages' own CSS variables. The content comes from
// /api/composites/docs (indicators/_composite.py), so it cannot drift from the code, and a test builds every example.
//
//   import { openCompositeDocs } from './compdocs.js';
//   openCompositeDocs({ tab: 'functions', onInsert: (text) => ..., onUse: (expr) => ... })     // onInsert / onUse: only when opened from an editor
import { icon } from './icons.js';
let DOC = null;

const CSS = `
#cdocs-back { position: fixed; inset: 0; background: rgba(6,7,8, .62); z-index: 20000; display: flex; align-items: center; justify-content: center; }
#cdocs { width: min(980px, 94vw); height: min(86vh, 860px); background: var(--panel, #161719); color: var(--text, #d1d3d7); border: 1px solid var(--line, #2b2d31); border-radius: 3px; box-shadow: 0 18px 60px rgba(0,0,0,.6); display: flex; flex-direction: column; font: 13px "Source Sans 3", Segoe UI, sans-serif; }
#cdocs header { display: flex; align-items: center; gap: 10px; padding: 8px 14px; border-bottom: 1px solid var(--line, #2b2d31); }
#cdocs header b { font-size: 14px; } #cdocs header .sp { flex: 1; }
#cdocs nav { display: flex; gap: 2px; padding: 6px 14px 0; border-bottom: 1px solid var(--line, #2b2d31); }
#cdocs nav button { background: transparent; color: var(--dim, #8b8f94); border: 1px solid transparent; border-bottom: 0; border-radius: 3px 5px 0 0; padding: 5px 14px; cursor: pointer; font: inherit; }
#cdocs nav button.on { background: var(--bg, #0e0f11); color: var(--text, #d1d3d7); border-color: var(--line, #2b2d31); }
#cdocs main { flex: 1; overflow: auto; padding: 12px 18px 22px; background: var(--bg, #0e0f11); border-radius: 0 0 8px 8px; line-height: 1.5; }
#cdocs h3 { margin: 16px 0 6px; font-size: 13px; letter-spacing: .04em; text-transform: uppercase; color: var(--accent, #5b8fd0); } #cdocs h3:first-child { margin-top: 2px; }
#cdocs p { margin: 6px 0; max-width: 78ch; }
#cdocs code, #cdocs pre { font: 12px Cascadia Mono, Consolas, monospace; background: #1d1f22; border: 1px solid var(--line, #2b2d31); border-radius: 3px; padding: 0 4px; }
#cdocs pre { padding: 6px 9px; margin: 6px 0; white-space: pre-wrap; overflow-x: auto; }
#cdocs table { border-collapse: collapse; width: 100%; margin: 6px 0 10px; } #cdocs td, #cdocs th { text-align: left; padding: 4px 8px; border-bottom: 1px solid var(--line, #2b2d31); vertical-align: top; }
#cdocs th { color: var(--dim, #8b8f94); font-weight: 500; font-size: 11px; text-transform: uppercase; letter-spacing: .04em; }
#cdocs .tag { font: 10px Cascadia Mono, Consolas, monospace; border: 1px solid var(--line, #2b2d31); border-radius: 3px; padding: 0 6px; color: var(--dim, #8b8f94); margin-left: 6px; } #cdocs .tag.h { border-color: #67542d; color: #c9a04e; } #cdocs .tag.t { border-color: #375d54; color: #3da57f; }
#cdocs .ex { border: 1px solid var(--line, #2b2d31); border-radius: 4px; padding: 8px 12px; margin: 8px 0; background: var(--panel, #161719); } #cdocs .ex b { display: block; margin-bottom: 2px; } #cdocs .ex .row { display: flex; gap: 6px; margin-top: 6px; }
#cdocs button.b { background: #1d1f22; color: var(--text, #d1d3d7); border: 1px solid var(--line, #2b2d31); border-radius: 3px; padding: 3px 10px; cursor: pointer; font: inherit; } #cdocs button.b:hover { border-color: var(--accent, #5b8fd0); }
#cdocs input.q { width: 100%; box-sizing: border-box; padding: 6px 9px; background: #1d1f22; color: var(--text, #d1d3d7); border: 1px solid var(--line, #2b2d31); border-radius: 3px; font: inherit; margin-bottom: 8px; }
#cdocs details { border-bottom: 1px solid var(--line, #2b2d31); padding: 3px 0; } #cdocs summary { cursor: pointer; padding: 3px 0; } #cdocs summary .id { font: 12px Cascadia Mono, Consolas, monospace; color: var(--accent, #5b8fd0); margin-right: 8px; }
#cdocs .cat { margin: 14px 0 2px; font-size: 11px; letter-spacing: .06em; text-transform: uppercase; color: var(--dim, #8b8f94); }
#cdocs .dim { color: var(--dim, #8b8f94); } #cdocs .long { white-space: pre-wrap; color: var(--dim, #8b8f94); font-size: 12px; margin: 6px 0; max-width: 90ch; }
#cdocs td.k { font: 12px Cascadia Mono, Consolas, monospace; white-space: nowrap; cursor: default; } #cdocs.ins td.k.fn { cursor: pointer; color: var(--accent, #5b8fd0); }
`;

function el(tag, props, ...kids) {
  const e = Object.assign(document.createElement(tag), props || {});
  for (const k of kids) if (k != null) e.append(k);
  return e;
}

/** text with `code` spans */
function rich(text) {
  const f = document.createDocumentFragment();
  text.split('`').forEach((part, i) => f.append(i % 2 ? el('code', { textContent: part }) : document.createTextNode(part)));
  return f;
}

export async function loadDocs() { return load(); }
/** The popup's building blocks, shared with the strategy documentation (btdocs.js): one stylesheet, one set of helpers. */
export function ensureStyle() { if (!document.getElementById('cdocs-style')) document.head.append(el('style', { id: 'cdocs-style', textContent: CSS })); }
export { el, rich, copy };

async function load() {
  if (DOC) return DOC;
  const r = await fetch('/api/composites/docs');
  if (!r.ok) throw new Error(`the documentation could not be loaded (${r.status})`);
  DOC = await r.json();
  return DOC;
}

function copy(text, btn) {
  const done = () => { const o = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => { btn.textContent = o; }, 1200); };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, done); else done();
}

function guide(d) {
  const f = document.createDocumentFragment();
  for (const s of d.guide) { f.append(el('h3', { textContent: s.title })); for (const p of s.paragraphs) f.append(el('p', {}, rich(p))); }
  return f;
}

function functions(d, opts) {
  const f = document.createDocumentFragment();
  f.append(el('h3', { textContent: 'Functions' }));
  f.append(el('p', { className: 'dim' }, rich('Windows (`s`) are in seconds, or ticks with a `t` after the number: `roll(x, 500t)`. Orange = reads data from after its own time (hindsight): not allowed in a composite.')));
  const t = el('table', {}, el('tr', {}, el('th', { textContent: 'Function' }), el('th', { textContent: 'What it does' })));
  for (const fn of d.functions) {
    const k = el('td', { className: `k${fn.causal ? ' fn' : ''}`, textContent: fn.sig, title: fn.causal && opts.onInsert ? 'click to insert' : '' });
    if (fn.causal && opts.onInsert) k.onclick = () => opts.onInsert(fn.name + '(');
    k.append(el('span', { className: `tag ${fn.causal ? '' : 'h'}`, textContent: fn.causal ? 'causal' : 'hindsight' }));
    if (fn.windowed) k.append(el('span', { className: 'tag t', textContent: 's or Nt', title: 'the window may be in seconds or in ticks (prints)' }));
    t.append(el('tr', {}, k, el('td', { textContent: fn.doc })));
  }
  f.append(t);
  f.append(el('h3', { textContent: 'Builtins' }));
  const b = el('table', {}, el('tr', {}, el('th', { textContent: 'Name' }), el('th', { textContent: 'Meaning' })));
  for (const x of d.builtins) { const k = el('td', { className: `k${opts.onInsert ? ' fn' : ''}`, textContent: x.name }); if (opts.onInsert) k.onclick = () => opts.onInsert(x.name); b.append(el('tr', {}, k, el('td', { textContent: x.doc }))); }
  f.append(b);
  f.append(el('h3', { textContent: 'Operators' }));
  f.append(el('p', {}, rich('`+  -  *  /`, unary `-`, and brackets, with the usual precedence. A blank stays blank; `a / 0` is blank. Indicators: `id`, `id.output`, `id{param=value}`.')));
  return f;
}

function examples(d, opts) {
  const f = document.createDocumentFragment();
  f.append(el('p', { className: 'dim' }, 'Each of these is checked to build against the indicators that ship with the terminal.'));
  for (const x of d.examples) {
    const row = el('div', { className: 'row' });
    const c = el('button', { className: 'b', textContent: 'Copy' }); c.onclick = () => copy(x.expr, c); row.append(c);
    if (opts.onUse) { const u = el('button', { className: 'b', textContent: 'Use in the editor' }); u.onclick = () => { opts.onUse(x.expr, x.title); close(); }; row.append(u); }
    f.append(el('div', { className: 'ex' }, el('b', { textContent: x.title }), el('pre', { textContent: x.expr }), el('div', { className: 'dim', textContent: x.note }), row));
  }
  return f;
}

function indicators(d, opts) {
  const f = document.createDocumentFragment();
  const q = el('input', { className: 'q', type: 'text', placeholder: `Search ${d.indicators.length} indicators by id, name, category or text…`, spellcheck: false });
  const list = el('div');
  const draw = () => {
    const s = q.value.trim().toLowerCase(), terms = s.split(/\s+/).filter(Boolean);
    list.textContent = '';
    const cats = new Map();
    for (const i of d.indicators) {
      const hay = `${i.id} ${i.name} ${i.category} ${i.doc} ${i.long} ${(i.composite && i.composite.expr) || ''}`.toLowerCase();
      if (!terms.every((t) => hay.includes(t))) continue;
      const c = i.category || 'Other'; if (!cats.has(c)) cats.set(c, []); cats.get(c).push(i);
    }
    if (!cats.size) list.append(el('p', { className: 'dim', textContent: 'No indicator matches.' }));
    for (const [c, arr] of cats) {
      list.append(el('div', { className: 'cat', textContent: c }));
      for (const i of arr) {
        const det = el('details', {}, el('summary', {}, el('span', { className: 'id', textContent: i.id }), i.name, el('span', { className: 'tag', textContent: i.unit || (i.pane === 'price' ? 'price' : '') })));
        if (s) det.open = arr.length === 1;
        if (i.composite) det.append(el('pre', { textContent: i.composite.expr }), el('p', { className: 'dim', textContent: `Composite · uses ${i.composite.deps.join(', ') || 'price only'} · ${i.composite.windowed ? `windowed, ${i.composite.step_s} s grid` : 'point by point'}` }));
        det.append(el('p', {}, rich(i.doc || '')));
        if (i.long) det.append(el('div', { className: 'long', textContent: i.long }));
        const outs = i.outputs.map((o) => (i.outputs.length > 1 ? `${i.id}.${o.key}` : i.id) + (o.label && o.label !== i.name ? `  (${o.label})` : ''));
        det.append(el('p', {}, el('span', { className: 'dim', textContent: i.outputs.length > 1 ? 'Outputs: ' : 'Output: ' }), outs.join('   ·   ')));
        if (i.params.length) {
          const t = el('table', {}, el('tr', {}, el('th', { textContent: 'Parameter' }), el('th', { textContent: 'Default' }), el('th', { textContent: 'Range / options' })));
          for (const p of i.params) {
            const range = p.kind === 'select' ? p.options.map((o) => `${o[0]}${o[1] !== o[0] ? ` (${o[1]})` : ''}`).join(', ') : p.kind === 'bool' ? 'on / off' : [p.min != null ? `≥ ${p.min}` : '', p.max != null ? `≤ ${p.max}` : ''].filter(Boolean).join('  ');
            t.append(el('tr', {}, el('td', { className: 'k', textContent: p.key, title: p.label }), el('td', { className: 'k', textContent: String(p.default) }), el('td', { textContent: range })));
          }
          det.append(t);
        }
        const bar = el('div', { className: 'row', style: 'display:flex;gap:6px' });
        const ex = i.params.length ? `${i.id}{${i.params[0].key}=${i.params[0].default}}` : i.id;
        const cp = el('button', { className: 'b', textContent: 'Copy id' }); cp.onclick = () => copy(i.id, cp); bar.append(cp);
        if (i.params.length) { const c2 = el('button', { className: 'b', textContent: 'Copy with a parameter' }); c2.onclick = () => copy(ex, c2); bar.append(c2); }
        if (opts.onInsert) { const ins = el('button', { className: 'b', textContent: 'Insert into the expression' }); ins.onclick = () => opts.onInsert(i.outputs.length > 1 ? `${i.id}.${i.outputs[0].key}` : i.id); bar.append(ins); }
        det.append(bar);
        list.append(det);
      }
    }
  };
  q.value = opts.search || ''; q.oninput = draw; draw();
  f.append(q, list);
  return f;
}

const TABS = [['guide', 'Guide', guide], ['functions', 'Functions & windows', functions], ['examples', 'Examples', examples], ['indicators', 'Indicators', indicators]];
let onKey = null;

export function onKeyHandler(h) { if (onKey) document.removeEventListener('keydown', onKey, true); onKey = h; if (h) document.addEventListener('keydown', h, true); }
export function close() {
  const b = document.getElementById('cdocs-back'); if (b) b.remove();
  if (onKey) { document.removeEventListener('keydown', onKey, true); onKey = null; }
}

export async function openCompositeDocs(opts = {}) {
  close();
  ensureStyle();
  const back = el('div', { id: 'cdocs-back' }), box = el('div', { id: 'cdocs' });
  back.setAttribute('data-keep-popover', '');                  // opened from the Indicators menu: clicking in here must not close the menu (and the unsaved composite in it)
  if (opts.onInsert) box.classList.add('ins');
  const x = el('button', { className: 'b', title: 'close (Esc)' }); x.append(icon('x')); x.onclick = close;
  const main = el('main', { textContent: 'Loading…' });
  const nav = el('nav');
  box.append(el('header', {}, el('b', { textContent: 'Composite indicators: documentation' }), el('span', { className: 'dim', textContent: 'build an indicator from other indicators' }), el('span', { className: 'sp' }), x), nav, main);
  back.append(box);
  back.addEventListener('mousedown', (e) => { if (e.target === back) close(); });
  onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); close(); } };
  document.addEventListener('keydown', onKey, true);
  document.body.append(back);
  let d;
  try { d = await load(); } catch (e) { main.textContent = String(e.message || e); return; }
  const show = (name) => {
    for (const b of nav.children) b.classList.toggle('on', b.dataset.tab === name);
    const t = TABS.find((r) => r[0] === name) || TABS[0];
    main.textContent = ''; main.append(t[2](d, opts)); main.scrollTop = 0;
  };
  for (const [k, label] of TABS) { const b = el('button', { textContent: label }); b.dataset.tab = k; b.onclick = () => show(k); nav.append(b); }
  show(opts.tab || 'guide');
}
