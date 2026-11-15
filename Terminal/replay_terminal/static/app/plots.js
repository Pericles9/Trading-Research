// The relationship-plots page (opened from a chart's "Relate" button, in its own browser tab). The server (plotting/) computes everything with the same indicator engine the chart
// uses and returns a Plotly figure plus its caption and statistics; this page holds the controls, redraws on every change and keeps its whole state in the URL.
const $ = (s, el = document) => el.querySelector(s);
const mk = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); for (const k of kids) e.append(k); return e; };
const j = async (u, o) => { const r = await fetch(u, o); const t = await r.json().catch(() => ({ error: `HTTP ${r.status}` })); if (!r.ok) throw new Error(t.error || `HTTP ${r.status}`); return t; };
const b64 = { enc: (o) => btoa(unescape(encodeURIComponent(JSON.stringify(o)))), dec: (s) => JSON.parse(decodeURIComponent(escape(atob(s)))) };

let META = null, lastInput = null;
const S = { events: [], session: 'all', step: 10, lag: 0, useClock: false, ranges: [], cards: [] };     // the whole page state (also in the URL)
const CTX = (() => { try { const p = new URLSearchParams(location.search).get('ctx'); return p ? b64.dec(p) : null; } catch { return null; } })();
let pending = 0;
const busy = (d) => { pending = Math.max(0, pending + d); $('#bar').classList.toggle('on', pending > 0); };

// ---------------------------------------------------------------------------------------------------------- state <-> URL
const save = () => { const o = { ...S, cards: S.cards.map((c) => ({ id: c.id, view: c.view, opts: c.opts })) }; try { history.replaceState(null, '', `${location.pathname}?s=${encodeURIComponent(b64.enc(o))}${CTX ? `&ctx=${encodeURIComponent(new URLSearchParams(location.search).get('ctx'))}` : ''}`); } catch { /* a very long state: skip */ } };
const loadState = () => {
  const p = new URLSearchParams(location.search).get('s');
  if (p) { try { Object.assign(S, b64.dec(p)); S.cards.forEach((c) => { c.el = null; }); return true; } catch { /* fall through to the context */ } }
  return false;
};

// ---------------------------------------------------------------------------------------------------------- shared controls
const evName = (e) => `${e[0]}:${e[1]}`;
function drawEvents() {
  const box = $('#events'); box.textContent = '';
  S.events.forEach((e, i) => box.append(mk('span', { className: 'chip ev' }, evName(e), mk('b', { textContent: '×', title: 'remove', onclick: () => { S.events.splice(i, 1); drawEvents(); changed(); } }))));
  if (!S.events.length) box.append(mk('span', { className: 'dim small', textContent: 'no events yet' }));
}
function addEvent(text) {
  const m = text.trim().toUpperCase().match(/^([A-Z.\-]+)[\s:]+(\d{4}-\d{2}-\d{2})$/);
  if (!m) { status('events are written TICKER:YYYY-MM-DD', true); return false; }
  if (!S.events.some((e) => e[0] === m[1] && e[1] === m[2])) S.events.push([m[1], m[2]]);
  return true;
}
function drawRanges() {
  const box = $('#ranges'); box.textContent = '';
  S.ranges.forEach((r, i) => {
    const ex = mk('input', { type: 'text', value: r.expr || '', placeholder: 'expression', size: 10 }); ex.setAttribute('list', 'exprs'); ex.onfocus = () => { lastInput = ex; };
    const lo = mk('input', { type: 'number', value: r.lo ?? '', placeholder: 'min', step: 'any', style: 'width:60px' }), hi = mk('input', { type: 'number', value: r.hi ?? '', placeholder: 'max', step: 'any', style: 'width:60px' });
    const upd = () => { r.expr = ex.value; r.lo = lo.value === '' ? null : +lo.value; r.hi = hi.value === '' ? null : +hi.value; changed(); };
    ex.onchange = lo.onchange = hi.onchange = upd;
    box.append(mk('div', { className: 'row' }, ex, lo, hi, mk('button', { className: 'p', textContent: '×', onclick: () => { S.ranges.splice(i, 1); drawRanges(); changed(); } })));
  });
}
function status(t, bad = false) { const s = $('#status'); s.textContent = t; s.style.color = bad ? '#ef5b57' : ''; }

// ---------------------------------------------------------------------------------------------------------- expression help and chips
const insert = (text) => {
  const t = lastInput; if (!t) { navigator.clipboard?.writeText(text); status(`copied: ${text}`); return; }
  if (t.tagName === 'TEXTAREA') t.value = (t.value.trim() ? t.value.trim() + '\n' : '') + text; else t.value = text;
  t.dispatchEvent(new Event('change')); t.focus();
};
function drawHelp() {
  const h = $('#help'); h.textContent = '';
  const mkChips = (title, arr, cls = '') => { const d = mk('div', {}, mk('div', { className: 'dim small', textContent: title })); for (const x of arr) d.append(mk('span', { className: `chip ${cls}`, textContent: x.t, title: x.title || '', onclick: () => insert(x.t) })); return d; };
  h.append(mkChips('builtins', META.builtins.map((b) => ({ t: b, title: { price: 'last print', mid: 'quote midpoint', spread_bps: 'quoted spread in bp of mid', tod: 'hours since 04:00' }[b] }))));
  const fd = mk('div', {}, mk('div', { className: 'dim small', textContent: 'transforms (orange = uses data from after its own time: hindsight)' }));
  for (const f of META.functions) fd.append(mk('span', { className: `chip ${f.causal ? '' : 'h'}`, textContent: f.sig, title: f.doc, onclick: () => insert(f.sig) }));
  h.append(fd);
  const cats = {}; for (const i of META.indicators) (cats[i.category || 'other'] ||= []).push(i);
  const det = mk('details', {}, mk('summary', { className: 'dim small', textContent: `indicators (${META.indicators.length})` }));
  for (const [c, arr] of Object.entries(cats).sort()) {
    const d = mk('div', {}, mk('div', { className: 'dim small', textContent: c }));
    for (const i of arr) d.append(mk('span', { className: 'chip', textContent: i.id, title: `${i.name}\noutputs: ${i.outputs.join(', ')}`, onclick: () => insert(i.id) }));
    det.append(d);
  }
  h.append(det);
  const dl = $('#exprs'); dl.textContent = '';
  for (const t of [...META.builtins, ...META.indicators.flatMap((i) => [i.id, ...(i.outputs.length > 1 ? i.outputs.map((o) => `${i.id}.${o}`) : [])]), ...META.functions.map((f) => f.sig), 'fwd(price, 60)', 'ret(price, 30)', 'log(spread_bps)']) dl.append(new Option(t));
  for (const k of ['color', 'facet']) { const d = $(`#suggest-${k}`); d.textContent = ''; for (const t of META.choices[k].suggest) d.append(new Option(t)); }
}
function drawMine() {
  const box = $('#mine'); if (!CTX || !(CTX.inds || []).length) return; box.textContent = ''; box.classList.remove('dim');
  for (const i of CTX.inds) box.append(mk('span', { className: 'chip', textContent: i.expr, title: i.label || '', onclick: () => insert(i.expr) }));
}

// ---------------------------------------------------------------------------------------------------------- one plot card
let nextId = 1;
const EXPR_LIST = new Set(['vars', 'xs', 'ys']);
const ADVANCED = new Set(['max_points', 'seed', 'boot', 'marginals', 'logx', 'logy', 'bins', 'min_n', 'step_s', 'standardise']);
function defaultOpts(view) { const v = META.views.find((x) => x.name === view); const o = {}; for (const [k, d] of Object.entries(v.defaults)) o[k] = d; return o; }

function drawCard(c) {
  const v = META.views.find((x) => x.name === c.view);
  if (!c.el) {
    c.el = mk('div', { className: 'card' });
    $('#cards').append(c.el);
  }
  c.el.textContent = '';
  const sel = mk('select'); for (const x of META.views) sel.add(new Option(x.name, x.name, false, x.name === c.view));
  sel.onchange = () => { c.view = sel.value; c.opts = { ...defaultOpts(c.view), ...carry(c.opts, c.view) }; drawCard(c); changed(c); };
  c.busyEl = mk('span', { className: 'busy' });
  const head = mk('div', { className: 'ch' }, sel, mk('span', { className: 'q', textContent: v.question }), c.busyEl,
    mk('button', { className: 'p', textContent: '⟳', title: 'redraw', onclick: () => draw(c) }),
    mk('button', { className: 'p', textContent: 'PNG', title: 'save this plot as PNG', onclick: () => c.figEl && Plotly.downloadImage(c.figEl, { format: 'png', scale: 2, filename: `${c.view}_${c.hash || ''}` }) }),
    mk('button', { className: 'p', textContent: '⧉', title: 'duplicate this plot', onclick: () => { const d = newCard(c.view, JSON.parse(JSON.stringify(c.opts))); drawCard(d); draw(d); } }),
    mk('button', { className: 'p', textContent: '×', title: 'remove', onclick: () => { c.el.remove(); S.cards = S.cards.filter((x) => x !== c); save(); } }));
  const opts = mk('div', { className: 'opts' }), adv = mk('div', { className: 'opts adv' });
  for (const [k, d] of Object.entries(v.defaults)) (ADVANCED.has(k) ? adv : opts).append(optionField(c, v, k, d));
  const more = mk('details', { className: 'more' }, mk('summary', { className: 'dim small', textContent: 'more options' }), adv);
  c.figEl = mk('div', { className: 'fig' }); c.capEl = mk('div', { className: 'cap', hidden: true }); c.statEl = mk('details', { className: 'stats', hidden: true });
  c.el.append(head, opts, ...(adv.children.length ? [more] : []), c.figEl, c.capEl, c.statEl);
}
const carry = (old, view) => { const v = META.views.find((x) => x.name === view); const o = {}; for (const k of Object.keys(v.defaults)) if (old[k] !== undefined && old[k] !== null && ['x', 'y', 'color', 'facet', 'fits', 'vars', 'xs', 'ys'].includes(k)) o[k] = old[k]; return o; };

function optionField(c, v, k, d) {
  const cur = c.opts[k] ?? d, ch = META.choices[k], isExpr = v.keys.includes(k) && k !== 'color' && k !== 'facet';
  const wrap = mk('div', { className: typeof d === 'boolean' ? 'o bool' : 'o' }, mk('span', { textContent: k + (isExpr && d === null ? ' *' : '') }));
  const set = (val) => { c.opts[k] = val; changed(c); };
  if (ch && ch.multi) {
    const box = mk('div', { className: 'multi' }); const on = new Set(Array.isArray(cur) ? cur : [cur]);
    for (const m of ch.multi) { const cb = mk('input', { type: 'checkbox', checked: on.has(m) }); cb.onchange = () => { cb.checked ? on.add(m) : on.delete(m); set([...ch.multi.filter((x) => on.has(x))]); }; box.append(mk('label', {}, cb, ' ' + m)); }
    wrap.append(box);
  } else if (ch && ch.one) {
    const s = mk('select'); for (const m of ch.one) s.add(new Option(m, m, false, m === cur)); s.onchange = () => set(s.value); wrap.append(s);
  } else if (EXPR_LIST.has(k)) {
    const t = mk('textarea', { value: Array.isArray(cur) ? cur.join('\n') : (cur || ''), placeholder: 'one expression per line', spellcheck: false });
    t.onfocus = () => { lastInput = t; }; t.onchange = () => set(t.value.split(/[\n;]/).map((s) => s.trim()).filter(Boolean)); wrap.append(t);
  } else if (typeof d === 'boolean') {
    const cb = mk('input', { type: 'checkbox', checked: !!cur }); cb.onchange = () => set(cb.checked); wrap.append(cb);
  } else if (typeof d === 'number') {
    const n = mk('input', { type: 'number', value: cur, step: 'any', style: 'width:100px' }); n.onchange = () => set(+n.value); wrap.append(n);
  } else {
    const t = mk('input', { type: 'text', value: cur ?? '', spellcheck: false, placeholder: isExpr ? 'expression' : '' });
    if (isExpr) t.setAttribute('list', 'exprs'); else if (ch && ch.suggest) t.setAttribute('list', `suggest-${k}`);
    t.onfocus = () => { lastInput = t; }; t.onchange = () => set(t.value.trim() || null); wrap.append(t);
  }
  return wrap;
}

function newCard(view, opts) { const c = { id: nextId++, view, opts: opts || defaultOpts(view), el: null }; S.cards.push(c); return c; }

// ---------------------------------------------------------------------------------------------------------- drawing
const timers = new Map();
function changed(c) {
  save();
  if (c) { clearTimeout(timers.get(c.id)); timers.set(c.id, setTimeout(() => draw(c), 450)); }
  else for (const k of S.cards) { clearTimeout(timers.get(k.id)); timers.set(k.id, setTimeout(() => draw(k), 450)); }
}
function body(c) {
  const ranges = {}; for (const r of S.ranges) if (r.expr) ranges[r.expr] = [r.lo, r.hi];
  return { events: S.events.map(evName), session: S.session, step: S.step, lag: S.lag, until: S.useClock && CTX && CTX.clock != null ? CTX.clock : null, ranges, view: c.view, opts: c.opts };
}
async function draw(c) {
  if (!c.el) return;
  if (c.ctrl) c.ctrl.abort(); const ctrl = (c.ctrl = new AbortController()); const t0 = performance.now(); busy(1);
  const tick = setInterval(() => { c.busyEl.textContent = `computing ${((performance.now() - t0) / 1000).toFixed(1)} s`; }, 100);
  try {
    const r = await fetch('/api/plot', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body(c)), signal: ctrl.signal });
    const t = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
    if (!r.ok) throw new Error(t.detail ? `${t.error}: ${t.detail}` : t.error || `HTTP ${r.status}`);
    const fig = t.figure, m = t.meta; c.hash = m.hash;
    c.figEl.textContent = ''; c.figEl.classList.remove('err');
    const layout = { ...fig.layout, autosize: true, width: undefined };
    await Plotly.react(c.figEl, fig.data, layout, { responsive: true, displaylogo: false });
    c.capEl.hidden = false; c.capEl.innerHTML = m.caption;
    c.statEl.hidden = false; c.statEl.textContent = ''; c.statEl.append(mk('summary', { className: 'dim small', textContent: `numbers behind this plot (n = ${m.n.toLocaleString()}, ${m.compute_ms} ms)` }), mk('pre', { textContent: JSON.stringify(m.stats, null, 1) }));
    status(`${S.events.length} event${S.events.length === 1 ? '' : 's'} · ${S.session} · ${S.step} s grid${S.useClock ? ' · as of the replay clock' : ''}`);
  } catch (e) {
    if (e.name === 'AbortError') return;
    c.figEl.textContent = ''; c.figEl.append(mk('div', { className: 'err', textContent: e.message })); c.capEl.hidden = true; c.statEl.hidden = true;
  } finally { clearInterval(tick); if (c.ctrl === ctrl) c.busyEl.textContent = ''; busy(-1); }
}

// ---------------------------------------------------------------------------------------------------------- start
async function start() {
  META = await j('/api/plots/meta');
  drawHelp(); drawMine();
  if (!loadState()) {
    if (CTX && CTX.events) S.events = CTX.events.map((e) => [e[0], e[1]]);
    if (CTX && CTX.clock != null && CTX.replay) { S.useClock = true; }
    const first = (CTX && CTX.inds && CTX.inds[0] && CTX.inds[0].expr) || 'spread_bps';
    const second = (CTX && CTX.inds && CTX.inds[1] && CTX.inds[1].expr) || null;
    const a = newCard('regplot', { ...defaultOpts('regplot'), x: first, y: 'fwd(price, 60)', fits: ['ols'], color: 'time' });
    const b = newCard('binned', { ...defaultOpts('binned'), x: first, y: 'fwd(price, 60)' });
    if (second) newCard('leadlag', { ...defaultOpts('leadlag'), x: first, y: second });
    S.session = 'rth'; void a; void b;
  }
  S.cards.forEach((c, i) => { c.id = nextId++; if (!c.opts) c.opts = defaultOpts(c.view); c.opts = { ...defaultOpts(c.view), ...c.opts }; });
  $('#session').value = S.session; $('#step').value = String(S.step); $('#lag').value = S.lag;
  if (CTX && CTX.clock != null) { $('#clockRow').hidden = false; $('#clockNote').hidden = false; $('#useClock').checked = !!S.useClock; $('#clockTxt').textContent = CTX.clockText || ''; }
  drawEvents(); drawRanges(); S.cards.forEach(drawCard); S.cards.forEach(draw);
  $('#evIn').onkeydown = (e) => { if (e.key === 'Enter') { if (addEvent(e.target.value)) { e.target.value = ''; drawEvents(); changed(); } } };
  $('#evAll').onclick = async () => {
    const d = (S.events[0] || [])[1]; if (!d) { status('add one event first (its date is used)', true); return; }
    try { const r = await j(`/api/events?date=${d}&in_scope=1`); for (const ev of (r.events || []).slice(0, 40)) S.events.some((e) => e[0] === ev.ticker && e[1] === d) || S.events.push([ev.ticker, d]); S.events = S.events.slice(0, 40); drawEvents(); changed(); } catch (e) { status(e.message, true); }
  };
  $('#session').onchange = (e) => { S.session = e.target.value; changed(); };
  $('#step').onchange = (e) => { S.step = +e.target.value; changed(); };
  $('#lag').onchange = (e) => { S.lag = Math.max(0, +e.target.value || 0); changed(); };
  $('#useClock').onchange = (e) => { S.useClock = e.target.checked; changed(); };
  $('#addRange').onclick = () => { S.ranges.push({ expr: '', lo: null, hi: null }); drawRanges(); };
  $('#addCard').onclick = () => { const c = newCard('regplot', { ...defaultOpts('regplot'), x: (CTX && CTX.inds && CTX.inds[0] && CTX.inds[0].expr) || 'spread_bps', y: 'fwd(price, 60)' }); drawCard(c); save(); draw(c); };
  $('#copyUrl').onclick = () => { save(); navigator.clipboard?.writeText(location.href); status('link copied'); };
}
start().catch((e) => { document.body.prepend(mk('div', { className: 'err', textContent: `could not start: ${e.message}` })); });
