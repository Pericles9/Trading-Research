// The strategy library (/backtest#library): an overview of every strategy with its newest saved run (one row each, any tier or one tier), and per strategy (#library/<id>) its saved
// backtest runs and the user's own notes, status, tags and log. Everything typed here is saved on the server
// (user/strategy_library.json, atomic, with the previous version kept as .bak) as it is typed, and flushed before the page changes or closes: nothing here needs a Save button or a re-run.
import { icon, button as iconBtn } from './icons.js';
import { bestFor, bestTag, loadBest } from './best.js';
const $ = (s, el = document) => el.querySelector(s);
const mk = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); for (const k of kids) e.append(k); return e; };
const sg = (v, d = 1) => (v == null || !Number.isFinite(v) ? '–' : `${v >= 0 ? '+' : ''}${v.toFixed(d)}`);
const cl = (v) => (v == null ? '' : v > 0 ? 'pos' : v < 0 ? 'neg' : '');
const usd = (v) => (v == null ? '–' : `${v >= 0 ? '+' : '-'}$${Math.abs(v).toFixed(2)}`);
const when = (t) => (t ? new Date(t * 1000).toLocaleString() : '');
const api = async (u, method = 'GET', body, keep = false) => {
  const r = await fetch(u, { method, keepalive: keep, ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }) });
  const t = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
  if (!r.ok) throw new Error(t.detail ? `${t.error}: ${t.detail}` : t.error || `HTTP ${r.status}`);
  return t;
};

let LIST = null, CUR = null, ENV = null, OVERVIEW = null;        // the strategy list, the strategy on show, the page hooks, the overview's redraw while it is on show
const SAVERS = new Set();
const filt = { q: '', status: '', onlyRuns: false };

/** A debounced saver for one field. touch() marks it changed; flush() sends it now (keep: survives a closing page). Its indicator says unsaved / saving / saved <time> / NOT SAVED: reason. */
function saver(ind, send) {
  let t = null, dirty = false, chain = Promise.resolve();
  const s = {
    touch(delay = 700) { dirty = true; ind.textContent = 'unsaved…'; ind.className = 'saved'; clearTimeout(t); t = setTimeout(() => s.flush(), delay); },
    flush(keep = false) {
      clearTimeout(t);
      if (!dirty) return chain;
      dirty = false; ind.textContent = 'saving…';
      chain = chain.then(() => send(keep)).then(() => { if (!dirty) { ind.textContent = `saved ${new Date().toLocaleTimeString()}`; ind.className = 'saved'; } },
        (e) => { dirty = true; ind.textContent = `NOT SAVED: ${e.message}`; ind.className = 'saved bad'; });
      return chain;
    },
  };
  SAVERS.add(s);
  return s;
}
const flushAll = (keep = false) => Promise.all([...SAVERS].map((s) => s.flush(keep)));
window.addEventListener('beforeunload', () => { flushAll(true); });
document.addEventListener('visibilitychange', () => { if (document.hidden) flushAll(true); });

// ---------------------------------------------------------------- the list (left)
async function loadList() {
  [LIST] = await Promise.all([api('/api/backtest/library'), loadBest()]);
}
function match(s, q) {
  if (!q) return true;
  const hay = [s.id, s.name, s.category, s.doc, s.verdict, ...(s.tags || [])].join(' ').toLowerCase();
  return q.toLowerCase().split(/\s+/).filter(Boolean).every((w) => hay.includes(w));
}
const shown = () => LIST.strategies.filter((s) => match(s, filt.q) && (!filt.status || (filt.status === '-' ? !s.status : s.status === filt.status)) && (!filt.onlyRuns || s.n_runs || s.n_single));
function drawList() {
  const side = ENV.side; side.textContent = '';
  const q = mk('input', { type: 'text', placeholder: 'search: name, tag, category, note…', value: filt.q, spellcheck: false });
  const st = mk('select'); st.add(new Option('any status', '')); st.add(new Option('no status yet', '-'));
  for (const s of LIST.statuses) st.add(new Option(s, s)); st.value = filt.status;
  const only = mk('label', { className: 'dim small', style: 'display:flex;gap:6px;align-items:center;margin-bottom:4px' }, mk('input', { type: 'checkbox', checked: filt.onlyRuns }), 'only strategies with saved runs');
  q.oninput = () => { filt.q = q.value; drawItems(); }; st.onchange = () => { filt.status = st.value; drawItems(); }; only.firstChild.onchange = () => { filt.onlyRuns = only.firstChild.checked; drawItems(); };
  const box = mk('div', { id: 'lslist' });
  side.append(mk('a', { href: '#library', className: `lsall${CUR ? '' : ' on'}`, textContent: 'All strategies: latest results' }), q, st, only, box);
  const drawItems = () => {
    box.textContent = '';
    const rows = shown();
    if (OVERVIEW) OVERVIEW();
    if (!rows.length) box.append(mk('div', { className: 'dim small', textContent: 'no strategy matches' }));
    let cat = null;
    for (const s of rows.sort((a, b) => (a.category > b.category ? 1 : a.category < b.category ? -1 : a.name.localeCompare(b.name)))) {
      if (s.category !== cat) { cat = s.category; box.append(mk('div', { className: 'lcat', textContent: cat })); }
      const d = mk('div', { className: `ls${CUR === s.id ? ' on' : ''}` });
      d.append(mk('div', { className: 't' }, mk('b', { textContent: s.name }), ...(bestFor('strategy', s.id) ? [bestTag(bestFor('strategy', s.id))] : []), ...(s.status ? [mk('span', { className: `st ${s.status}`, textContent: s.status })] : [])));
      d.append(mk('div', { className: 'h', textContent: [s.offered ? '' : 'not offered', `${s.n_runs} run${s.n_runs === 1 ? '' : 's'}`, s.n_starred ? `${s.n_starred} starred` : '', s.has_notes || s.n_entries ? 'notes' : ''].filter(Boolean).join(' · ') }));
      if (s.latest) d.append(mk('div', { className: 'small' }, mk('span', { className: 'dim', textContent: `latest ${s.latest.tier}: ` }), mk('span', { className: cl(s.latest.mean_net_bp), textContent: `${sg(s.latest.mean_net_bp)} bp` }), mk('span', { className: 'dim', textContent: ` (n ${s.latest.n}, ${s.latest.n_events} ev)` })));
      if (s.verdict) d.append(mk('div', { className: 'small dim', textContent: s.verdict }));
      d.onclick = () => { location.hash = `library/${s.id}`; };
      box.append(d);
    }
  };
  drawItems();
}

// ---------------------------------------------------------------- the strategy (right)
// ---------------------------------------------------------------- the overview (every strategy, one row, its newest saved run)
const TIERS = [['any', 'any tier'], ['dev', 'dev sample'], ['full', 'full tier'], ['adhoc', 'ad-hoc event list'], ['single', 'single-event chart runs']];
const ov = { tier: 'any', key: 'last_tried', dir: -1 };
const day = (t) => (t ? new Date(t * 1000).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }) : '');
const ciTxt = (r) => (!r || !r.n ? '' : r.ci_lo == null ? 'one ticker' : `[${sg(r.ci_lo, 0)}, ${sg(r.ci_hi, 0)}]`);
const pct = (v) => (v == null ? '–' : `${(100 * v).toFixed(0)}%`);
const chg = (r) => (!r ? '' : (r.changed.length ? r.changed.map(([a, b]) => `${a}=${b}`).join(' ') : 'defaults'));
const ctlTxt = (r) => (!r || r.control_p_ge == null ? '' : `null ${sg(r.control_null_mean)} bp · p ${r.control_p_ge.toFixed(2)}`);
const kindTxt = (r) => (!r ? '' : [r.kind, r.label].filter(Boolean).join(' · '));

/** The columns: k = sort key, h = header, v(s, r) = the value sorted on, t(s, r) = the text (default: v), node = a custom cell. r is the strategy's newest run of the chosen tier. */
const OVCOLS = [
  { k: 'name', h: 'strategy', l: 1, v: (s) => s.name, node: (s) => mk('span', {}, mk('a', { href: `#library/${s.id}`, title: `${s.id}: open its page (every run, notes, log)` }, mk('b', { textContent: s.name })), mk('div', { className: 'dim small', textContent: s.category })) },
  { k: 'status', h: 'status', l: 1, v: (s) => s.status || '', node: (s) => (s.status ? mk('span', { className: `st ${s.status}`, textContent: s.status }) : mk('span', { className: 'dim', textContent: '–' })) },
  { k: 'last_tried', h: 'last tried', l: 1, v: (s) => s.recent?.last_tried ?? null, t: (s) => day(s.recent?.last_tried) || 'never', title: 'the newest saved run of any kind, chart runs included' },
  { k: 'hash', h: 'latest run', l: 1, v: (s, r) => r?.hash ?? null, node: (s, r) => (r ? mk('span', {}, mk('a', { href: `#${r.hash}`, textContent: r.hash, title: 'open this run on the Runs tab' }), ' ', mk('span', { className: `badge ${r.tier}`, textContent: r.tier })) : mk('span', { className: 'dim', textContent: s.n_runs || s.n_single ? 'none of this tier' : 'not run yet' })) },
  { k: 'n_events', h: 'events', v: (s, r) => r?.n_events ?? null, t: (s, r) => r?.n_events ?? '' },
  { k: 'n', h: 'n trades', v: (s, r) => r?.n ?? null, t: (s, r) => r?.n ?? '' },
  { k: 'mean_net_bp', h: 'mean net bp', v: (s, r) => r?.mean_net_bp ?? null, t: (s, r) => (r ? sg(r.mean_net_bp) : ''), cls: (s, r) => cl(r?.mean_net_bp) },
  { k: 'mean_net_cents', h: 'mean net ¢/sh', v: (s, r) => r?.mean_net_cents ?? null, t: (s, r) => (r ? sg(r.mean_net_cents, 2) : ''), cls: (s, r) => cl(r?.mean_net_cents), title: 'the same mean in cents per share (D19: costs in both units)' },
  { k: 'ci_lo', h: '95% CI (by ticker)', v: (s, r) => r?.ci_lo ?? null, t: (s, r) => ciTxt(r), title: '95% bootstrap interval of the mean net bp, resampled by ticker (D38)' },
  { k: 'median_net_bp', h: 'median', v: (s, r) => r?.median_net_bp ?? null, t: (s, r) => (r ? sg(r.median_net_bp) : '') },
  { k: 'win_share', h: 'win', v: (s, r) => r?.win_share ?? null, t: (s, r) => (r ? pct(r.win_share) : '') },
  { k: 'mean_stack_bp', h: 'net, stack of record bp', v: (s, r) => r?.mean_stack_bp ?? null, t: (s, r) => (r ? sg(r.mean_stack_bp) : ''), cls: (s, r) => cl(r?.mean_stack_bp), title: 'mean of gross (mid to mid) minus the round-trip cost stack of record (config/phase_10e.json), instead of the engine\'s own fills' },
  { k: 'total_pnl_usd', h: 'P&L', v: (s, r) => r?.total_pnl_usd ?? null, t: (s, r) => (r ? usd(r.total_pnl_usd) : ''), cls: (s, r) => cl(r?.total_pnl_usd) },
  { k: 'control', h: 'vs random entry', l: 1, v: (s, r) => r?.control_p_ge ?? null, t: (s, r) => ctlTxt(r), title: 'only for runs made with the random-entry control: the control\'s mean, and p = the share of control replicates at or above the real mean' },
  { k: 'changed', h: 'parameters changed', l: 1, wrap: 1, v: (s, r) => chg(r) },
  { k: 'verdict', h: 'verdict', l: 1, wrap: 1, v: (s) => s.verdict || '' },
  { k: 'kind', h: 'kind', l: 1, v: (s, r) => kindTxt(r), title: 'control = with a random-entry control; grid / sweep = one cell of a parameter grid or sweep; and the run label' },
  { k: 'created', h: 'run on', l: 1, v: (s, r) => r?.created ?? null, t: (s, r) => when(r?.created) },
  { k: 'n_runs', h: 'runs', v: (s) => s.n_runs, t: (s) => `${s.n_runs}${s.n_single ? ` + ${s.n_single} chart` : ''}`, title: 'saved runs (+ single-event chart runs)' },
  { k: 'current', h: 'source', l: 1, v: (s, r) => (r && r.current === false ? 'stale' : ''), t: (s, r) => (r && r.current === false ? 'stale source' : ''), title: 'stale source: the run was made by an earlier version of the strategy file' },
];
const recentOf = (s) => (s.recent || {})[ov.tier] || null;

function intro() {
  const m = ENV.main; m.textContent = '';
  const n = LIST.strategies, by = (k) => n.filter((s) => s.status === k).length;
  m.append(mk('h2', { textContent: 'Strategy library: every strategy and its latest saved result' }),
    mk('div', { className: 'note', textContent: `${n.length} strategies; ${n.filter((s) => s.n_runs).length} have saved batch runs, ${n.filter((s) => !s.n_runs && !s.n_single).length} have never been run. One row per strategy, showing its NEWEST saved run of the tier you pick (newest, never best: picking the best of many tries is selection and its mean is optimistic). `
      + 'Rows differ in event set and parameters, so the numbers are a record of what was tried, not a ranking. n is closed trades; the interval is the 95% bootstrap interval of the mean resampled by ticker (D38); net bp crosses the spread and does not model depth or queue, so cost is a lower bound (D11). '
      + 'Click a strategy for every run of it, your notes and its log; click a run hash for its figures. Results are read from user/backtests/ (never re-run to be shown); status, verdict and notes are typed on each strategy\'s page.' }),
    mk('div', { className: 'small dim', style: 'line-height:1.8', textContent: `by status: ${LIST.statuses.map((s) => `${s} ${by(s)}`).join(' · ')} · none ${n.filter((s) => !s.status).length}` }));
  const bad = Object.entries(LIST.errors || {});
  if (bad.length) m.append(mk('div', { className: 'note warn', textContent: `${bad.length} strategy file(s) are not offered: ${bad.map(([k, v]) => `${k} (${String(v).split('\n')[0]})`).join('; ')}` }));

  const tier = mk('select', { id: 'ovTier' }); for (const [v, t] of TIERS) tier.add(new Option(t, v)); tier.value = ov.tier;
  const cnt = mk('span', { className: 'dim small' });
  const csv = iconBtn(mk('button', { className: 'p' }), 'download', 'CSV', 'Download this table as CSV (the rows shown, the tier chosen)');
  m.append(mk('div', { className: 'toolrow', style: 'margin-top:10px' }, mk('label', { className: 'dim small', style: 'display:flex;gap:6px;align-items:center' }, 'latest saved run from', tier), cnt, csv,
    mk('span', { className: 'dim small', textContent: 'the search, status and "only with runs" filters on the left apply here too · click a header to sort' })));
  const tbl = mk('table', { className: 't ov', id: 'ovTable' }), wrap = mk('div', { className: 'tw ov' }, tbl), plot = mk('div', { id: 'ovPlot' });
  m.append(wrap, plot);

  const sorted = () => {
    const rows = shown(), c = OVCOLS.find((x) => x.k === ov.key) || OVCOLS[0];
    return rows.map((s) => [s, recentOf(s)]).sort(([a, ra], [b, rb]) => {
      const x = c.v(a, ra), y = c.v(b, rb);
      if (x == null || x === '') return (y == null || y === '') ? a.name.localeCompare(b.name) : 1;            // blanks last whichever way it is sorted
      if (y == null || y === '') return -1;
      return (typeof x === 'string' || typeof y === 'string' ? String(x).localeCompare(String(y)) : x - y) * ov.dir || a.name.localeCompare(b.name);
    });
  };
  const draw = () => {
    const rr = sorted();
    tbl.textContent = '';
    tbl.append(mk('tr', {}, ...OVCOLS.map((c) => { const th = mk('th', { className: c.l ? 'l' : '', textContent: c.h + (ov.key === c.k ? (ov.dir < 0 ? ' ▼' : ' ▲') : ''), title: c.title || '' }); th.onclick = () => { if (ov.key === c.k) ov.dir = -ov.dir; else { ov.key = c.k; ov.dir = c.l && !['last_tried', 'created'].includes(c.k) ? 1 : -1; } draw(); }; return th; })));
    for (const [s, r] of rr) {
      tbl.append(mk('tr', { className: s.offered ? '' : 'gone' }, ...OVCOLS.map((c) => {
        const td = mk('td', { className: `${c.l ? 'l ' : ''}${c.wrap ? 'wrap ' : ''}${c.cls ? c.cls(s, r) : ''}` });
        if (c.node) td.append(c.node(s, r)); else { const v = c.t ? c.t(s, r) : c.v(s, r); td.textContent = v ?? ''; }
        return td;
      })));
    }
    if (!rr.length) tbl.append(mk('tr', {}, mk('td', { className: 'l dim', colSpan: OVCOLS.length, textContent: 'no strategy matches the filters on the left' })));
    const withRun = rr.filter(([, r]) => r).length;
    cnt.textContent = `${rr.length} strateg${rr.length === 1 ? 'y' : 'ies'} shown · ${withRun} with a run of this tier`;
    overviewPlot(plot, rr.filter(([, r]) => r && r.mean_net_bp != null));
  };
  tier.onchange = () => { ov.tier = tier.value; draw(); };
  csv.onclick = () => {
    const q = (x) => { const t = String(x ?? ''); return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t; };
    const head = ['id', 'category', ...OVCOLS.map((c) => c.h), 'tier_shown'];
    const lines = sorted().map(([s, r]) => [s.id, s.category, ...OVCOLS.map((c) => (c.k === 'name' ? s.name : c.k === 'hash' ? (r ? r.hash : '') : c.k === 'status' ? s.status : c.k === 'created' ? (r?.created ? new Date(r.created * 1000).toISOString() : '') : c.k === 'last_tried' ? (s.recent?.last_tried ? new Date(s.recent.last_tried * 1000).toISOString() : '') : (c.t ? c.t(s, r) : c.v(s, r)))), ov.tier].map(q).join(','));
    const a = mk('a', { href: URL.createObjectURL(new Blob([[head.map(q).join(','), ...lines].join('\n')], { type: 'text/csv' })), download: `strategy_library_latest_${ov.tier}_${new Date().toISOString().slice(0, 10)}.csv` });
    document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  };
  OVERVIEW = draw;
  draw();
}

/** One row per strategy shown: the newest run's mean net bp with its ticker-clustered 95% interval, n trades and events in the label. Not a ranking: the runs differ in events and parameters. */
function overviewPlot(div, rows) {
  if (!rows.length) { Plotly.purge(div); div.textContent = ''; div.style.height = ''; return; }
  const rr = [...rows].reverse();                                                                   // Plotly draws category rows bottom-up: reverse so the table's order reads top-down
  const y = rr.map(([s, r]) => `${s.name} · ${r.tier} · n ${r.n} · ${r.n_events} ev`);
  const tr = { type: 'scatter', mode: 'markers', x: rr.map(([, r]) => r.mean_net_bp), y, marker: { size: 9, color: rr.map(([, r]) => (r.tier === 'full' ? '#c9a04e' : r.tier === 'dev' ? '#6aaec6' : '#a79bd8')) },
    error_x: { type: 'data', symmetric: false, array: rr.map(([, r]) => (r.ci_hi == null ? 0 : Math.max(0, r.ci_hi - r.mean_net_bp))), arrayminus: rr.map(([, r]) => (r.ci_lo == null ? 0 : Math.max(0, r.mean_net_bp - r.ci_lo))), color: '#8b8f94', thickness: 1.2 },
    customdata: rr.map(([, r]) => [r.hash, when(r.created), chg(r), r.median_net_bp == null ? '–' : sg(r.median_net_bp)]),
    hovertemplate: '%{y}<br>mean net %{x:.1f} bp · median %{customdata[3]} bp<br>run %{customdata[0]} · %{customdata[1]}<br>%{customdata[2]}<extra></extra>' };
  const H = Math.min(900, 140 + 24 * rr.length);
  div.style.height = `${H}px`;
  const lo = Math.min(0, ...rr.map(([, r]) => (r.ci_lo ?? r.mean_net_bp))), hi = Math.max(0, ...rr.map(([, r]) => (r.ci_hi ?? r.mean_net_bp))), pad = Math.max(10, 0.08 * (hi - lo));
  Plotly.react(div, [tr], { height: H, margin: { l: 150, r: 20, t: 46, b: 60 }, paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', font: { family: '"Source Sans 3", Segoe UI, sans-serif', color: '#cbcdd0', size: 12 },
    title: { text: `Newest ${TIERS.find((t) => t[0] === ov.tier)[1]} run of each strategy: mean net bp per trade (bars: 95% CI by ticker; n trades and events in each label)<br><span style="font-size:11px;color:#8b8f94">blue = dev sample, orange = full tier, violet = ad-hoc / single event · rows differ in event set and parameters: a record of what was tried, not a ranking</span>`, font: { size: 12 } },
    xaxis: { title: 'mean net bp per trade (realised; zero line = break-even)', range: [lo - pad, hi + pad], gridcolor: '#2a2c30', zeroline: true, zerolinecolor: '#8b8f94' }, yaxis: { type: 'category', gridcolor: '#2a2c30', automargin: true }, showlegend: false }, { responsive: true, displaylogo: false });
}

async function showStrategy(sid) {
  await flushAll(); SAVERS.clear();
  CUR = sid; OVERVIEW = null; drawList();
  const m = ENV.main; m.textContent = '';
  let d;
  try { d = await api(`/api/backtest/library/${sid}`); } catch (e) { m.append(mk('div', { className: 'err', textContent: `${sid}: ${e.message}` })); return; }
  if (CUR !== sid) return;
  const sp = d.spec, rec = d.notes;
  const head = mk('div', { className: 'head' });
  head.append(mk('h2', {}, sp ? sp.name : sid, ...(bestFor('strategy', sid) ? [' ', bestTag(bestFor('strategy', sid))] : [])));
  head.append(mk('div', { className: 'meta', style: 'white-space:pre-wrap', textContent: sp ? `${sid} · ${sp.category || 'Other'} · strategies/${sp.file}.py · source ${sp.sha}\nsession windows: ${sp.settings.session || 'rth'} · loads ${sp.sessions_back} earlier session(s)`
    : `${sid} · not offered now. ${d.message || 'The strategy file is not loaded (removed, renamed or failing its self-test).'} Its saved runs and your notes are kept below.` }));
  m.append(head);

  // status, tags, verdict
  const ctl = mk('div', { className: 'lctl' }), ind = mk('span', { className: 'saved', textContent: 'saved' });
  const st = mk('select'); st.add(new Option('(no status)', '')); for (const s of d.statuses) st.add(new Option(s, s)); st.value = rec.status || '';
  const tags = mk('input', { type: 'text', value: (rec.tags || []).join(', '), placeholder: 'comma separated', style: 'width:240px' });
  const verdict = mk('input', { type: 'text', value: rec.verdict || '', placeholder: 'one line: what you concluded so far', style: 'width:min(560px,60vw)', maxLength: 300 });
  const field = (name, key, node, delay) => { const s = saver(ind, (keep) => api(`/api/backtest/library/${sid}`, 'PUT', { [key]: node.value }, keep)); node.addEventListener(node.tagName === 'SELECT' ? 'change' : 'input', () => s.touch(delay)); node.addEventListener('blur', () => s.flush()); return mk('label', {}, `${name} `, node); };
  ctl.append(field('status', 'status', st, 0), field('tags', 'tags', tags, 800), field('verdict', 'verdict', verdict, 800), ind);
  m.append(ctl);

  // about
  if (sp) {
    const about = mk('details', { className: 'lsec about', open: true }, mk('summary', { textContent: 'What it is' }));
    const paras = (d.file_doc || sp.doc || '').split(/\n\s*\n/).map((x) => x.trim()).filter(Boolean);
    for (const p of paras) about.append(mk('p', { textContent: p }));
    if (sp.anchors.length) about.append(mk('p', { className: 'dim', textContent: `Day / session anchors it names (D5): ${sp.anchors.join('; ')}` }));
    const rows = sp.params.map((q) => [q.key, q.label, q.kind === 'select' ? q.options.map((o) => o[0]).join(' | ') : String(q.default), q.kind === 'select' ? `default ${q.default}` : q.min != null || q.max != null ? `${q.min ?? ''} … ${q.max ?? ''}` : '']);
    const tbl = mk('table', { className: 't params', style: 'margin-top:8px;max-width:118ch' });
    tbl.append(mk('tr', {}, ...['parameter', 'meaning', 'default', 'range'].map((h) => mk('th', { className: 'l', textContent: h }))));
    for (const r of rows) tbl.append(mk('tr', {}, ...r.map((x) => mk('td', { className: 'l', textContent: x }))));
    about.append(tbl);
    if (Object.keys(sp.settings || {}).length) about.append(mk('p', { className: 'dim', textContent: `Engine settings this strategy asks for by default: ${JSON.stringify(sp.settings)}` }));
    m.append(about);
  }

  // performance
  m.append(performance(d));

  // notes + log
  const nd = mk('details', { className: 'lsec', open: true }, mk('summary', { textContent: 'Notes' })), nind = mk('span', { className: 'saved', textContent: 'saved' });
  const ta = mk('textarea', { className: 'ln', value: rec.notes || '', placeholder: 'Free notes on this strategy: the idea, what you saw, what to try next… saved as you type.', spellcheck: true });
  const sv = saver(nind, (keep) => api(`/api/backtest/library/${sid}`, 'PUT', { notes: ta.value }, keep));
  ta.addEventListener('input', () => sv.touch(900)); ta.addEventListener('blur', () => sv.flush());
  nd.append(ta, nind);
  m.append(nd);
  const lg = mk('details', { className: 'lsec', open: true }, mk('summary', { textContent: 'Log (dated entries)' })), list = mk('div');
  const add = mk('textarea', { className: 'ln', style: 'min-height:70px', placeholder: 'Add a dated entry: what you ran, what happened, what you decided…' });
  const msg = mk('span', { className: 'saved' });
  const draw = (entries) => {
    list.textContent = '';
    if (!entries.length) list.append(mk('div', { className: 'dim small', textContent: 'no entries yet' }));
    for (const e of entries) {
      const del = mk('a', { href: '#', textContent: 'delete', style: 'color:#d9645f' });
      del.onclick = async (ev) => { ev.preventDefault(); if (!confirm('Delete this log entry?')) return; try { draw((await api(`/api/backtest/library/${sid}/entries/${e.id}`, 'DELETE')).entries); loadList(); } catch (x) { msg.textContent = x.message; msg.className = 'saved bad'; } };
      list.append(mk('div', { className: 'entry' }, mk('div', { className: 'd' }, mk('span', { textContent: when(e.t) }), del), e.text));
    }
  };
  const addBtn = iconBtn(mk('button', { className: 'p', style: 'margin-top:4px' }), 'plus', 'Add entry', 'add this to the log (dated)');
  addBtn.onclick = async () => {
    if (!add.value.trim()) return;
    addBtn.disabled = true;
    try { const r = await api(`/api/backtest/library/${sid}/entries`, 'POST', { text: add.value }); add.value = ''; draw(r.entries); msg.textContent = `added ${new Date().toLocaleTimeString()}`; msg.className = 'saved'; loadList(); }
    catch (x) { msg.textContent = `NOT SAVED: ${x.message}`; msg.className = 'saved bad'; }
    addBtn.disabled = false;
  };
  lg.append(add, mk('div', {}, addBtn, ' ', msg), list);
  draw(rec.entries || []);
  m.append(lg);
}

// ---------------------------------------------------------------- the saved runs of this strategy
function performance(d) {
  const sec = mk('details', { className: 'lsec', open: true }, mk('summary', { textContent: 'Backtest performance (every saved run)' }));
  let single = false, key = 'created', dir = -1;
  const holder = mk('div');
  const draw = () => {
    holder.textContent = '';
    const all = d.runs, rows = all.filter((r) => single || !r.single);
    const nm = all.filter((r) => !r.single).length, ns = all.length - nm;
    sec.firstChild.textContent = `Backtest performance (${nm} saved run${nm === 1 ? '' : 's'}${ns ? `, ${ns} single-event chart run${ns === 1 ? '' : 's'}` : ''})`;
    if (!all.length) { holder.append(mk('div', { className: 'note', textContent: 'No saved runs yet. Run it from the Backtest panel in the terminal (one event on the chart, or a batch on the dev sample): a finished run is saved and appears here by itself.' })); return; }
    holder.append(mk('div', { className: 'note', textContent: 'Every saved run is listed, newest first, and none is picked as the best: choosing the best of many runs is selection, and its mean is optimistic. n is closed trades; the interval is the 95% bootstrap interval of the mean, resampled by TICKER (D38); '
      + 'net bp is the realised net of the engine\'s fills (it crosses the spread; depth and queue are not modelled, so it is a lower bound on cost, D11). Dev-sample runs are exploration, not evidence. A "stale source" run was made by an earlier version of the strategy file.' }));
    holder.append(mk('label', { className: 'dim small', style: 'display:flex;gap:6px;align-items:center;margin:4px 0' }, Object.assign(mk('input', { type: 'checkbox', checked: single }), { onchange: (e) => { single = e.target.checked; draw(); } }), 'include single-event chart runs'));
    if (!rows.length) { holder.append(mk('div', { className: 'dim small', textContent: 'only single-event chart runs are saved for this strategy' })); return; }
    const plot = mk('div'); holder.append(plot);
    drawPlot(plot, rows);
    const cols = [
      { k: 'star', h: 'star', node: (r) => { const s = mk('span', { className: `star${r.star ? ' on' : ''}`, title: 'star a run to find it again' }, icon(r.star ? 'star-fill' : 'star')); s.onclick = async () => { try { await api(`/api/backtest/runs/${r.hash}/note`, 'PUT', { star: !r.star }); r.star = !r.star; draw(); loadList(); } catch (e) { alert(e.message); } }; return s; } },
      { k: 'hash', h: 'run', left: true, node: (r) => mk('a', { href: `#${r.hash}`, textContent: r.hash, style: 'color:#8db4de' }) },
      { k: 'tier', h: 'tier', left: true, f: (v, r) => v + (r.single ? ' · 1 event' : r.control ? ' · control' : r.grid ? ' · grid' : r.sweep ? ' · sweep' : '') },
      { k: 'n_events', h: 'events' }, { k: 'n', h: 'n trades' },
      { k: 'mean_net_bp', h: 'mean net bp', f: (v) => sg(v), cls: (r) => cl(r.mean_net_bp) },
      { k: 'ci_lo', h: '95% CI (by ticker)', f: (v, r) => (v == null ? (r.n ? 'one ticker' : '') : `[${sg(r.ci_lo, 0)}, ${sg(r.ci_hi, 0)}]`) },
      { k: 'median_net_bp', h: 'median', f: (v) => sg(v) }, { k: 'win_share', h: 'win', f: (v) => (v == null ? '–' : `${(100 * v).toFixed(0)}%`) },
      { k: 'mean_stack_bp', h: 'stack bp', f: (v) => sg(v) }, { k: 'total_pnl_usd', h: 'P&L', f: usd, cls: (r) => cl(r.total_pnl_usd) },
      { k: 'changed', h: 'parameters changed', left: true, f: (v, r) => (v.length ? v.map(([a, b]) => `${a}=${b}`).join(' ') : 'defaults') + (r.settings_changed ? ' · settings' : '') },
      { k: 'current', h: 'source', left: true, f: (v) => (v ? '' : 'stale source') },
      { k: 'created', h: 'run on', left: true, f: (v) => when(v) },
      { k: 'note', h: 'your note on this run', left: true, node: (r) => runNote(r) },
    ];
    const tbl = mk('table', { className: 't' }), wrap = mk('div', { className: 'tw', style: 'max-height:520px;margin-top:6px' }, tbl);
    const body = () => {
      tbl.textContent = '';
      tbl.append(mk('tr', {}, ...cols.map((c) => { const th = mk('th', { className: c.left ? 'l' : '', textContent: c.h + (key === c.k ? (dir < 0 ? ' ▼' : ' ▲') : '') }); if (!['note', 'changed', 'star'].includes(c.k)) th.onclick = () => { if (key === c.k) dir = -dir; else { key = c.k; dir = -1; } body(); }; return th; })));
      const rr = [...rows].sort((a, b) => { const x = a[key], y = b[key]; const cmp = typeof x === 'string' || typeof y === 'string' ? String(x ?? '').localeCompare(String(y ?? '')) : (x ?? -Infinity) - (y ?? -Infinity); return cmp * dir; });
      for (const r of rr) tbl.append(mk('tr', {}, ...cols.map((c) => { const td = mk('td', { className: `${c.left ? 'l ' : ''}${c.cls ? c.cls(r) : ''}` }); if (c.node) td.append(c.node(r)); else td.textContent = c.f ? c.f(r[c.k], r) : (r[c.k] ?? ''); return td; })));
    };
    body(); holder.append(wrap);
  };
  draw(); sec.append(holder);
  return sec;
}
function runNote(r) {
  const i = mk('input', { className: 'rn', type: 'text', value: r.note || '', placeholder: 'note…', maxLength: 5000 });
  const ind = mk('span');                                           // the per-row indicator is the border colour
  const s = saver(ind, async (keep) => { try { await api(`/api/backtest/runs/${r.hash}/note`, 'PUT', { note: i.value }, keep); r.note = i.value; i.style.borderColor = ''; } catch (e) { i.style.borderColor = '#d9645f'; i.title = `NOT SAVED: ${e.message}`; throw e; } });
  i.addEventListener('input', () => { i.style.borderColor = '#c9a04e'; s.touch(800); }); i.addEventListener('blur', () => s.flush());
  return i;
}
function drawPlot(div, rows) {
  const rr = rows.filter((r) => r.mean_net_bp != null).reverse();                       // newest at the top
  if (!rr.length) { div.textContent = ''; return; }
  const y = rr.map((r) => `${r.hash.slice(0, 7)} · ${r.tier} · n ${r.n}`);
  const tr = { type: 'scatter', mode: 'markers', x: rr.map((r) => r.mean_net_bp), y, marker: { size: 9, color: rr.map((r) => (r.star ? '#c9a04e' : '#6aaec6')) },
    error_x: { type: 'data', symmetric: false, array: rr.map((r) => (r.ci_hi == null ? 0 : Math.max(0, r.ci_hi - r.mean_net_bp))), arrayminus: rr.map((r) => (r.ci_lo == null ? 0 : Math.max(0, r.mean_net_bp - r.ci_lo))), color: '#8b8f94', thickness: 1.2 },
    customdata: rr.map((r) => [r.n_events, r.changed.length ? r.changed.map(([a, b]) => `${a}=${b}`).join(' ') : 'defaults']), hovertemplate: '%{y}<br>mean net %{x:.1f} bp<br>%{customdata[0]} events · %{customdata[1]}<extra></extra>' };
  const H = Math.min(580, 130 + 26 * rr.length);                                   // explicit: the container is not on the page yet when this is drawn, so Plotly cannot measure it
  div.style.height = `${H}px`;
  const lo = Math.min(0, ...rr.map((r) => (r.ci_lo ?? r.mean_net_bp))), hi = Math.max(0, ...rr.map((r) => (r.ci_hi ?? r.mean_net_bp))), pad = Math.max(10, 0.08 * (hi - lo));
  Plotly.newPlot(div, [tr], { height: H, margin: { l: 150, r: 20, t: 26, b: 60 }, paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', font: { family: '"Source Sans 3", Segoe UI, sans-serif', color: '#cbcdd0', size: 12 },
    title: { text: 'Mean net bp per trade, one row per saved run (bars: 95% CI by ticker; n trades in each label; orange = starred)', font: { size: 12 } },
    xaxis: { title: 'mean net bp per trade (realised; zero line = break-even)', range: [lo - pad, hi + pad], gridcolor: '#2a2c30', zeroline: true, zerolinecolor: '#8b8f94' }, yaxis: { type: 'category', gridcolor: '#2a2c30', automargin: true }, showlegend: false }, { responsive: true, displaylogo: false });
}

// ---------------------------------------------------------------- entry point
export async function show(env) {
  ENV = env;
  const here = location.hash;
  if (!LIST) {                                                     // the first load after a restart can take up to a minute: say so, or the page looks empty
    env.side.textContent = ''; env.main.textContent = '';
    env.main.append(mk('div', { className: 'dim', style: 'padding:16px 0', role: 'status', textContent: 'Loading the strategies. After a restart or an update each one is checked first, which can take up to a minute.' }));
  }
  let err = null;
  try { await loadList(); } catch (e) { err = e; }
  if (location.hash !== here) return;                              // another page was opened meanwhile: do not draw over it
  if (err) { const e = err; env.main.textContent = ''; env.main.append(mk('div', { className: 'err', textContent: `could not load the library: ${e.message}` })); return; }
  drawList();
  if (env.sid) await showStrategy(env.sid); else { await flushAll(); SAVERS.clear(); CUR = null; OVERVIEW = null; drawList(); intro(); }
}
export const leave = () => flushAll();
