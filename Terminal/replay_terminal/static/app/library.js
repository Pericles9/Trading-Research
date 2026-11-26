// The strategy library (/backtest#library): every strategy, its saved backtest runs, and the user's own notes, status, tags and log. Everything typed here is saved on the server
// (user/strategy_library.json, atomic, with the previous version kept as .bak) as it is typed, and flushed before the page changes or closes: nothing here needs a Save button or a re-run.
import { icon, button as iconBtn } from './icons.js';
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

let LIST = null, CUR = null, ENV = null;                         // the strategy list, the strategy on show, the page hooks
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
  LIST = await api('/api/backtest/library');
  drawList();
}
function match(s, q) {
  if (!q) return true;
  const hay = [s.id, s.name, s.category, s.doc, s.verdict, ...(s.tags || [])].join(' ').toLowerCase();
  return q.toLowerCase().split(/\s+/).filter(Boolean).every((w) => hay.includes(w));
}
function drawList() {
  const side = ENV.side; side.textContent = '';
  const q = mk('input', { type: 'text', placeholder: 'search: name, tag, category, note…', value: filt.q, spellcheck: false });
  const st = mk('select'); st.add(new Option('any status', '')); st.add(new Option('no status yet', '-'));
  for (const s of LIST.statuses) st.add(new Option(s, s)); st.value = filt.status;
  const only = mk('label', { className: 'dim small', style: 'display:flex;gap:6px;align-items:center;margin-bottom:4px' }, mk('input', { type: 'checkbox', checked: filt.onlyRuns }), 'only strategies with saved runs');
  q.oninput = () => { filt.q = q.value; drawItems(); }; st.onchange = () => { filt.status = st.value; drawItems(); }; only.firstChild.onchange = () => { filt.onlyRuns = only.firstChild.checked; drawItems(); };
  const box = mk('div', { id: 'lslist' });
  side.append(q, st, only, box);
  const drawItems = () => {
    box.textContent = '';
    const rows = LIST.strategies.filter((s) => match(s, filt.q) && (!filt.status || (filt.status === '-' ? !s.status : s.status === filt.status)) && (!filt.onlyRuns || s.n_runs));
    if (!rows.length) box.append(mk('div', { className: 'dim small', textContent: 'no strategy matches' }));
    let cat = null;
    for (const s of rows.sort((a, b) => (a.category > b.category ? 1 : a.category < b.category ? -1 : a.name.localeCompare(b.name)))) {
      if (s.category !== cat) { cat = s.category; box.append(mk('div', { className: 'lcat', textContent: cat })); }
      const d = mk('div', { className: `ls${CUR === s.id ? ' on' : ''}` });
      d.append(mk('div', { className: 't' }, mk('b', { textContent: s.name }), ...(s.status ? [mk('span', { className: `st ${s.status}`, textContent: s.status })] : [])));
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
function intro() {
  const m = ENV.main; m.textContent = '';
  const n = LIST.strategies, by = (k) => n.filter((s) => s.status === k).length;
  m.append(mk('h2', { textContent: 'Strategy library' }),
    mk('div', { className: 'note', textContent: `${n.length} strategies (${n.filter((s) => s.n_runs).length} with saved runs). Pick one on the left: what it is, every saved backtest of it, and a place for your notes, a status, tags and a dated log. `
      + 'Backtest results are saved when a run finishes (user/backtests/) and are never re-run to be shown; what you type here is saved as you type (user/strategy_library.json).' }),
    mk('div', { className: 'small dim', style: 'line-height:1.8', textContent: `by status: ${LIST.statuses.map((s) => `${s} ${by(s)}`).join(' · ')} · none ${n.filter((s) => !s.status).length}` }));
  const bad = Object.entries(LIST.errors || {});
  if (bad.length) m.append(mk('div', { className: 'note warn', textContent: `${bad.length} strategy file(s) are not offered: ${bad.map(([k, v]) => `${k} (${String(v).split('\n')[0]})`).join('; ')}` }));
}

async function showStrategy(sid) {
  await flushAll(); SAVERS.clear();
  CUR = sid; drawList();
  const m = ENV.main; m.textContent = '';
  let d;
  try { d = await api(`/api/backtest/library/${sid}`); } catch (e) { m.append(mk('div', { className: 'err', textContent: `${sid}: ${e.message}` })); return; }
  if (CUR !== sid) return;
  const sp = d.spec, rec = d.notes;
  const head = mk('div', { className: 'head' });
  head.append(mk('h2', { textContent: sp ? sp.name : sid }));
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
  try { await loadList(); } catch (e) { env.main.textContent = ''; env.main.append(mk('div', { className: 'err', textContent: `could not load the library: ${e.message}` })); return; }
  if (env.sid) await showStrategy(env.sid); else { await flushAll(); SAVERS.clear(); CUR = null; drawList(); intro(); }
}
export const leave = () => flushAll();
