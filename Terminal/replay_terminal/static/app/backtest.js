// The backtest results page (/backtest): saved batch runs (user/backtests/<hash>/) on the left; for the chosen run, its configuration, summary tiles, the figure cards the server builds
// (backtest/figures.py: each with its question, what a failing hypothesis looks like, n per bucket and a caption carrying the config hash) and the events and trades behind them.
import { icon, button as iconBtn } from './icons.js';
import { bestFor, bestTag, loadBest } from './best.js';
const $ = (s, el = document) => el.querySelector(s);
const mk = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); for (const k of kids) e.append(k); return e; };
const j = async (u, o) => { const r = await fetch(u, o); const t = await r.json().catch(() => ({ error: `HTTP ${r.status}` })); if (!r.ok) throw new Error(t.detail ? `${t.error}: ${t.detail}` : t.error || `HTTP ${r.status}`); return t; };
const sg = (v, d = 1) => (v == null || !Number.isFinite(v) ? '–' : `${v >= 0 ? '+' : ''}${v.toFixed(d)}`);
const cl = (v) => (v == null ? '' : v > 0 ? 'pos' : v < 0 ? 'neg' : '');
const usd = (v) => (v == null ? '–' : `${v >= 0 ? '+' : '-'}$${Math.abs(v).toFixed(2)}`);
const P2 = (n) => String(n).padStart(2, '0');
const clock = (ms) => { if (ms == null) return ''; const s = Math.round(ms / 1000) + 4 * 3600; return `${P2(Math.floor(s / 3600))}:${P2(Math.floor(s % 3600 / 60))}:${P2(s % 60)}`; };
const status = (t, bad = false) => { const s = $('#status'); s.textContent = t; s.style.color = bad ? '#d9645f' : ''; };

let RUNS = [], CUR = null, tradeOff = 0, tradeFilter = null, LASTRUN = null, LIBMOD = null;

async function loadRuns() {
  try { [{ runs: RUNS }] = await Promise.all([j('/api/backtest/runs'), loadBest()]); } catch (e) { status(`could not list runs: ${e.message}`, true); return; }
  drawList();
}
function drawList() {
  const q = $('#find').value.trim().toLowerCase(), box = $('#runs'); box.textContent = '';
  const rs = RUNS.filter((r) => !q || [bestFor('run', r.hash) ? 'best so far' : '', r.strategy, r.strategy_name, r.hash, r.config_hash, r.tier, r.label, r.events_desc].join(' ').toLowerCase().includes(q));
  if (!rs.length) box.append(mk('div', { className: 'dim small', textContent: RUNS.length ? 'no run matches' : 'no saved runs yet' }));
  for (const r of rs) {
    const d = mk('div', { className: `run${CUR && CUR.run.config.run_hash === r.hash ? ' on' : ''}` });
    d.append(mk('div', { className: 't' }, mk('b', {}, ...(r.star ? [icon('star-fill', 'starred'), ' '] : []), r.strategy_name || r.strategy), ...(bestFor('run', r.hash) ? [bestTag(bestFor('run', r.hash))] : []), mk('span', { className: `badge ${r.tier}`, textContent: r.single ? '1 event' : r.tier })));
    if (r.note) d.append(mk('div', { className: 'small dim', textContent: r.note.split(String.fromCharCode(10))[0].slice(0, 80) }));
    d.append(mk('div', { className: 'small', textContent: `${r.n_events} events · ${r.n} trades · ` }, mk('span', { className: cl(r.mean_net_bp), textContent: `mean ${sg(r.mean_net_bp)} bp` })));
    d.append(mk('div', { className: 'h', textContent: `${r.hash} · cfg ${r.config_hash}${r.label ? ` · ${r.label}` : ''}${r.control ? ' · control' : ''}${r.sweep ? ` · sweep ${r.sweep.key}=${r.sweep.value}` : ''}${r.grid ? ` · grid ${r.grid.coords.join('/')}` : ''}` }));
    d.append(mk('div', { className: 'h', textContent: r.created ? new Date(r.created * 1000).toLocaleString() : '' }));
    d.onclick = () => { location.hash = r.hash; };
    box.append(d);
  }
}

const kv = (k, v, c, s) => mk('div', { className: 'kv' }, mk('span', { className: 'k', textContent: k }), mk('span', { className: `v ${c || ''}`, textContent: v }), mk('span', { className: 's', textContent: s || '' }));
const ci = (c) => (c ? `95% CI [${sg(c.lo)}, ${sg(c.hi)}] · ${c.n_clusters} tickers, ${c.reps} resamples` : 'no interval (one ticker)');

const WIDE = ['equity', 'concentration', 'years', 'sweep', 'grid', 'neighbours', 'mc_fan', 'wf_folds', 'wf_null'];
function renderCard(container, cd) {
  const card = mk('section', { className: `card${WIDE.includes(cd.id) ? ' wide' : ''}` });
  card.append(mk('h3', { textContent: cd.title }), mk('div', { className: 'q', textContent: `Question: ${cd.question}` }));
  const fig = mk('div'); card.append(fig);
  card.append(mk('div', { className: 'fail', textContent: `Looks like this if the hypothesis is wrong: ${cd.failure}` }));
  if (cd.notes.length) card.append(mk('ul', {}, ...cd.notes.map((n) => mk('li', { textContent: n }))));
  card.append(mk('div', { className: 'cap', innerHTML: cd.caption }));
  container.append(card);
  Plotly.newPlot(fig, cd.figure.data, cd.figure.layout, { responsive: true, displaylogo: false });
}

/** A titled control panel that fetches cards from `url(values)` and draws them below it. fields: [{k, label, type, value, options?, title?}]. */
function toolSection(title, blurb, fields, url, btnText) {
  const sec = mk('div', { className: 'tool' }), out = mk('div', { className: 'cardsgrid' }), vals = {};
  sec.append(mk('h3', { className: 'sec', textContent: title }), mk('div', { className: 'dim small', style: 'margin:0 0 6px;max-width:110ch', textContent: blurb }));
  const row = mk('div', { className: 'toolrow' });
  for (const f of fields) {
    vals[f.k] = f.value;
    const i = f.options ? mk('select') : mk('input', { type: f.type || 'number', value: f.value, style: 'width:84px', step: 'any' });
    if (f.options) { for (const o of f.options) i.add(new Option(o, o)); i.value = f.value; }
    i.onchange = () => { vals[f.k] = i.value; };
    row.append(mk('label', { className: 'dim small', title: f.title || '' }, `${f.label} `, i));
  }
  const btn = mk('button', { className: 'p', textContent: btnText });
  const msg = mk('span', { className: 'dim small' });
  btn.onclick = async () => {
    btn.disabled = true; msg.textContent = 'computing…'; out.textContent = '';
    try {
      const d = await j(url(vals));
      msg.textContent = `${d.cards.length} figures`;
      if (d.walkforward) msg.textContent += ` · ${d.walkforward.n_folds_used} of ${d.walkforward.folds.length} folds used`;
      for (const cd of d.cards) renderCard(out, cd);
      if (!d.cards.length) out.append(mk('div', { className: 'err', textContent: 'nothing to draw' }));
    } catch (e) { msg.textContent = ''; out.append(mk('div', { className: 'err', textContent: e.message })); }
    btn.disabled = false;
  };
  row.append(btn, msg);
  sec.append(row, out);
  return sec;
}

async function openRun(hash) {
  const main = $('#main'); main.textContent = '';
  status(`loading ${hash}…`);
  let run;
  try { run = await j(`/api/backtest/runs/${hash}`); } catch (e) { main.append(mk('div', { className: 'err', textContent: `run ${hash}: ${e.message}` })); status(''); return; }
  CUR = { run }; tradeOff = 0; tradeFilter = null; drawList();
  const c = run.config, s = run.summary, st = c.settings, nb = s.net_bp || {}, nc = s.net_cents || {}, ns = s.net_stack_bp || {}, w = s.win_rate, pf = s.profit_factor, ev = s.events || {};
  const head = mk('div', { className: 'head' });
  head.append(mk('h2', { textContent: `${c.strategy_name || c.strategy}  ·  ${c.tier} tier${c.label ? `  ·  ${c.label}` : ''}` }));
  const best = bestFor('run', hash);
  if (best) head.append(mk('div', { style: 'margin:4px 0' }, bestTag(best), ' ', mk('a', { href: `#studies/${best.collection}`, textContent: `the best version of "${best.about}": why, and how sure` })));
  head.append(mk('div', { className: 'meta', innerHTML: '' }));
  head.lastChild.textContent = `run ${c.run_hash} · config ${c.config_hash} · events ${c.events_hash} · strategy source ${c.sha} · engine ${c.engine}\nparams ${JSON.stringify(c.params)}\nlag ${st.signal_lag_ms} ms · order latency ${st.order_latency_ms} ms · ${st.fill_model} fills · step ${st.step_s} s · ${st.session} · halts ${c.exclude_halts ? 'known to the engine' : 'NOT applied (skip halts off)'} · stack of record ${c.cost_stack.round_trip_bp} bp / ${c.cost_stack.round_trip_cents} ¢ (${c.cost_stack.source})\n${c.events_desc} · saved ${new Date(c.created * 1000).toLocaleString()} · ran ${Math.round(c.elapsed_s)} s on ${c.workers} worker${c.workers === 1 ? '' : 's'}`;
  head.lastChild.style.whiteSpace = 'pre-wrap';
  head.append(noteBox(hash));
  main.append(head);
  const tierNote = { dev: 'Dev-sample run: 50 events, for catching bugs; too few to judge most ideas.', adhoc: 'Ad-hoc event list: exploration, not the dev sample and not comparable with a dev or full run.', full: c.ack_frozen ? 'Full-tier run, marked as confirmation: the configuration was frozen before it.' : 'Full-tier run: exploration (not marked as frozen beforehand).' }[c.tier];
  main.append(mk('div', { className: `note${c.tier === 'adhoc' ? ' warn' : ''}`, textContent: `${tierNote} Fills cross the spread, realised cost is a lower bound (depth and queue not modelled, D11). 2025 is sealed (D40).` }));
  if (ev.n_failed) main.append(mk('div', { className: 'note warn', textContent: `${ev.n_failed} of ${ev.n} events failed to run (listed in the events table, error column); the figures use the other ${ev.n_ok}.` }));
  if (c.n_excluded) main.append(mk('div', { className: 'note warn', textContent: `${c.n_excluded} requested events were excluded before the run: ${Object.entries(c.excluded).map(([k, v]) => `${v} ${k}`).join('; ')}.` }));
  if (!s.n) { main.append(mk('div', { className: 'err', textContent: 'This run produced no trades.' })); status(''); return; }
  const t = mk('div', { className: 'tiles' });
  const cb = s.net_bp_ci_by_ticker, cs = s.net_stack_bp_ci_by_ticker, hs = (s.flags || {}).spans_halt, xs = (s.flags || {}).crosses_session;
  t.append(kv('closed trades', `${s.n_closed}${s.n_open ? ` (+${s.n_open} open)` : ''}`, '', `${ev.n_with_trades} of ${ev.n} events traded · ${s.n_tickers} tickers`),
    kv('mean net', `${sg(nb.mean)} bp`, cl(nb.mean), `${sg(nc.mean, 2)} ¢/share · ${ci(cb)}`), kv('median net', `${sg(nb.median)} bp`, cl(nb.median), `p5 ${sg(nb.p5, 0)} · p95 ${sg(nb.p95, 0)} bp · n ${nb.n}`),
    kv('stack of record', `${sg(ns.mean)} bp`, cl(ns.mean), ci(cs)), kv('gross (mid to mid)', `${sg((s.gross_bp || {}).mean)} bp`, cl((s.gross_bp || {}).mean), `median ${sg((s.gross_bp || {}).median)} bp`),
    kv('win rate', w ? `${(100 * w.share).toFixed(0)}%` : '–', '', w ? `${w.k} of ${w.n}${w.ci95 ? ` · Wilson [${(100 * w.ci95[0]).toFixed(0)}–${(100 * w.ci95[1]).toFixed(0)}%]` : ''}` : ''),
    kv('P&L', usd(s.total_pnl_usd), cl(s.total_pnl_usd), `profit factor ${pf && pf.value != null ? pf.value.toFixed(2) : '–'} (n ${pf ? pf.n : 0})`), kv('max drawdown', usd(s.max_drawdown_usd), cl(s.max_drawdown_usd), 'trade-sequence, fixed size'),
    kv('flags', `${hs || 0} span a halt`, '', `${xs || 0} cross a session boundary (A12: report with and without)`));
  main.append(t);
  const xb = execTiles(s.execution, st);
  if (xb) main.append(xb);
  const gridBox = mk('div'), cards = mk('div', { id: 'cards' });
  if (c.grid) main.append(gridBox);
  if (c.sweep) main.append(mk('div', { className: 'note', textContent: `This run is one point of a sweep of ${c.sweep.key} over ${c.sweep.values.join(', ')} (this one: ${c.sweep.value}). The sweep card shows every saved point; none is chosen.` }));
  main.append(cards);
  main.append(toolSection('Robustness: Monte Carlo and leave-out', 'Resamples this run\'s closed trades (ticker-cluster and iid bootstrap, shuffled order, random skipped trades, random extra slippage) for the final P&L, the maximum drawdown and the mean, and shows who carries the result (drop the best events, tickers or trades; leave one ticker out). Fixed-size independent bets: no capital model.',
    [{ k: 'reps', label: 'replicates', value: 1000 }, { k: 'seed', label: 'seed', value: 0 }, { k: 'skip', label: 'skipped share', value: 0.2, title: 'share of trades that never fill, in the skip resampling' },
     { k: 'slip', label: 'extra slippage bp', value: 10, title: 'mean of the exponential extra cost per trade, bp of notional' }, { k: 'limit', label: 'drawdown limit $', value: '', title: 'empty = 10x the median position notional' }],
    (v) => `/api/backtest/runs/${hash}/robustness?${new URLSearchParams(Object.entries(v).filter(([, x]) => x !== '' && x != null))}`, 'Compute'));
  main.append(mk('h3', { className: 'sec', textContent: 'Events' }), eventsTable(run));
  main.append(mk('h3', { className: 'sec', id: 'tradesHead', textContent: 'Trades' }), mk('div', { id: 'trades' }));
  status(`run ${hash}: ${s.n_closed} closed trades · drawing figures…`);
  loadTrades();
  try {
    const f = await j(`/api/backtest/runs/${hash}/figures`);
    if (!CUR || CUR.run.config.run_hash !== hash) return;
    if (c.grid) {
      try {
        const g = await j(`/api/backtest/grids/${c.grid.id}`);
        gridBox.append(mk('div', { className: 'note', textContent: `This run is one cell of a grid of ${c.grid.axes.map((a) => a.key).join(' x ')} (this cell: ${c.grid.coords.join(' / ')}). ${g.n_saved} of ${g.n_cells} cells are saved${g.pending.length ? `; ${g.pending.length} still running: reload to include them` : ''}. Every cell is drawn and none is chosen.` }));
        const gc = mk('div', { className: 'cardsgrid' }); gridBox.append(gc);
        for (const cd of g.cards) renderCard(gc, cd);
        gridBox.append(toolSection('Walk-forward over the grid', 'In each fold the cell with the best criterion on the train window is chosen and scored on the test window after it, using the saved cells (no re-run). Ticker-blocked (CLAUDE.md): a test event whose ticker also appears in the train window is dropped and counted. Compared with a random choice of cell per fold and with every fixed cell over the same test events. A sensitivity on the events kept: nothing is re-selected from data that was not kept.',
          [{ k: 'train_months', label: 'train months', value: 24 }, { k: 'test_months', label: 'test months', value: 12 }, { k: 'step_months', label: 'step months', value: 12 }, { k: 'mode', label: 'train window', value: 'anchored', options: ['anchored', 'rolling'] },
           { k: 'criterion', label: 'choose by', value: 'mean_net_bp', options: ['mean_net_bp', 'median_net_bp', 'total_pnl_usd', 't_stat'] }, { k: 'min_trades', label: 'min train trades', value: 20, title: 'a cell needs this many closed trades in the train window to be eligible' },
           { k: 'reps', label: 'null draws', value: 1000 }, { k: 'seed', label: 'seed', value: 0 }],
          (v) => `/api/backtest/grids/${c.grid.id}/walkforward?${new URLSearchParams(v)}`, 'Run walk-forward'));
      } catch (e) { gridBox.append(mk('div', { className: 'err', textContent: `grid: ${e.message}` })); }
    }
    if (c.sweep) { try { const sw = await j(`/api/backtest/sweeps/${c.sweep.id}`); f.cards.unshift({ ...sw.card, wide: true, notes: [...sw.card.notes, sw.pending.length ? `${sw.pending.length} more runs of this sweep are still running: reload to include them.` : `${sw.n_saved} of ${sw.values.length} runs saved.`] }); } catch (e) { /* the sweep card is optional */ } }
    for (const cd of f.cards) renderCard(cards, cd);
    status(`run ${hash}: ${s.n_closed} closed trades · ${f.cards.length} figures`);
  } catch (e) { cards.append(mk('div', { className: 'err', textContent: `figures: ${e.message}` })); status(''); }
}

/** How the orders executed (summary.execution, backtest/metrics.py execution()): the resting entry's fill rate, how much of the size filled, the take-profit's passive share,
 * and the fees. Null for a run of plain market orders without fees. */
function execTiles(x, st) {
  if (!x) return null;
  const pct = (v, d = 1) => (v == null || !Number.isFinite(v) ? '–' : `${(100 * v).toFixed(d)}%`);
  const t = mk('div', { className: 'tiles' });
  const L = x.limit, T = x.take, F = x.fees;
  if (L) {
    t.append(kv('resting-entry fill rate', pct(L.fill_rate), '', `${L.filled.toLocaleString()} of ${L.posted.toLocaleString()} postings filled${L.ci95 ? ` · Wilson [${pct(L.ci95[0])}–${pct(L.ci95[1])}]` : ''} · ${st.limit_fill || 'through'} fills`));
    const ff = L.fill_frac;
    if (ff && ff.n) t.append(kv('size filled', pct(ff.mean, 0), '', `mean share of the requested shares · full size ${L.full_size} of ${L.n_resting_fills} · median ${pct(ff.median, 0)} · p5 ${pct(ff.p5, 0)}`));
    if (L.liquidity) t.append(kv('entry liquidity', Object.entries(L.liquidity).map(([k, v]) => `${v} ${k}`).join(' · '), '', 'maker = rested and filled by prints; taker = marketable on arrival, bought at the ask'));
  }
  if (T) t.append(kv('take-profit sold passively', pct(T.mean_passive_frac, 0), '', `mean share of the position · all ${T.full} · part ${T.partial} · none ${T.none} (n ${T.n}); the rest sold at the bid by the stop rules`));
  if (F) {
    const fb = F.fees_bp || {};
    t.append(kv('fees', `${sg(-fb.mean)} bp`, 'neg', `${st.fees || ''} schedule · median ${sg(-fb.median)} bp · ${F.fees_cents && F.fees_cents.mean != null ? `${(-F.fees_cents.mean).toFixed(2)} ¢/share · ` : ''}total ${usd(-(F.total_usd || 0))} (n ${F.n}); already inside net`));
  }
  const box = mk('div');
  box.append(mk('h3', { className: 'sec', textContent: 'Execution' }), t);
  if (L) box.append(mk('div', { className: 'note', textContent: `A posting is a resting buy that reached the market; it fills only on the evidence of the ${st.limit_fill || 'through'} model (through: exchange prints priced through the order). Postings that expired or were cancelled at a halt count as unfilled. Judge resting orders under through; queue is the optimistic bound and touch the naive control.` }));
  return box;
}

/** The user's own note and star on a run, saved on the server as it is typed (user/strategy_library.json; the same note shows in the strategy library). */
function noteBox(hash) {
  const r = RUNS.find((x) => x.hash === hash) || {}, box = mk('div', { style: 'margin:8px 0;display:flex;gap:8px;align-items:flex-start' });
  const star = mk('span', { className: `star${r.star ? ' on' : ''}`, title: 'star this run', style: 'font-size:20px;cursor:pointer;color:' + (r.star ? '#c9a04e' : '#8b8f94') }, icon(r.star ? 'star-fill' : 'star'));
  const ta = mk('textarea', { value: r.note || '', placeholder: 'Your note on this run (saved as you type)…', rows: 2, maxLength: 5000, style: 'flex:1;max-width:110ch;background:var(--bg);color:var(--text);border:1px solid var(--line);border-radius:3px;padding:4px 6px;font:12.5px "Source Sans 3", Segoe UI,sans-serif;resize:vertical' });
  const ind = mk('span', { className: 'dim small', style: 'min-width:150px' });
  let t = null, dirty = false;
  const put = (body, keep = false) => fetch(`/api/backtest/runs/${hash}/note`, { method: 'PUT', keepalive: keep, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(async (x) => { if (!x.ok) throw new Error((await x.json().catch(() => ({}))).error || `HTTP ${x.status}`); });
  const flush = async (keep = false) => { clearTimeout(t); if (!dirty) return; dirty = false; ind.textContent = 'saving…'; try { await put({ note: ta.value }, keep); const e = RUNS.find((x) => x.hash === hash); if (e) e.note = ta.value; ind.textContent = `saved ${new Date().toLocaleTimeString()}`; } catch (e) { dirty = true; ind.textContent = `NOT SAVED: ${e.message}`; ind.style.color = '#d9645f'; } };
  ta.addEventListener('input', () => { dirty = true; ind.textContent = 'unsaved…'; ind.style.color = ''; clearTimeout(t); t = setTimeout(flush, 800); });
  ta.addEventListener('blur', () => flush());
  window.addEventListener('beforeunload', () => flush(true));
  star.onclick = async () => { const on = !star.classList.contains('on'); try { await put({ star: on }); star.classList.toggle('on', on); star.style.color = on ? '#c9a04e' : '#8b8f94'; star.replaceChildren(icon(on ? 'star-fill' : 'star')); const e = RUNS.find((x) => x.hash === hash); if (e) e.star = on; drawList(); } catch (e) { ind.textContent = `NOT SAVED: ${e.message}`; ind.style.color = '#d9645f'; } };
  box.append(star, ta, ind);
  return box;
}

function sortable(rows, cols, opts = {}) {
  let key = opts.sort || null, dir = -1;
  const wrap = mk('div', { className: 'tw' }), tbl = mk('table', { className: 't' });
  const draw = () => {
    tbl.textContent = '';
    tbl.append(mk('tr', {}, ...cols.map((c) => { const th = mk('th', { textContent: c.h + (key === c.k ? (dir < 0 ? ' ▼' : ' ▲') : ''), className: c.left ? 'l' : '' }); th.onclick = () => { if (key === c.k) dir = -dir; else { key = c.k; dir = -1; } draw(); }; return th; })));
    const rr = key ? [...rows].sort((a, b) => ((a[key] ?? -Infinity) > (b[key] ?? -Infinity) ? 1 : -1) * dir) : rows;
    for (const r of rr) tbl.append(mk('tr', {}, ...cols.map((c) => { const td = mk('td', { className: `${c.left ? 'l ' : ''}${c.cls ? c.cls(r) : ''}` }); if (c.node) td.append(c.node(r)); else td.textContent = c.f ? c.f(r[c.k], r) : (r[c.k] ?? ''); return td; })));
  };
  draw(); wrap.append(tbl); return wrap;
}

function eventsTable(run) {
  const rows = run.events;
  const cols = [
    { k: 'ticker', h: 'event', left: true, node: (r) => mk('a', { href: `/?bt=${run.config.run_hash}#${r.date}/${r.ticker}`, target: '_blank', textContent: `${r.ticker} ${r.date}`, title: 'open this event in the terminal with the trades on the chart' }) },
    { k: 'first_seen', h: 'first-seen', f: (v) => (v ? 'yes' : '') }, { k: 'segment', h: '+30% in', left: true }, { k: 'momentum_pct', h: 'mom %', f: (v) => (v == null ? '' : v.toFixed(1)) },
    { k: 'n_trades', h: 'trades' }, { k: 'n_open', h: 'open', f: (v) => v || '' }, { k: 'mean_net_bp', h: 'mean net bp', f: (v) => sg(v, 0), cls: (r) => cl(r.mean_net_bp) }, { k: 'pnl_usd', h: 'P&L', f: usd, cls: (r) => cl(r.pnl_usd) },
    { k: 'compute_ms', h: 'ms', f: (v) => Math.round(v) }, { k: 'error', h: 'error', left: true, f: (v) => v || '' },
  ];
  const w = sortable(rows, cols, { sort: 'pnl_usd' });
  for (const a of w.querySelectorAll('a')) a.addEventListener('contextmenu', (ev) => { ev.preventDefault(); const [tk, dt] = a.textContent.split(' '); tradeFilter = { ticker: tk, date: dt }; tradeOff = 0; loadTrades(); $('#tradesHead').scrollIntoView(); });
  w.append(mk('div', { className: 'dim small', style: 'padding:4px 6px', textContent: 'Click a column to sort. Right-click an event to list only its trades below.' }));
  return w;
}

async function loadTrades() {
  const box = $('#trades'); if (!box || !CUR) return;
  const h = CUR.run.config.run_hash, lim = 300;
  const qs = new URLSearchParams({ offset: tradeOff, limit: lim, ...(tradeFilter || {}) });
  let d;
  try { d = await j(`/api/backtest/runs/${h}/trades?${qs}`); } catch (e) { box.textContent = e.message; return; }
  box.textContent = '';
  $('#tradesHead').textContent = `Trades${tradeFilter ? ` — ${tradeFilter.ticker} ${tradeFilter.date}` : ''} (${d.n})`;
  const cols = [
    { k: 'ticker', h: 'event', left: true, node: (r) => mk('a', { href: `/?bt=${CUR.run.config.run_hash}#${r.date}/${r.ticker}`, target: '_blank', textContent: `${r.ticker} ${r.date}`, title: 'open this event in the terminal with the trades on the chart' }) }, { k: 'i', h: '#' },
    { k: 'entry_t', h: 'bought', f: (v) => clock(v) }, { k: 'entry_px', h: 'px', f: (v) => (v == null ? '' : v.toFixed(v < 1 ? 4 : 2)) }, { k: 'exit_t', h: 'sold', f: (v, r) => (r.status === 'closed' ? clock(v) : 'open') },
    { k: 'exit_px', h: 'px', f: (v) => (v == null ? '' : v.toFixed(v < 1 ? 4 : 2)) }, { k: 'exit_reason', h: 'why', left: true, f: (v, r) => (v || '') + (r.spans_halt ? ' · halt' : '') }, { k: 'hold_s', h: 'held s', f: (v) => (v == null ? '' : v.toFixed(1)) },
    { k: 'gross_bp', h: 'gross bp', f: (v) => sg(v, 0), cls: (r) => cl(r.gross_bp) }, { k: 'net_bp', h: 'net bp', f: (v) => sg(v, 0), cls: (r) => cl(r.net_bp) }, { k: 'net_stack_bp', h: 'stack bp', f: (v) => sg(v, 0), cls: (r) => cl(r.net_stack_bp) },
    { k: 'net_cents', h: 'net ¢', f: (v) => sg(v, 1), cls: (r) => cl(r.net_cents) }, { k: 'pnl_usd', h: 'P&L', f: usd, cls: (r) => cl(r.pnl_usd) },
  ];
  const pc = (v) => (v == null ? '' : `${Math.round(100 * v)}%`);
  if (d.trades.some((r) => r.order === 'limit')) cols.splice(4, 0, { k: 'limit_px', h: 'limit', f: (v) => (v == null ? '' : v.toFixed(v < 1 ? 4 : 2)) }, { k: 'fill_frac', h: 'filled', f: (v, r) => (r.order !== 'limit' ? '' : r.fill_evidence === 'marketable' ? 'taker' : pc(v)) });
  if (d.trades.some((r) => r.exit_passive_frac != null)) cols.splice(cols.findIndex((c) => c.k === 'exit_reason') + 1, 0, { k: 'exit_passive_frac', h: 'passive', f: pc });
  if (d.trades.some((r) => r.fees_bp)) cols.splice(cols.findIndex((c) => c.k === 'net_bp') + 1, 0, { k: 'fees_bp', h: 'fees bp', f: (v) => (v ? sg(-v, 1) : '') });
  box.append(sortable(d.trades, cols));
  const nav = mk('div', { className: 'small dim', style: 'padding:6px 0;display:flex;gap:8px;align-items:center' });
  const go = (o) => { tradeOff = Math.max(0, o); loadTrades(); };
  nav.append(iconBtn(mk('button', { className: 'p', disabled: tradeOff === 0, onclick: () => go(tradeOff - lim) }), 'chev-left', '‹ prev', 'previous trades'), mk('span', { textContent: `${Math.min(d.n, tradeOff + 1)}–${Math.min(d.n, tradeOff + lim)} of ${d.n}` }),
    iconBtn(mk('button', { className: 'p', disabled: tradeOff + lim >= d.n, onclick: () => go(tradeOff + lim) }), 'chev-right', 'next ›', 'next trades'));
  if (tradeFilter) nav.append(mk('button', { className: 'p', textContent: 'all trades', onclick: () => { tradeFilter = null; go(0); } }));
  box.append(nav);
}

$('#find').addEventListener('input', drawList);
const setTab = (lib, finds = false, agents = false, studies = false) => { if (STUDYMOD && !studies) STUDYMOD.leave(); $('#tabStudies').classList.toggle('on', studies); $('#wrap').classList.toggle('lib', lib); $('#tabAgents').classList.toggle('on', agents); $('#tabLib').classList.toggle('on', lib && !finds && !agents && !studies); $('#tabFind').classList.toggle('on', finds); $('#tabRuns').classList.toggle('on', !lib); };
let FINDMOD = null, STUDYMOD = null;
async function showStudies(cid, sid, msg) {
  setTab(true, false, false, true);
  try { STUDYMOD = STUDYMOD || await import('/static/app/studies.js'); } catch (e) { status(`could not load the studies: ${e.message}`, true); return; }
  status('');
  await STUDYMOD.show({ side: $('#libside'), main: $('#libmain'), cid, sid, msg });
}
async function showFindings(fid) {
  setTab(true, true);
  try { FINDMOD = FINDMOD || await import('/static/app/findingspanel.js'); } catch (e) { status(`could not load the findings: ${e.message}`, true); return; }
  status('');
  await FINDMOD.show({ side: $('#libside'), main: $('#libmain'), fid });
}
async function showLibrary(sid) {
  setTab(true);
  try { LIBMOD = LIBMOD || await import('/static/app/library.js'); } catch (e) { status(`could not load the library: ${e.message}`, true); return; }
  status('');
  await LIBMOD.show({ side: $('#libside'), main: $('#libmain'), sid });
}
let AGENTMOD = null;
async function showAgents(rid, aid) {
  setTab(true, false, true);
  try { AGENTMOD = AGENTMOD || await import('/static/app/agentruns.js'); } catch (e) { status(`could not load the agent runs: ${e.message}`, true); return; }
  await AGENTMOD.show({ side: $('#libside'), main: $('#libmain'), rid, aid, status });
}
let FILEMOD = null;
async function showFile(path) {
  setTab(true, true);
  try { FINDMOD = FINDMOD || await import('/static/app/findingspanel.js'); FILEMOD = FILEMOD || await import('/static/app/fileview.js'); } catch (e) { status(`could not load the viewer: ${e.message}`, true); return; }
  status('');
  await FINDMOD.show({ side: $('#libside'), main: $('#libmain'), fid: null, file: path, view: FILEMOD.show });
}
const fromHash = () => {
  const h = location.hash.replace('#', '');
  if (h.startsWith('file/')) { if (LIBMOD) LIBMOD.leave(); showFile(h.slice(5).split('/').map(decodeURIComponent).join('/')); return; }
  if (h === 'library' || h.startsWith('library/')) { showLibrary(h.split('/')[1] || null); return; }
  if (h === 'findings' || h.startsWith('findings/')) { if (LIBMOD) LIBMOD.leave(); showFindings(h.split('/')[1] || null); return; }
  if (h === 'studies' || h.startsWith('studies/')) { if (LIBMOD) LIBMOD.leave(); showStudies(...h.split('/').slice(1, 4)); return; }
  if (h === 'agents' || h.startsWith('agents/')) { if (LIBMOD) LIBMOD.leave(); showAgents(h.split('/')[1] || null, h.split('/')[2] || null); return; }
  if (LIBMOD) LIBMOD.leave();
  setTab(false);
  if (/^[0-9a-f]{6,32}$/.test(h)) { LASTRUN = h; openRun(h); }
};
$('#tabRuns').addEventListener('click', (e) => { e.preventDefault(); location.hash = LASTRUN || (RUNS[0] && RUNS[0].hash) || ''; if (!location.hash) fromHash(); });
window.addEventListener('hashchange', fromHash);
loadRuns().then(() => { fromHash(); if (!location.hash && RUNS.length) location.hash = RUNS[0].hash; });
window.__bt = { openRun, loadRuns };
