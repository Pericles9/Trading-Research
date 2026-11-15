// The relationship-plots page (opened from a chart's "Relate" button, in its own browser tab).
// Row 1: the terminal's own chart engine with its indicators | the plot. Row 2: every option (data and crop, the plot's options, the reading of the plot).
// The server (plotting/) computes with the same indicator engine as the chart and returns a Plotly figure with its caption and numbers; the page keeps its whole state in the URL.
import { ChartEngine, DEFAULT_THEME } from '../engine/chart.js';
import { openCompositeDocs } from './compdocs.js';

const $ = (s, el = document) => el.querySelector(s);
const mk = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); for (const k of kids) e.append(k); return e; };
const j = async (u, o) => { const r = await fetch(u, o); const t = await r.json().catch(() => ({ error: `HTTP ${r.status}` })); if (!r.ok) throw Object.assign(new Error(t.detail ? `${t.error}: ${t.detail}` : t.error || `HTTP ${r.status}`), { status: r.status }); return t; };
const b64 = { enc: (o) => btoa(unescape(encodeURIComponent(JSON.stringify(o)))), dec: (s) => JSON.parse(decodeURIComponent(escape(atob(s)))) };
const P2 = (n) => String(n).padStart(2, '0');
const hms = (ms) => { if (ms == null) return ''; const s = Math.round(ms / 1000) + 4 * 3600; return `${P2(Math.floor(s / 3600))}:${P2(Math.floor(s % 3600 / 60))}:${P2(s % 60)}`; };
const parseHMS = (t) => { t = (t || '').trim(); if (!t) return null; const m = t.match(/^(\d{1,2}):(\d{2})(?::(\d{2}))?$/); if (!m) return NaN; return ((+m[1]) * 3600 + (+m[2]) * 60 + (+(m[3] || 0)) - 4 * 3600) * 1000; };
const HOUR = 3600000, RTH0 = 5.5 * HOUR, RTH1 = 12 * HOUR, DAY = 16 * HOUR;

let META = null, SPECS = new Map(), lastInput = null, engine = null, chartTok = 0, nextId = 1;
const S = { events: [], chartEvent: 0, session: 'all', step: 10, lag: 0, useClock: false, stopCrop: false, crop: null, ranges: [], inds: [], cards: [], active: null, mode: 'dots', regime: { on: true, combine: 'all', confirm_s: 0, hold_s: 0, conds: [] } };
const CTX = (() => { try { const p = new URLSearchParams(location.search).get('ctx'); return p ? b64.dec(p) : null; } catch { return null; } })();
let pending = 0;
const busy = (d) => { pending = Math.max(0, pending + d); $('#bar').classList.toggle('on', pending > 0); };
const status = (t, bad = false) => { const s = $('#status'); s.textContent = t; s.style.color = bad ? '#ef5b57' : ''; };

// ---------------------------------------------------------------------------------------------------------- state <-> URL
const save = () => {
  const o = { ...S, cards: S.cards.map((c) => ({ id: c.id, view: c.view, opts: c.opts })) };
  try { history.replaceState(null, '', `${location.pathname}?s=${encodeURIComponent(b64.enc(o))}${CTX ? `&ctx=${encodeURIComponent(new URLSearchParams(location.search).get('ctx'))}` : ''}`); } catch { /* a very long state: skip */ }
};
const loadState = () => { const p = new URLSearchParams(location.search).get('s'); if (!p) return false; try { Object.assign(S, b64.dec(p)); return true; } catch { return false; } };

// ---------------------------------------------------------------------------------------------------------- the chart (the terminal's engine) and its indicators
const spec = (id) => SPECS.get(id);
const exprOf = (a, out) => {
  const s = spec(a.id); if (!s) return null;
  const pr = (s.params || []).filter((p) => a.params && a.params[p.key] !== undefined && String(a.params[p.key]) !== String(p.default) && /^[A-Za-z0-9_.\-]+$/.test(String(a.params[p.key]))).map((p) => `${p.key}=${a.params[p.key]}`);
  if (a.lagMs) pr.push(`lag=${a.lagMs}`);
  return `${s.id}${out ? `.${out}` : ''}${pr.length ? `{${pr.join(',')}}` : ''}`;
};
const chartExprs = () => S.inds.flatMap((a) => { const s = spec(a.id); if (!s) return []; const outs = (s.outputs || []).map((o) => o.key); return outs.length <= 1 ? [{ expr: exprOf(a), label: s.name }] : outs.map((o) => ({ expr: exprOf(a, o), label: `${s.name}: ${o}` })); });

function applyInds() { if (engine) engine.x.setIndicators(S.inds, SPECS); drawInds(); drawMine(); }

async function loadChart() {
  const ev = S.events[S.chartEvent]; if (!ev || !engine) return;
  const tok = ++chartTok;
  let meta;
  try { meta = await j(`/api/day?ticker=${ev[0]}&date=${ev[1]}`); } catch (e) { $('#chartStatus').textContent = `could not open ${ev[0]} ${ev[1]}: ${e.message}`; return; }
  if (tok !== chartTok) return;
  engine.clockMs = null; engine.startMs = null;
  await engine.setDay(meta);
  applyReplay(); engine.x.setIndicators(S.inds, SPECS); syncBand(); shadeRegime();
}
function applyReplay() {
  if (!engine) return;
  if (CTX && CTX.clock != null && S.useClock) { engine.setReplay(true); engine.setClock(CTX.clock, { jump: true }); } else engine.setReplay(false);
}
const syncBand = () => { if (!engine) return; const c = S.crop; engine.x.setBand(c ? { t0: c[0] ?? 0, t1: c[1] ?? DAY } : null); };

function initChart() {
  engine = new ChartEngine($('#chartHost'), {
    condName: () => '',
    onStatus: (s) => { $('#chartStatus').textContent = `${S.events[S.chartEvent] ? S.events[S.chartEvent].join(' ') : ''} | ${s.replay ? 'REPLAY' : 'hindsight'} | ${s.mode} ${Math.round(s.drawn)} marks`; },
  });
  engine.theme = { ...DEFAULT_THEME, buy: '#2fbf8f', sell: '#ef5b57', up: '#2fbf8f', down: '#ef5b57', bid: '#2fbf8f', ask: '#ef5b57', dotSize: 2, quoteWidth: 1 };
  engine.setConfig({ mode: S.mode === 'dots' ? 'dots' : 'candles', barSeconds: S.mode === 'dots' ? 60 : +S.mode, quotes: true, volume: true, autoY: true });
  engine.x.bandOn = true;
  engine.x.onBand = (b, final) => setCrop(b ? [b.t0, b.t1] : null, { final, fromChart: true });
  window.__engine = engine;
}

// ---------------------------------------------------------------------------------------------------------- the crop
function setCrop(c, { final = true, fromChart = false } = {}) {
  S.crop = c && (c[0] != null || c[1] != null) ? [c[0], c[1]] : null;
  $('#cropFrom').value = S.crop ? hms(S.crop[0]) : ''; $('#cropTo').value = S.crop ? hms(S.crop[1]) : '';
  if (!fromChart) syncBand();
  if (final) { save(); changed(); }
}
function cropFromInputs() {
  const a = parseHMS($('#cropFrom').value), b = parseHMS($('#cropTo').value);
  if (Number.isNaN(a) || Number.isNaN(b)) { status('times are written HH:MM:SS (Eastern)', true); return; }
  if (a != null && b != null && b <= a) { status('the crop must end after it starts', true); return; }
  setCrop(a == null && b == null ? null : [a, b]);
}

// ---------------------------------------------------------------------------------------------------------- the regime (when the plots read, from an indicator)
const KIND_LABEL = { states: 'is one of these states', range: 'value is in these bands', z: 'rolling z-score is in these bands', pctile: 'rolling percentile (0-100) is in these bands' };
const indOf = (expr) => { const m = (expr || '').trim().match(/^([A-Za-z_][A-Za-z0-9_]*)(?:\.([A-Za-z_][A-Za-z0-9_]*))?/); if (!m) return null; const i = META.indicators.find((x) => x.id === m[1]); return i ? { ind: i, out: m[2] || i.outputs[0] } : null; };
const stateInfo = (expr) => { const o = indOf(expr); if (!o || (expr.trim().match(/^[^{]*[+\-*/(]/))) return null; const si = META.states && META.states[o.ind.id]; return si && si[o.out] ? { ...si[o.out], id: o.ind.id } : null; };
function parseBands(text) {
  const out = [], num = /^[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?$/;
  for (const raw of String(text || '').split(/[;,]/).map((t) => t.trim()).filter(Boolean)) {
    let m;
    if ((m = raw.match(/^>=?\s*(\S+)$/)) && num.test(m[1])) out.push([+m[1], null]);
    else if ((m = raw.match(/^<=?\s*(\S+)$/)) && num.test(m[1])) out.push([null, +m[1]]);
    else if (raw.includes('..')) { const [a, b] = raw.split('..').map((t) => t.trim()); if ((a && !num.test(a)) || (b && !num.test(b))) return { err: `'${raw}' is not lo..hi` }; out.push([a ? +a : null, b ? +b : null]); }
    else return { err: `'${raw}': write a band as lo..hi, >x or <x` };
  }
  return { bands: out };
}
function condIssue(c) {
  if (!(c.expr || '').trim()) return 'needs an expression';
  if (c.kind === 'states') return (c.states || []).length ? null : 'tick at least one state';
  const p = parseBands(c.text); if (p.err) return p.err; if (!p.bands.length) return 'give at least one band, e.g. >1.5  or  -1..1';
  return null;
}
function activeRegime() {
  const R = S.regime; if (!R || !R.on) return null;
  const conds = R.conds.filter((c) => !condIssue(c)).map((c) => c.kind === 'states' ? { expr: c.expr.trim(), kind: 'states', states: c.states, invert: !!c.invert }
    : { expr: c.expr.trim(), kind: c.kind, bands: parseBands(c.text).bands, ...(c.kind === 'range' ? {} : c.unit === 'prints' ? { window_ticks: Math.max(2, Math.round(+c.window_n || 500)) } : { window_s: Math.round((+c.window_min || 30) * 60) }), invert: !!c.invert });
  return conds.length ? { conditions: conds, combine: R.combine, confirm_s: +R.confirm_s || 0, hold_s: +R.hold_s || 0 } : null;
}
function newCond() {
  const ce = chartExprs()[0], expr = (ce && ce.expr) || '', si = stateInfo(expr);
  return si ? { expr, kind: 'states', states: [], text: '', window_min: 30, invert: false } : { expr, kind: 'z', states: [], text: '>1', window_min: 30, invert: false };
}
function drawRegime() {
  const R = S.regime, box = $('#regConds'); box.textContent = '';
  R.conds.forEach((c, i) => {
    const issue = condIssue(c), upd = () => { drawRegime(); regimeChanged(); };
    const ex = mk('input', { type: 'text', value: c.expr || '', placeholder: 'indicator or expression', spellcheck: false }); ex.setAttribute('list', 'exprs'); ex.onfocus = () => { lastInput = ex; };
    ex.onchange = () => { c.expr = ex.value.trim(); if (c.kind === 'states' && !stateInfo(c.expr)) { /* free-form state numbers still work */ } upd(); };
    const kind = mk('select'); for (const k of Object.keys(KIND_LABEL)) kind.add(new Option(KIND_LABEL[k], k, false, k === c.kind));
    kind.onchange = () => { c.kind = kind.value; if (c.kind !== 'states' && !c.text) c.text = c.kind === 'pctile' ? '>80' : '>1'; upd(); };
    const inv = mk('input', { type: 'checkbox', checked: !!c.invert }); inv.onchange = () => { c.invert = inv.checked; upd(); };
    const row3 = mk('div', { className: 'row' });
    if (c.kind === 'states') {
      const si = stateInfo(c.expr), vals = si ? si.values : [0, 1, 2, 3];
      if (!si) row3.append(mk('span', { className: 'dim small', textContent: 'state values:' }));
      for (const v of vals) {
        const cb = mk('input', { type: 'checkbox', checked: (c.states || []).includes(v) }); cb.onchange = () => { const on = new Set(c.states || []); cb.checked ? on.add(v) : on.delete(v); c.states = [...on].sort((a, b) => a - b); upd(); };
        row3.append(mk('label', { className: 'cb' }, cb, ` ${si && si.names && si.names[String(v)] ? `${si.names[String(v)]} (${v})` : v}`));
      }
    } else {
      const t = mk('input', { type: 'text', value: c.text || '', placeholder: c.kind === 'pctile' ? '>80   or   0..20; 90..' : '>1.5   or   -1..1; 2..', spellcheck: false, title: 'bands of the value that count as in: lo..hi (either end may be blank), >x, <x. Several, separated by ; = in any of them' });
      t.onchange = () => { c.text = t.value; upd(); }; row3.append(t);
      if (c.kind !== 'range') {
        const ticks = c.unit === 'prints';
        const w = mk('input', { type: 'number', value: ticks ? (c.window_n ?? 500) : (c.window_min ?? 30), min: ticks ? 2 : 1, step: ticks ? 50 : 5, style: 'width:64px', title: ticks ? 'trailing window: the last N prints' : 'trailing window' });
        w.onchange = () => { if (ticks) c.window_n = Math.max(2, Math.round(+w.value || 500)); else c.window_min = Math.max(1, +w.value || 30); upd(); };
        const u = mk('select', { title: 'window in minutes, or in prints (ticks): the last N prints, whatever time they span' }); u.add(new Option('min', 'min', false, !ticks)); u.add(new Option('prints', 'prints', false, ticks));
        u.onchange = () => { c.unit = u.value; upd(); };
        row3.append(mk('span', { className: 'dim small', textContent: 'window' }), w, u);
      }
    }
    box.append(mk('div', { className: 'cond' }, mk('div', { className: 'row' }, ex, mk('span', { className: 'x', textContent: '×', title: 'remove this condition', onclick: () => { R.conds.splice(i, 1); upd(); } })),
      mk('div', { className: 'row' }, kind, mk('label', { className: 'cb' }, inv, ' not')), row3, ...(issue ? [mk('div', { className: 'bad', textContent: issue + ' (not used until fixed)' })] : [])));
  });
  $('#regOn').checked = !!R.on; $('#regCombine').value = R.combine; $('#regConfirm').value = R.confirm_s; $('#regHold').value = R.hold_s;
}
let regTok = 0, regLast = null;
function regimeChanged() { save(); changed(); }
function shadeRegime() {
  if (!engine) return;
  const ev = S.events[S.chartEvent], r = regLast && ev ? regLast.events[`${ev[0]} ${ev[1]}`] : null;
  engine.x.setRegions(r ? r.episodes : null, regLast ? regLast.total.text : '');
}
async function refreshRegime() {
  const rg = activeRegime(), tok = ++regTok, sum = $('#regSummary'), eps = $('#regEps');
  if (!rg || !S.events.length) { regLast = null; shadeRegime(); sum.className = 'small dim'; sum.textContent = rg ? 'add an event' : 'no regime: the plots read the whole crop'; eps.textContent = ''; return; }
  busy(1); sum.className = 'small dim'; sum.textContent = 'working out when the regime holds…';
  try {
    const r = await j('/api/regime', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...common(), regime: rg }) });
    if (tok !== regTok) return;
    regLast = r; shadeRegime();
    const T = r.total, per = Object.entries(r.events), blank = per.reduce((a, [, v]) => a + v.n_blank, 0);
    sum.className = 'small'; sum.textContent = '';
    sum.append(mk('div', { textContent: `In the regime for ${(100 * T.coverage).toFixed(1)}% of the window · ${T.episodes} episode${T.episodes === 1 ? '' : 's'} · ${T.n_on.toLocaleString()} of ${T.n_window.toLocaleString()} grid points` + (blank ? ` · ${blank.toLocaleString()} could not be judged (indicator still warming up, or a halt)` : '') }));
    if (per.length > 1) sum.append(mk('div', { className: 'dim', textContent: per.map(([k, v]) => `${k} ${(100 * v.coverage).toFixed(0)}% (${v.episodes})`).join(' · ') }));
    if (T.hindsight) sum.append(mk('div', { className: 'h', textContent: 'This regime uses a hindsight transform (z, rank or fwd): it describes the day, it is not something known at the time.' }));
    if (!T.n_on) sum.append(mk('div', { className: 'h', textContent: 'The regime is never on in this window: the plots will have no rows. Loosen a band or a state.' }));
    eps.textContent = '';
    const ev = S.events[S.chartEvent], mine = ev ? r.events[`${ev[0]} ${ev[1]}`] : null;
    if (mine && mine.episodes.length) {
      eps.append(mk('div', { className: 'dim small', textContent: `episodes on the chart (${ev[0]} ${ev[1]}); click one to crop to it` }));
      mine.episodes.slice(0, 60).forEach(([a, b]) => eps.append(mk('span', { className: 'chip ep', textContent: `${hms(a)}–${hms(b)} · ${Math.max(1, Math.round((b - a) / 60000))} min`, onclick: () => setCrop([a, b]) })));
      if (mine.episodes.length > 60) eps.append(mk('span', { className: 'dim small', textContent: ` … and ${mine.episodes.length - 60} more` }));
    }
  } catch (e) { if (tok === regTok) { regLast = null; shadeRegime(); sum.className = 'small'; sum.textContent = ''; sum.append(mk('span', { className: 'err', style: 'padding:0', textContent: e.message })); } } finally { busy(-1); }
}

// ---------------------------------------------------------------------------------------------------------- shared controls
const evName = (e) => `${e[0]}:${e[1]}`;
function drawEvents() {
  const box = $('#events'); box.textContent = '';
  S.events.forEach((e, i) => box.append(mk('span', { className: 'chip ev' }, evName(e), mk('b', { textContent: '×', title: 'remove', onclick: () => { S.events.splice(i, 1); S.chartEvent = Math.min(S.chartEvent, Math.max(0, S.events.length - 1)); drawEvents(); loadChart(); changed(); } }))));
  if (!S.events.length) box.append(mk('span', { className: 'dim small', textContent: 'no events yet' }));
  const sel = $('#chartEvent'); sel.textContent = ''; S.events.forEach((e, i) => sel.add(new Option(evName(e), String(i), false, i === S.chartEvent)));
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
    const lo = mk('input', { type: 'number', value: r.lo ?? '', placeholder: 'min', step: 'any', style: 'width:64px' }), hi = mk('input', { type: 'number', value: r.hi ?? '', placeholder: 'max', step: 'any', style: 'width:64px' });
    const upd = () => { r.expr = ex.value; r.lo = lo.value === '' ? null : +lo.value; r.hi = hi.value === '' ? null : +hi.value; changed(); };
    ex.onchange = lo.onchange = hi.onchange = upd;
    box.append(mk('div', { className: 'row' }, ex, lo, hi, mk('button', { className: 'p', textContent: '×', onclick: () => { S.ranges.splice(i, 1); drawRanges(); changed(); } })));
  });
}

// ---------------------------------------------------------------------------------------------------------- chart indicators (add, remove, every parameter, lag)
function paramField(a, p) {
  const set = (v) => { a.params[p.key] = v; applyInds(); save(); };
  const cur = a.params[p.key] ?? p.default;
  if (p.kind === 'select') { const s = mk('select'); for (const [v, t] of p.options) s.add(new Option(t, v, false, String(v) === String(cur))); s.onchange = () => set(s.value); return s; }
  if (p.kind === 'bool') { const c = mk('input', { type: 'checkbox', checked: !!cur }); c.onchange = () => set(c.checked); return c; }
  const n = mk('input', { type: 'number', value: cur, step: p.step || 'any', style: 'width:84px' }); if (p.min != null) n.min = p.min; if (p.max != null) n.max = p.max; n.onchange = () => set(p.kind === 'int' ? Math.round(+n.value) : +n.value); return n;
}
function drawInds() {
  const box = $('#inds'); box.textContent = '';
  if (!S.inds.length) box.append(mk('div', { className: 'dim small', textContent: 'none yet' }));
  S.inds.forEach((a, i) => {
    const s = spec(a.id); if (!s) return;
    const sum = mk('summary', {}, mk('span', { className: 'sw', style: `background:${a.color || s.color}` }), mk('span', { textContent: s.name }), mk('span', { className: 'rm', textContent: '×', title: 'remove from the chart', onclick: (e) => { e.preventDefault(); S.inds.splice(i, 1); applyInds(); save(); } }));
    const body = mk('div', { className: 'ip' });
    for (const p of s.params || []) body.append(mk('div', { className: 'row' }, mk('label', { textContent: p.label || p.key, title: p.doc || '', style: 'min-width:120px' }), paramField(a, p)));
    const lag = mk('input', { type: 'number', value: a.lagMs || 0, min: 0, step: 100, style: 'width:84px' }); lag.onchange = () => { a.lagMs = Math.max(0, +lag.value || 0); applyInds(); save(); };
    body.append(mk('div', { className: 'row' }, mk('label', { textContent: 'lag (ms)', style: 'min-width:120px', title: 'pipeline latency applied to this indicator' }), lag));
    box.append(mk('details', { className: 'indrow' }, sum, body));
  });
}
function drawIndAdd() {
  const sel = $('#indAdd'); sel.textContent = ''; const cats = {};
  for (const s of SPECS.values()) (cats[s.category || 'other'] ||= []).push(s);
  for (const [c, arr] of Object.entries(cats).sort()) { const g = mk('optgroup', { label: c }); for (const s of arr) g.append(new Option(s.name, s.id)); sel.append(g); }
}

// ---------------------------------------------------------------------------------------------------------- expression help and chips
const insert = (text) => {
  const t = lastInput; if (!t) { navigator.clipboard?.writeText(text); status(`copied: ${text}`); return; }
  if (t.tagName === 'TEXTAREA') t.value = (t.value.trim() ? t.value.trim() + '\n' : '') + text; else t.value = text;
  t.dispatchEvent(new Event('change')); t.focus();
};
function drawHelp() {
  const h = $('#help'); h.textContent = '';
  h.append(mk('button', { className: 'p', id: 'compDocs', textContent: 'Composite docs ?', title: 'documentation: the expression language, windows in seconds or ticks (500t), examples, every indicator', onclick: () => openCompositeDocs({ tab: 'functions' }) }));
  const bd = mk('div', {}, mk('div', { className: 'dim small', textContent: 'builtins' }));
  for (const b of META.builtins) bd.append(mk('span', { className: 'chip', textContent: b, title: { price: 'last print', mid: 'quote midpoint', spread_bps: 'quoted spread in bp of mid', tod: 'hours since 04:00' }[b] || '', onclick: () => insert(b) }));
  h.append(bd);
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
  const box = $('#mine'); box.textContent = ''; const ce = chartExprs();
  if (!ce.length) { box.className = 'small dim'; box.textContent = '(add indicators to the chart; their outputs appear here as expressions)'; return; }
  box.className = 'small';
  for (const i of ce) box.append(mk('span', { className: 'chip', textContent: i.expr, title: i.label || '', onclick: () => insert(i.expr) }));
}

// ---------------------------------------------------------------------------------------------------------- plot cards: tabs on the right of row 1, options in row 2
const EXPR_LIST = new Set(['vars', 'xs', 'ys']);
const defaultOpts = (view) => { const v = META.views.find((x) => x.name === view); const o = {}; for (const [k, d] of Object.entries(v.defaults)) o[k] = d; return o; };
const carry = (old, view) => { const v = META.views.find((x) => x.name === view); const o = {}; for (const k of Object.keys(v.defaults)) if (old[k] !== undefined && old[k] !== null && ['x', 'y', 'color', 'facet', 'fits', 'vars', 'xs', 'ys'].includes(k)) o[k] = old[k]; return o; };
const newCard = (view, opts) => { const c = { id: nextId++, view, opts: opts || defaultOpts(view) }; S.cards.push(c); return c; };
const card = () => S.cards.find((c) => c.id === S.active) || S.cards[0];

function drawTabs() {
  const box = $('#tabs'); box.textContent = '';
  S.cards.forEach((c, i) => {
    box.append(mk('div', { className: `tab ${c.id === S.active ? 'on' : ''}`, onclick: () => activate(c.id) }, mk('span', { textContent: `${i + 1} · ${c.view}` }), (c.busyEl = mk('span', { className: 'busy' })),
      mk('span', { className: 'x', textContent: '×', title: 'remove this plot', onclick: (e) => { e.stopPropagation(); removeCard(c); } })));
  });
  box.append(mk('button', { className: 'p', textContent: '+ plot', style: 'margin: 0 0 3px 6px', onclick: () => { const ce = chartExprs(); const c = newCard('regplot', { ...defaultOpts('regplot'), x: (ce[0] && ce[0].expr) || 'spread_bps', y: 'fwd(price, 60)' }); activate(c.id); } }));
}
function removeCard(c) { if (S.cards.length <= 1) { status('keep at least one plot', true); return; } S.cards = S.cards.filter((x) => x !== c); if (S.active === c.id) S.active = S.cards[0].id; drawTabs(); drawOpts(); showResp(card()); save(); }
function activate(id) { S.active = id; drawTabs(); drawOpts(); const c = card(); if (c.resp && !c.stale) showResp(c); else draw(c); save(); }

function drawOpts() {
  const c = card(), v = META.views.find((x) => x.name === c.view), box = $('#opts'); box.textContent = '';
  const sel = mk('select'); for (const x of META.views) sel.add(new Option(x.name, x.name, false, x.name === c.view));
  sel.onchange = () => { c.view = sel.value; c.opts = { ...defaultOpts(c.view), ...carry(c.opts, c.view) }; drawTabs(); drawOpts(); changed(c); };
  box.append(mk('h4', { textContent: 'Plot options' }), mk('div', { className: 'row' }, sel,
    mk('button', { className: 'p', textContent: '⟳ redraw', onclick: () => draw(c) }),
    mk('button', { className: 'p', textContent: 'PNG', title: 'save this plot as PNG', onclick: () => window.Plotly && c.resp && Plotly.downloadImage($('#figHost'), { format: 'png', scale: 2, filename: `${c.view}_${(c.resp && c.resp.meta.hash) || ''}` }) }),
    mk('button', { className: 'p', textContent: '⧉ duplicate', onclick: () => { const d = newCard(c.view, JSON.parse(JSON.stringify(c.opts))); activate(d.id); } })));
  box.append(mk('div', { className: 'qline dim', textContent: v.question }), mk('div', { className: 'qline small dim', textContent: `If wrong, it looks like: ${v.failure}` }));
  const grid = mk('div', { className: 'opts' });
  for (const [k, d] of Object.entries(v.defaults)) grid.append(optionField(c, v, k, d));
  box.append(grid);
  if (v.doc) box.append(mk('div', { className: 'dim small', style: 'margin-top:10px', textContent: v.doc }));
}
function optionField(c, v, k, d) {
  const cur = c.opts[k] ?? d, ch = META.choices[k], isExpr = v.keys.includes(k) && k !== 'color' && k !== 'facet';
  const wrap = mk('div', { className: `o ${typeof d === 'boolean' ? 'bool' : ''} ${EXPR_LIST.has(k) || (ch && ch.multi) ? 'wide' : ''}` }, mk('span', { textContent: k + (isExpr && d === null ? ' *' : '') }));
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
    const n = mk('input', { type: 'number', value: cur, step: 'any' }); n.onchange = () => set(+n.value); wrap.append(n);
  } else {
    const t = mk('input', { type: 'text', value: cur ?? '', spellcheck: false, placeholder: isExpr ? 'expression' : '' });
    if (isExpr) t.setAttribute('list', 'exprs'); else if (ch && ch.suggest) t.setAttribute('list', `suggest-${k}`);
    t.onfocus = () => { lastInput = t; }; t.onchange = () => set(t.value.trim() || null); wrap.append(t);
  }
  return wrap;
}

// ---------------------------------------------------------------------------------------------------------- drawing
const timers = new Map();
function changed(c) {
  save();
  if (c) { c.stale = true; clearTimeout(timers.get('c')); timers.set('c', setTimeout(() => draw(c), 450)); return; }
  S.cards.forEach((k) => { k.stale = true; }); clearTimeout(timers.get('c')); timers.set('c', setTimeout(() => draw(card()), 450));
  clearTimeout(timers.get('r')); timers.set('r', setTimeout(refreshRegime, 350));
}
function common() {
  const ranges = {}; for (const r of S.ranges) if (r.expr) ranges[r.expr] = [r.lo, r.hi];
  return { events: S.events.map(evName), session: S.session, step: S.step, lag: S.lag, until: S.useClock && CTX && CTX.clock != null ? CTX.clock : null, ranges, crop: S.crop, stop_at_crop: S.stopCrop };
}
function body(c) { return { ...common(), regime: activeRegime(), view: c.view, opts: c.opts }; }
const figLayout = (c, fig) => { const keep = ['matrix', 'forest', 'rolling'].includes(c.view); return { ...fig.layout, autosize: true, width: undefined, height: keep ? fig.layout.height : undefined }; };
function showResp(c) {
  const host = $('#figHost'), rd = $('#reading');
  if (!c || !c.resp) {
    try { Plotly.purge(host); } catch { /* nothing drawn yet */ }
    host.textContent = ''; host.append(mk('div', { className: c && c.err ? 'err' : 'ph', textContent: c && c.err ? c.err : 'drawing…' }));
    rd.className = 'dim small'; rd.textContent = c && c.err ? c.err : 'draw a plot to see its caption and numbers here'; return;
  }
  const { figure: fig, meta: m } = c.resp;
  if (!host._fullLayout) host.textContent = '';                       // a placeholder or error is in there: clear it. A live plot is updated in place (clearing its nodes would leave Plotly updating nothing)
  Plotly.react(host, fig.data, figLayout(c, fig), { responsive: true, displaylogo: false });
  rd.className = ''; rd.textContent = '';
  rd.append(mk('div', { className: 'cap', innerHTML: m.caption }));
  rd.append(mk('details', { className: 'stats' }, mk('summary', { className: 'dim small', textContent: `numbers behind this plot (n = ${m.n.toLocaleString()}, ${m.compute_ms} ms)` }), mk('pre', { textContent: JSON.stringify(m.stats, null, 1) })));
}
async function draw(c) {
  if (!c) return;
  if (c.ctrl) c.ctrl.abort(); const ctrl = (c.ctrl = new AbortController()); const t0 = performance.now(); busy(1); c.err = null;
  if (c.id === S.active && !c.resp) showResp(c);
  const tick = setInterval(() => { if (c.busyEl) c.busyEl.textContent = `${((performance.now() - t0) / 1000).toFixed(1)} s`; }, 100);
  try {
    const r = await fetch('/api/plot', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body(c)), signal: ctrl.signal });
    const t = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
    if (!r.ok) throw new Error(t.detail ? `${t.error}: ${t.detail}` : t.error || `HTTP ${r.status}`);
    c.resp = t; c.stale = false;
    status(`${S.events.length} event${S.events.length === 1 ? '' : 's'} · ${S.session} · ${S.step} s grid${S.crop ? ` · crop ${hms(S.crop[0])}–${hms(S.crop[1])}` : ''}${activeRegime() ? ' · regime' : ''}${S.useClock ? ' · as of the replay clock' : ''}`);
  } catch (e) { if (e.name === 'AbortError') { clearInterval(tick); busy(-1); return; } c.err = e.message; c.resp = null; }
  clearInterval(tick); if (c.busyEl && c.ctrl === ctrl) c.busyEl.textContent = ''; busy(-1);
  if (c.id === S.active) showResp(c);
}

// ---------------------------------------------------------------------------------------------------------- start
async function start() {
  META = await j('/api/plots/meta');
  const sp = await j('/api/indicators'); SPECS = new Map(sp.indicators.map((s) => [s.id, s]));
  drawHelp(); drawIndAdd(); initChart();
  if (!loadState()) {
    if (CTX && CTX.events) S.events = CTX.events.map((e) => [e[0], e[1]]);
    if (CTX && CTX.ind_state) S.inds = CTX.ind_state.map((a) => ({ ...a }));
    if (CTX && CTX.mode) S.mode = CTX.mode;
    if (CTX && CTX.clock != null && CTX.replay) S.useClock = true;
    S.session = 'rth';
  }
  const ce = chartExprs(), first = (ce[0] && ce[0].expr) || 'spread_bps', second = (ce[1] && ce[1].expr) || null;
  if (!S.cards.length) {
    newCard('regplot', { ...defaultOpts('regplot'), x: first, y: 'fwd(price, 60)', fits: ['ols'], color: 'time' });
    newCard('binned', { ...defaultOpts('binned'), x: first, y: 'fwd(price, 60)' });
    if (second) newCard('leadlag', { ...defaultOpts('leadlag'), x: first, y: second });
  }
  S.cards.forEach((c) => { c.id = nextId++; c.opts = { ...defaultOpts(c.view), ...(c.opts || {}) }; });
  S.active = (S.cards.find((c) => c.id === S.active) || S.cards[0]).id;
  $('#session').value = S.session; $('#step').value = String(S.step); $('#lag').value = S.lag; $('#stopCrop').checked = !!S.stopCrop; $('#chartMode').value = S.mode;
  if (CTX && CTX.clock != null) { $('#clockRow').hidden = false; $('#useClock').checked = !!S.useClock; $('#clockTxt').textContent = CTX.clockText || ''; }
  S.regime = { on: true, combine: 'all', confirm_s: 0, hold_s: 0, conds: [], ...(S.regime || {}) };
  drawEvents(); drawRanges(); drawInds(); drawMine(); drawTabs(); drawOpts(); drawRegime();
  if (S.crop) { $('#cropFrom').value = hms(S.crop[0]); $('#cropTo').value = hms(S.crop[1]); }
  await loadChart(); draw(card()); refreshRegime();

  $('#evIn').onkeydown = (e) => { if (e.key === 'Enter' && addEvent(e.target.value)) { e.target.value = ''; drawEvents(); changed(); } };
  $('#evAll').onclick = async () => {
    const d = (S.events[0] || [])[1]; if (!d) { status('add one event first (its date is used)', true); return; }
    try { const r = await j(`/api/events?date=${d}&in_scope=1`); for (const ev of (r.events || []).slice(0, 40)) S.events.some((e) => e[0] === ev.ticker && e[1] === d) || S.events.push([ev.ticker, d]); S.events = S.events.slice(0, 40); drawEvents(); changed(); } catch (e) { status(e.message, true); }
  };
  $('#chartEvent').onchange = (e) => { S.chartEvent = +e.target.value; loadChart(); save(); refreshRegime(); };
  $('#chartMode').onchange = (e) => { S.mode = e.target.value; engine.setConfig({ mode: S.mode === 'dots' ? 'dots' : 'candles', barSeconds: S.mode === 'dots' ? 60 : +S.mode }); save(); };
  $('#bLog').onclick = (e) => { const on = !engine.cfg.log; engine.setConfig({ log: on }); e.target.classList.toggle('on', on); };
  $('#bFit').onclick = () => engine.fitData(); $('#bSess').onclick = () => engine.fitSession();
  $('#bView').onclick = () => setCrop([Math.max(0, Math.round(engine.view.x0)), Math.min(DAY, Math.round(engine.view.x1))]);
  $('#bClear').onclick = () => setCrop(null);
  $('#cropFrom').onchange = $('#cropTo').onchange = cropFromInputs;
  document.querySelectorAll('[data-crop]').forEach((b) => { b.onclick = () => setCrop({ pre: [0, RTH0], rth: [RTH0, RTH1], post: [RTH1, DAY], first30: [RTH0, RTH0 + 0.5 * HOUR] }[b.dataset.crop]); });
  $('#addCond').onclick = () => { S.regime.conds.push(newCond()); S.regime.on = true; drawRegime(); regimeChanged(); };
  $('#clearCond').onclick = () => { S.regime.conds = []; drawRegime(); regimeChanged(); };
  $('#regOn').onchange = (e) => { S.regime.on = e.target.checked; regimeChanged(); };
  $('#regCombine').onchange = (e) => { S.regime.combine = e.target.value; regimeChanged(); };
  $('#regConfirm').onchange = (e) => { S.regime.confirm_s = Math.max(0, +e.target.value || 0); regimeChanged(); };
  $('#regHold').onchange = (e) => { S.regime.hold_s = Math.max(0, +e.target.value || 0); regimeChanged(); };
  $('#stopCrop').onchange = (e) => { S.stopCrop = e.target.checked; changed(); };
  $('#session').onchange = (e) => { S.session = e.target.value; changed(); };
  $('#step').onchange = (e) => { S.step = +e.target.value; changed(); };
  $('#lag').onchange = (e) => { S.lag = Math.max(0, +e.target.value || 0); changed(); };
  $('#useClock').onchange = (e) => { S.useClock = e.target.checked; applyReplay(); changed(); };
  $('#addRange').onclick = () => { S.ranges.push({ expr: '', lo: null, hi: null }); drawRanges(); };
  $('#indAddBtn').onclick = () => { const s = SPECS.get($('#indAdd').value); if (!s) return; S.inds.push({ key: `${s.id}-${Date.now()}`, id: s.id, params: Object.fromEntries((s.params || []).map((p) => [p.key, p.default])), lagMs: 0, color: s.color }); applyInds(); save(); };
  $('#copyUrl').onclick = () => { save(); navigator.clipboard?.writeText(location.href); status('link copied'); };
  window.addEventListener('resize', () => { try { Plotly.Plots.resize($('#figHost')); } catch { /* not drawn yet */ } });
}
start().catch((e) => { document.body.prepend(mk('div', { className: 'err', textContent: `could not start: ${e.message}` })); });
