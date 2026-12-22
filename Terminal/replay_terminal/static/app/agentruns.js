// Agent runs (/backtest#agents, #agents/<run>, #agents/<run>/<agent>): what every agent did, not only what it produced - the setups it tried and dropped, every backtest it ran (with the ones its report
// left out marked), the skeptics' checks, its charts, and each step with the command and the output. The server (agent/runs.py) builds this from the agents' own transcripts; this page only reads.
// Transcripts are free text: everything is set with textContent / DOM nodes, never innerHTML.
import { linkFor, markdown } from '/static/app/fileview.js';
const mk = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); for (const k of kids) if (k != null && k !== '') e.append(k); return e; };
const api = async (u, method = 'GET') => { const r = await fetch(u, { method }); const t = await r.json().catch(() => ({ error: `HTTP ${r.status}` })); if (!r.ok) throw new Error(t.error || `HTTP ${r.status}`); return t; };
const when = (t) => (t ? new Date(t * 1000).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '');
const clock = (t) => (t ? new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '');
const dur = (s) => (s == null || !Number.isFinite(s) ? '' : s < 90 ? `${Math.round(s)} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`);
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
const KIND = { said: ['said', '#d8dadd'], user: ['you said', '#e58fc0'], looked: ['looked', '#70757c'], screened: ['screened data', '#a79bd8'], wrote: ['wrote a file', '#6aaec6'], built: ['built', '#3f7fd1'], backtest: ['backtest', '#c9a04e'],
  tested: ['tested code', '#9bc46a'], recorded: ['recorded', '#3da57f'], waited: ['waited', '#43474d'], limit: ['usage limit', '#d9645f'] };
const STATUS = { survived_confirmation: ['survived', '#3da57f'], failed_confirmation: ['failed confirmation', '#d9645f'], discovery_only: ['never confirmed', '#c9a04e'], abandoned: ['dropped', '#8b8f94'],
  holds: ['holds', '#3da57f'], weakened: ['weakened', '#c9a04e'], refuted: ['refuted', '#d9645f'], unverified: ['not checked', '#8b8f94'] };
const badge = (text, color) => mk('span', { textContent: text, style: `display:inline-block;padding:0 6px;border-radius:3px;font-size:11px;white-space:nowrap;border:1px solid ${color};color:${color}` });
const stat = (s) => badge(...(STATUS[s] || [String(s || '–').replaceAll('_', ' '), '#8b8f94']));
const h3 = (t) => mk('h3', { className: 'sec', textContent: t });
const small = (t) => mk('div', { className: 'dim small', textContent: t, style: 'max-width:900px;margin:2px 0 6px' });
const pre = (t) => mk('pre', { textContent: t, style: 'background:#16181b;padding:8px;margin:4px 0;overflow:auto;max-height:460px;font-size:12px;white-space:pre-wrap;overflow-wrap:anywhere' });
const md = (t) => markdown(String(t || ''), '');
let ENV = null, RUNS = null, LAST_SYNC = 0, TOKEN = 0, TOUCHED = false;
const RUN = new Map();
const fail = (e) => { ENV.main.textContent = ''; ENV.main.append(mk('div', { className: 'err', textContent: `agent runs: ${e.message}` })); };

const state = (a) => (a.id === 'main' ? ['the session', '#6aaec6'] : a.state === 'finished' ? ['finished', '#3da57f'] : [a.state, '#d9645f']);
function drawSide() {
  const s = ENV.side; s.textContent = '';
  s.append(mk('button', { className: 'p', textContent: 'read new transcripts', title: 'Looks for agent sessions on this repository that are new or have moved on. This also happens when the page opens.', onclick: () => sync(true) }),
    mk('div', { className: 'dim small', style: 'margin:6px 0', textContent: `${plural(RUNS.length, 'run')}, newest first` }));
  for (const r of RUNS) {
    const open = r.id === ENV.rid;
    const d = mk('div', { className: `ls${open && !ENV.aid ? ' on' : ''}` }, mk('div', { className: 't' }, mk('b', { textContent: r.title })),
      mk('div', { className: 'h', textContent: `${when(r.start)} · ${plural(r.n_agents, 'agent')} · ${plural(r.n_steps, 'step')} · ${plural(r.n_backtests, 'backtest')}` }));
    d.onclick = () => { if (open && !ENV.aid) draw(); else location.hash = `agents/${r.id}`; };
    s.append(d);
    if (!open) continue;
    let ph = null;
    for (const a of order(r.agents)) {
      const p = a.id === 'main' ? 'Coordinator' : a.phase || 'Agents';
      if (p !== ph) { s.append(mk('div', { className: 'lcat', textContent: p, style: 'margin-left:12px' })); ph = p; }
      const e = mk('div', { className: `ls${a.id === ENV.aid ? ' on' : ''}`, style: 'margin-left:12px' }, mk('div', { className: 't' }, mk('b', { textContent: a.label }), a.state !== 'finished' && a.id !== 'main' ? badge('stopped', '#d9645f') : ''),
        mk('div', { className: 'h', textContent: plural(a.n_steps, 'step') }));
      e.onclick = () => { location.hash = `agents/${r.id}/${a.id}`; };
      s.append(e);
    }
  }
}
const order = (ags) => { const ph = []; for (const a of [...ags].sort((x, y) => (x.start || 0) - (y.start || 0))) if (a.id !== 'main' && !ph.includes(a.phase)) ph.push(a.phase); return [...ags].sort((x, y) => (x.id === 'main' ? -1 : y.id === 'main' ? 1 : ph.indexOf(x.phase) - ph.indexOf(y.phase) || (x.start || 0) - (y.start || 0))); };

async function sync(force) {
  if (!force && Date.now() - LAST_SYNC < 60000) return;
  LAST_SYNC = Date.now(); ENV.status('reading new agent transcripts…');
  try {
    const o = await api('/api/agent-runs/sync', 'POST'), bad = Object.entries(o.failed);
    ENV.status(bad.length ? `could not read ${bad.map(([k, v]) => `${k} (${v})`).join(', ')}` : o.imported.length ? `updated ${plural(o.imported.length, 'run')}` : 'up to date');
    if (!o.imported.length) return;
    o.imported.forEach((i) => RUN.delete(i)); RUNS = (await api('/api/agent-runs')).runs;
    if (!/^#agents(\/|$)/.test(location.hash)) return;
    drawSide();
    if (ENV.aid || (ENV.rid && !o.imported.includes(ENV.rid))) return;
    if (TOUCHED) ENV.status('this run has moved on; open it again on the left to see the new steps');      // what is being read is left as it is
    else await draw();
  } catch (e) { ENV.status(`could not read the transcripts: ${e.message}`); }
}

const num = (v, d = 0) => (v == null ? '–' : v.toLocaleString([], { maximumFractionDigits: d, minimumFractionDigits: d }));
function table(cols, rows, sort = null, dir = 1) {                                                         // cols: {h, v: sort value, n: node or text, l: left aligned}
  const t = mk('table', { className: 't' }), box = mk('div', { className: 'tw', style: 'max-height:520px' }, t);
  const draw = () => {
    t.textContent = '';
    const hr = mk('tr');
    cols.forEach((c, i) => hr.append(mk('th', { className: c.l ? 'l' : '', textContent: c.h + (sort === i ? (dir > 0 ? ' ▲' : ' ▼') : ''), title: c.t || '', onclick: () => { dir = sort === i ? -dir : 1; sort = i; draw(); } })));
    t.append(hr);
    const val = (r) => cols[sort].v(r);
    for (const r of sort == null ? rows : [...rows].sort((a, b) => { const x = val(a), y = val(b); return x == null ? 1 : y == null ? -1 : (x < y ? -1 : x > y ? 1 : 0) * dir; }))
      t.append(mk('tr', {}, ...cols.map((c) => mk('td', { className: c.l ? 'l' : '' }, (c.n || c.v)(r) ?? '–'))));
  };
  draw(); return box;
}
function backtests(rows, rid, showAgent) {
  const args = (p) => Object.entries(p || {}).map(([k, v]) => `${k} ${v}`).join(', ');
  const box = table([
    { h: 'run', l: true, v: (r) => r.hash, n: (r) => mk('a', { href: `#${r.hash}`, textContent: r.hash }) },
    { h: 'strategy', l: true, v: (r) => r.strategy, n: (r) => mk('a', { href: `#library/${r.strategy}`, textContent: r.strategy }) },
    ...(showAgent ? [{ h: 'agent', l: true, v: (r) => r.agent, n: (r) => mk('a', { href: `#agents/${rid}/${r.aid}`, textContent: r.agent }) }] : []),
    { h: 'settings tried', l: true, v: (r) => args(r.params), n: (r) => mk('span', { textContent: args(r.params).slice(0, 90), title: args(r.params) }) },
    { h: 'events', l: true, v: (r) => r.events_desc, n: (r) => mk('span', { textContent: (r.events_desc || r.tier || '').slice(0, 48), title: r.events_desc || '' }) },
    { h: 'trades', v: (r) => r.n, n: (r) => num(r.n) },
    { h: 'net bp', v: (r) => r.mean_net_bp, n: (r) => mk('span', { className: r.mean_net_bp > 0 ? 'pos' : 'neg', textContent: num(r.mean_net_bp) }) },
    { h: '95% range', v: (r) => r.ci_lo, n: (r) => (r.ci_lo == null ? '–' : `${num(r.ci_lo)} to ${num(r.ci_hi)}`), t: 'interval of the mean, resampling whole tickers' },
    { h: 'random p', v: (r) => r.control_p_ge, n: (r) => num(r.control_p_ge, 3), t: 'share of random-entry runs that did as well' },
    { h: 'in the report', l: true, v: (r) => String(r.reported), n: (r) => (r.reported == null ? '–' : r.reported ? 'yes' : badge('left out', '#c9a04e')) },
    { h: 'made', v: (r) => r.created, n: (r) => when(r.created) },
  ], rows, showAgent ? 10 : 9);
  const left = rows.filter((r) => r.reported === false).length;
  return [small(`${plural(rows.length, 'saved backtest')}, oldest first. ${left ? `${left} are marked "left out": the agent's final report does not name that run. Development-sample and re-check runs often are; the numbers are here either way. ` : ''}Runs are matched to agents by time and by the run named in the transcript.`), box];
}
function setups(rows, rid, showAgent) {
  const out = mk('div');
  for (const c of rows) {
    const body = mk('div', { style: 'padding:2px 10px 10px 22px;max-width:1000px' });
    const d = mk('details', { style: 'border:1px solid var(--line);border-radius:3px;margin:4px 0;background:#121415' },
      mk('summary', { style: 'cursor:pointer;padding:5px 8px' }, stat(c.status || c.verdict), ' ', mk('b', { textContent: c.strategy_id || '(unnamed)' }), c.side ? ` ${c.side}` : '', showAgent ? mk('span', { className: 'dim small', textContent: `  ${c.agent}` }) : '',
        mk('div', { className: 'dim', style: 'margin:2px 0 0 14px;font-size:12px', textContent: String(c.description || c.problems || '').slice(0, 260) })), body);
    d.ontoggle = () => {
      if (!d.open || body.childNodes.length) return;
      for (const [k, v] of Object.entries(c)) if (!['strategy_id', 'status', 'verdict', 'side', 'agent', 'aid'].includes(k) && v) body.append(mk('div', { className: 'dim small', textContent: k.replaceAll('_', ' '), style: 'margin-top:8px' }), md(typeof v === 'string' ? v : JSON.stringify(v)));
      if (showAgent) body.append(mk('a', { href: `#agents/${rid}/${c.aid}`, textContent: `everything ${c.agent} did` }));
    };
    out.append(d);
  }
  return out;
}
function charts(rows, rid) {
  const box = mk('div'), view = mk('div');
  for (const c of rows) box.append(mk('a', { href: `/api/agent-runs/${rid}/files/${c.file}`, textContent: c.name, title: c.path, style: 'margin-right:14px', onclick: (e) => {
    if (e.ctrlKey || e.metaKey) return; e.preventDefault(); view.textContent = '';
    view.append(mk('div', { className: 'dim small', textContent: c.path, style: 'margin-top:6px' }), c.name.endsWith('.png') ? mk('img', { src: e.currentTarget.href, style: 'max-width:100%' }) : Object.assign(mk('iframe', { src: e.currentTarget.href, style: 'width:100%;height:720px;border:1px solid var(--line);background:#fff' }), { sandbox: 'allow-scripts' }));
  } }));
  box.append(view); return box;
}
const tiles = (kv) => mk('div', { className: 'tiles' }, ...kv.map(([k, v, s]) => mk('div', { className: 'kv' }, mk('span', { className: 'k', textContent: k }), mk('span', { className: 'v', textContent: v }), s ? mk('span', { className: 's', textContent: s }) : '')));
const tally = (rows, key) => { const c = {}; for (const r of rows) { const k = (STATUS[r[key]] || [r[key]])[0]; c[k] = (c[k] || 0) + 1; } return Object.entries(c).map(([k, v]) => `${v} ${k}`).join(', '); };

// ---- the lanes: the run against time, one lane per agent. A lane splits off the agent it follows from, and merges back into the coordinator when the agent reports; one that never reported ends in a cross.
const NS = 'http://www.w3.org/2000/svg';
const sv = (tag, at = {}, ...kids) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(at)) e.setAttribute(k, v); for (const k of kids) e.append(k); return e; };
const IDLE = 900, GAP = 34;                                                                                  // seconds with no agent working before the axis is folded; pixels a fold takes
function axis(ags, width) {
  const iv = ags.flatMap((a) => a.marks.filter((k) => k[0]).map((k) => [k[0], k[0] + Math.min(k[3], IDLE)]).concat(a.id === 'main' ? [] : [[a.start, a.start], [a.end, a.end]])).sort((x, y) => x[0] - y[0]);
  const seg = [];
  for (const [s, e] of iv) { const l = seg[seg.length - 1]; if (l && s - l[1] < IDLE) l[1] = Math.max(l[1], e); else seg.push([s, e]); }
  const live = seg.reduce((n, [s, e]) => n + e - s, 0) || 1, k = Math.max(0.0001, (width - GAP * (seg.length - 1)) / live);
  let x = 0; const at = seg.map(([s, e]) => { const o = { s, e, x }; x += (e - s) * k + GAP; return o; });
  return { seg: at, k, x: (t) => { let p = at[0]; for (const o of at) { if (t < o.s) break; p = o; } return p.x + (Math.min(Math.max(t, p.s), p.e) - p.s) * k + (t > p.e && p !== at[at.length - 1] ? Math.min(GAP, GAP * (t - p.e) / (at[at.indexOf(p) + 1].s - p.e)) : 0); } };
}
function laneOrder(ags) {                                                                                    // each agent under the one it follows from
  const out = [], add = (a) => { out.push(a); ags.filter((b) => b.parent === a.id).sort((x, y) => (x.start || 0) - (y.start || 0)).forEach(add); };
  ags.filter((a) => a.id === 'main').forEach(add);
  return out.concat(ags.filter((a) => !out.includes(a)));
}
function lanes(run, ags0) {
  const ags = laneOrder(ags0.filter((a) => a.marks)), H = 34, TOP = 26, L = 150, box = mk('div'), pick = mk('div'), wrap = mk('div', { style: 'overflow-x:auto;flex:1;min-width:0' });
  const names = mk('div', { style: `flex:0 0 ${L}px;padding-top:${TOP}px` });
  for (const a of ags) names.append(mk('a', { href: `#agents/${run.id}/${a.id}`, textContent: a.label, title: `${a.label}: ${a.state}, ${plural(a.n_steps, 'step')}`, style: `display:block;height:${H}px;line-height:${H}px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding-right:8px;font-size:12px` }));
  let zoom = 1, chosen = null;
  function paint() {
    const W = Math.max(500, (box.clientWidth || 1000) - L - 12) * zoom, ax = axis(ags, W - 44), X = (t) => 16 + ax.x(t), Y = (i) => TOP + i * H + H / 2, row = new Map(ags.map((a, i) => [a.id, i]));
    const svg = sv('svg', { width: W, height: TOP + ags.length * H + 6, role: 'group', 'aria-label': 'What each agent did over time', style: 'display:block' });
    let lastLabel = -99;
    ax.seg.forEach((o, i) => {
      const x = 16 + o.x, end = x + (o.e - o.s) * ax.k;
      if (i) svg.append(sv('rect', { x: x - GAP + 4, y: TOP - 4, width: GAP - 8, height: ags.length * H + 6, fill: '#1b1d20' }, sv('title', {}, `nobody working for ${dur(o.s - ax.seg[i - 1].e)}`)));
      const every = [300, 600, 900, 1800, 3600, 7200, 14400].find((d) => d * ax.k > 64) || 28800;
      for (const t of [o.s, ...Array.from({ length: Math.max(0, Math.ceil((o.e - o.s) / every)) }, (_, j) => (Math.floor(o.s / every) + 1 + j) * every)]) {
        const tx = 16 + o.x + (t - o.s) * ax.k; if (tx > end + 1 || tx - lastLabel < 62) continue; lastLabel = tx;
        svg.append(sv('line', { x1: tx, x2: tx, y1: TOP - 6, y2: TOP + ags.length * H, stroke: '#1f2124' }), sv('text', { x: Math.max(tx, 26), y: 12, fill: '#8b8f94', 'font-size': 10.5, 'text-anchor': 'middle' }, new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })));
      }
    });
    const link = (x1, y1, x2, y2, color, dash, tip) => svg.append(sv('path', { d: `M${x1},${y1} C${x1 + 12},${y1} ${x2 - 12},${y2} ${x2},${y2}`, fill: 'none', stroke: color, 'stroke-width': 1.6, ...(dash ? { 'stroke-dasharray': dash } : {}) }, sv('title', {}, tip)));
    const end = (a) => (a.id === 'main' ? run.end : a.end);
    ags.forEach((a, i) => {                                                                                  // branches and merges first, under the lanes
      if (a.id === 'main') return;
      const p = ags[row.get(a.parent)] || ags[0], pi = row.get(p.id), x = X(a.start), px = p.id === 'main' ? x - 14 : X(p.end);
      if (p.id !== 'main' && x - px > 26) svg.append(sv('line', { x1: px, x2: x - 14, y1: Y(pi), y2: Y(pi), stroke: '#6b6f75', 'stroke-dasharray': '2 4' }));
      link(Math.max(px, x - 14), Y(pi), x, Y(i), '#6aaec6', '', p.id === 'main' ? `${a.label} started` : `${a.label} started from what ${p.label} reported`);
      if (a.state === 'finished' && !ags.some((b) => b.parent === a.id)) link(X(a.end), Y(i), X(a.end) + 14, Y(0), '#3d6b58', '3 3', `${a.label} reported back`);
    });
    ags.forEach((a, i) => {
      const dead = a.id !== 'main' && a.state !== 'finished', y = Y(i), g = new Map();
      svg.append(sv('line', { x1: X(a.start), x2: X(end(a)), y1: y, y2: y, stroke: dead ? '#733634' : '#4a4e54', 'stroke-width': 2 }));
      if (dead) { const x = X(a.end) + 9; svg.append(sv('path', { d: `M${x - 4},${y - 4}L${x + 4},${y + 4}M${x + 4},${y - 4}L${x - 4},${y + 4}`, stroke: '#d9645f', 'stroke-width': 2 }, sv('title', {}, `${a.label}: ${a.state}`))); }
      a.marks.forEach((k, j) => { if (!k[0]) return; const c = Math.floor(X(k[0]) / 9); if (!g.has(c)) g.set(c, []); g.get(c).push(j); });
      for (const [c, js] of g) {
        const n = {}; for (const j of js) n[a.marks[j][1]] = (n[a.marks[j][1]] || 0) + 1;
        const h = Math.min(24, 7 + js.length * 2), errs = js.filter((j) => a.marks[j][2]).length, key = `${a.id}:${js[0]}:${js.length}`;
        const tip = `${a.label}, ${clock(a.marks[js[0]][0])}: ${Object.entries(n).map(([k, v]) => `${v} ${(KIND[k] || [k])[0]}`).join(', ')}${errs ? `; ${plural(errs, 'error')}` : ''}`;
        const m = sv('g', { tabindex: 0, role: 'button', 'aria-label': tip, style: 'cursor:pointer' }, sv('title', {}, tip), sv('rect', { x: c * 9 - 1, y: y - 13, width: 9, height: 26, fill: chosen === key ? '#3a3d42' : 'transparent' }));
        let yy = y - h / 2;
        for (const k of Object.keys(KIND)) if (n[k]) { const hh = h * n[k] / js.length; m.append(sv('rect', { x: c * 9, y: yy, width: 7, height: hh, fill: KIND[k][1] })); yy += hh; }
        if (errs) m.append(sv('circle', { cx: c * 9 + 3.5, cy: y - 15, r: 2, fill: '#d9645f' }));
        const go = () => { chosen = key; const left = wrap.scrollLeft; paint(); wrap.scrollLeft = left; open(a, js); };
        m.addEventListener('click', go); m.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
        svg.append(m);
      }
    });
    wrap.textContent = ''; wrap.append(svg);
  }
  async function open(a, js) {
    const key = chosen; pick.textContent = 'loading…';
    try {
      const d = await api(`/api/agent-runs/${run.id}/agents/${a.id}`); if (key !== chosen) return;
      pick.textContent = ''; pick.append(mk('div', { style: 'margin:8px 0 2px' }, mk('b', { textContent: a.label }), mk('span', { className: 'dim small', textContent: `  ${plural(js.length, 'step')} at this mark; click one for the command and what came back  ` }), mk('a', { href: `#agents/${run.id}/${a.id}`, textContent: 'everything it did' })), ...js.map((j) => stepRow(d.steps[j])));
    } catch (e) { pick.textContent = `could not load the steps: ${e.message}`; }
  }
  const zoomBy = (f) => { const mid = (wrap.scrollLeft + wrap.clientWidth / 2) / wrap.scrollWidth; zoom = Math.min(16, Math.max(1, zoom * f)); paint(); wrap.scrollLeft = mid * wrap.scrollWidth - wrap.clientWidth / 2; };
  const used = new Set(ags.flatMap((a) => a.marks.map((k) => k[1])));
  box.append(mk('div', { style: 'display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:2px 0 6px' }, mk('button', { className: 'p', textContent: 'zoom in', onclick: () => zoomBy(2) }), mk('button', { className: 'p', textContent: 'zoom out', onclick: () => zoomBy(0.5) }),
    ...Object.keys(KIND).filter((k) => used.has(k)).map((k) => mk('span', { className: 'small' }, mk('span', { style: `display:inline-block;width:9px;height:9px;margin-right:4px;background:${KIND[k][1]}` }), KIND[k][0]))),
    mk('div', { style: 'display:flex;border:1px solid var(--line);border-radius:3px;background:#121415;padding:4px 0 4px 8px' }, names, wrap), pick);
  let last = 0; new ResizeObserver(() => { if (box.clientWidth && Math.abs(box.clientWidth - last) > 4) { last = box.clientWidth; paint(); } }).observe(box);
  return box;
}

async function drawRun() {
  const r = RUN.get(ENV.rid) || await api(`/api/agent-runs/${ENV.rid}`), m = ENV.main, ags = order(r.agents), tok = TOKEN;
  RUN.set(ENV.rid, r); if (tok !== TOKEN) return;
  const flat = (k) => ags.flatMap((a) => (a[k] || []).map((x) => ({ ...x, agent: a.label, aid: a.id })));
  const cand = flat('candidates'), ver = flat('verdicts'), bts = flat('backtests'), ch = flat('charts');
  m.textContent = '';
  m.append(mk('h2', { textContent: r.title, style: 'margin:0 0 4px' }), mk('div', { className: 'dim small', textContent: `${when(r.start)} to ${when(r.end)} · session ${r.session}` }),
    mk('details', { style: 'margin:8px 0', open: r.request.length < 700 }, mk('summary', { className: 'dim small', textContent: 'What was asked', style: 'cursor:pointer' }), mk('div', { textContent: r.request, style: 'white-space:pre-wrap;max-width:900px' })),
    tiles([['agents', ags.length - 1, plural(ags.filter((a) => a.id !== 'main' && a.state !== 'finished').length, 'stopped early').replace('earlys', 'early')], ['steps', num(ags.reduce((s, a) => s + a.n_steps, 0)), `${ags.reduce((s, a) => s + a.n_errors, 0)} ended in an error`],
      ['setups reported', cand.length, tally(cand, 'status')], ['skeptic verdicts', ver.length, tally(ver, 'verdict')], ['backtests run', bts.length, `${bts.filter((b) => b.reported === false).length} left out of reports`], ['charts', ch.length]]),
    h3('How the run went'), small('Time runs left to right. A lane splits off where an agent starts and joins the coordinator (dashed) when it reports; a red cross is an agent that was cut off. Each bar is one or more steps, taller when there are more, with a red dot when one failed. Click a bar for its steps. Stretches where nobody worked are folded (grey).'),
    lanes(r, r.agents),
    h3('The agents'),
    table([{ h: 'agent', l: true, v: (a) => a.label, n: (a) => mk('a', { href: `#agents/${r.id}/${a.id}`, textContent: a.label }) }, { h: 'part', l: true, v: (a) => a.phase || '', n: (a) => a.phase || (a.id === 'main' ? 'ran the others' : '') }, { h: 'how it ended', l: true, v: (a) => a.state, n: (a) => badge(...state(a)) },
      { h: 'started', v: (a) => a.start, n: (a) => when(a.start) }, { h: 'open for', v: (a) => a.end - a.start, n: (a) => dur(a.end - a.start), t: 'first step to last, including waits and usage-limit pauses' }, { h: 'steps', v: (a) => a.n_steps }, { h: 'errors', v: (a) => a.n_errors },
      { h: 'backtests', v: (a) => a.backtests.length }, { h: 'files written', v: (a) => a.files.length, t: 'with the file tools; files written from a shell command are in the steps' }, { h: 'setups', v: (a) => a.candidates.length || a.verdicts.length }], ags));
  if (cand.length) m.append(h3('Setups tried'), small('Every setup the agents reported, including the ones that failed or were dropped. Open one for its rules and numbers.'), setups(cand, r.id, true));
  if (ver.length) m.append(h3('What the skeptics found'), small('A second agent tried to break each result. Open one for what it checked.'), setups(ver, r.id, true));
  if (bts.length) m.append(h3('Every backtest they ran'), ...backtests(bts, r.id, true));
  if (ch.length) m.append(h3('Charts'), charts(ch, r.id));
}

async function drawAgent() {
  const tok = TOKEN, m = ENV.main; m.textContent = ''; m.append(mk('div', { className: 'dim', textContent: 'loading…' }));
  const a = await api(`/api/agent-runs/${ENV.rid}/agents/${ENV.aid}`); if (tok !== TOKEN) return;
  m.textContent = '';
  m.append(mk('div', { className: 'small' }, mk('a', { href: `#agents/${ENV.rid}`, textContent: `← ${a.run.title}` })), mk('h2', { textContent: a.label, style: 'margin:4px 0' }),
    mk('div', { className: 'dim small' }, badge(...state(a)), ` ${a.phase ? `${a.phase} · ` : ''}${when(a.start)}, open for ${dur(a.end - a.start)} · ${plural(a.n_steps, 'step')}, ${a.n_errors} ended in an error${a.model ? ` · ${a.model}` : ''}${a.gone ? ' · its transcript is gone; this is the last copy read' : ''}`));
  const sec = (t, node, open = false) => mk('details', { className: 'lsec', open }, mk('summary', { textContent: t }), node);
  m.append(sec(a.id === 'main' ? 'What was asked' : 'Its brief', md(a.brief)));
  if (a.summary) m.append(sec('Its report', mk('div', {}, md(a.summary), a.result && a.result.caveats ? mk('div', {}, mk('div', { className: 'dim small', textContent: 'caveats' }), md(a.result.caveats)) : ''), true));
  if (a.candidates.length) m.append(sec(`Setups it reported (${a.candidates.length})`, setups(a.candidates), true));
  if (a.verdicts.length) m.append(sec(`Its verdicts (${a.verdicts.length})`, setups(a.verdicts), true));
  if (a.backtests.length) m.append(sec(`Backtests it ran (${a.backtests.length})`, mk('div', {}, ...backtests(a.backtests, ENV.rid)), true));
  if (a.charts.length) m.append(sec(`Charts it drew (${a.charts.length})`, charts(a.charts, ENV.rid), true));
  if (a.files.length) m.append(sec(`Files it wrote (${a.files.length})`, mk('div', {}, small('Opens the file if it is in this checkout; the text as written is in the steps below.'), ...a.files.map((f) => mk('div', { style: 'font-family:monospace;font-size:12px' }, mk('a', { href: linkFor(f), textContent: f }))))));
  timeline(a, m);
}
function stepRow(s) {                                                                                       // one step: what was said, or a closed line that opens to the command and its output
  const [kl, kc] = KIND[s.k] || [s.k, '#8b8f94'], head = [mk('span', { className: 'dim small', textContent: clock(s.t), style: 'flex:0 0 74px' }), mk('span', { textContent: kl, className: 'small', style: `flex:0 0 92px;color:${kc}` })];
  const st = 'display:flex;gap:8px;align-items:baseline;padding:3px 0';
  if (s.text != null) return mk('div', { style: st }, ...head, mk('div', { style: 'min-width:0;flex:1;max-width:980px' }, md(s.text), s.cut ? small(`${num(s.cut)} characters not kept`) : ''));
  const body = mk('div', { style: 'margin:0 0 8px 174px' });
  const d = mk('details', { style: 'border-top:1px solid #1f2124' }, mk('summary', { style: `${st};cursor:pointer` }, ...head, mk('span', { textContent: s.title, style: 'min-width:0;flex:1;overflow-wrap:anywhere' }), s.err ? badge('error', '#d9645f') : '', mk('span', { className: 'dim small', textContent: dur(s.secs) })), body);
  d.ontoggle = () => {
    if (!d.open || body.childNodes.length) return;
    if (s.in) body.append(mk('div', { className: 'dim small', textContent: s.k === 'wrote' ? 'what it wrote' : `what it ran (${s.tool})` }), pre(s.in));
    body.append(mk('div', { className: 'dim small', textContent: 'what came back' }), pre(s.out || '(nothing)'));
    if (s.cut) body.append(small(`Long text is shortened here: ${num(s.cut)} characters were not kept.`));
  };
  return d;
}
function timeline(a, m) {
  const on = new Set(), counts = {}; let q = '', errs = false;
  for (const s of a.steps) counts[s.k] = (counts[s.k] || 0) + 1;
  const list = mk('div'), n = mk('span', { className: 'dim small' }), bar = mk('div', { style: 'display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:4px 0 8px;position:sticky;top:34px;background:var(--bg);padding:6px 0;z-index:5' });
  const chip = (label, color, get, toggle) => { const b = mk('button', { className: 'p', textContent: label, onclick: () => { toggle(); paint(); draw(); } }); const paint = () => { b.style.borderColor = get() ? color : ''; b.style.color = get() ? color : ''; b.setAttribute('aria-pressed', String(get())); }; paint(); return b; };
  for (const k of Object.keys(KIND)) if (counts[k]) bar.append(chip(`${KIND[k][0]} ${counts[k]}`, KIND[k][1], () => on.has(k), () => (on.has(k) ? on.delete(k) : on.add(k))));
  if (a.n_errors) bar.append(chip(`errors ${a.n_errors}`, '#d9645f', () => errs, () => { errs = !errs; }));
  const find = mk('input', { type: 'text', placeholder: 'search commands and output…', spellcheck: false, style: 'background:var(--bg);color:var(--text);border:1px solid var(--line);border-radius:3px;padding:3px 6px;width:230px' });
  let t = null; find.oninput = () => { clearTimeout(t); t = setTimeout(() => { q = find.value.trim().toLowerCase(); draw(); }, 200); };
  bar.append(find, n);
  function draw() {
    const rows = a.steps.filter((s) => (!on.size || on.has(s.k)) && (!errs || s.err) && (!q || `${s.title || ''}\n${s.text || ''}\n${s.in || ''}\n${s.out || ''}`.toLowerCase().includes(q)));
    n.textContent = rows.length === a.steps.length ? '' : `${rows.length} of ${a.steps.length} steps`;
    list.textContent = ''; let day = '';
    for (const s of rows) {
      const dd = s.t ? new Date(s.t * 1000).toDateString() : day; if (dd !== day) { day = dd; list.append(mk('div', { className: 'lcat', textContent: day })); }
      list.append(stepRow(s));
    }
    if (!rows.length) list.append(mk('div', { className: 'dim', textContent: 'No step matches.', style: 'padding:12px 0' }));
  }
  draw();
  m.append(h3('Everything it did, in order'), small('Click a step for the command and what came back. The step types are guessed from the command, for filtering. The agents’ private reasoning is not in their transcripts.'), bar, list);
}
function overview() {
  const m = ENV.main; m.textContent = '';
  m.append(mk('h2', { textContent: 'Agent runs', style: 'margin:0 0 6px' }), mk('div', { style: 'max-width:820px', textContent: 'Everything the agents did on this project, not only what they produced: the setups they tried and dropped, every backtest, the skeptics’ checks, and each step with its command and output. A run is one session that started other agents.' }));
  if (!RUNS.length) { m.append(mk('div', { className: 'dim', style: 'margin-top:14px', textContent: 'No agent sessions found for this project yet. One appears here when a Claude Code session on it starts other agents.' })); return; }
  for (const r of RUNS) m.append(mk('div', { style: 'margin:14px 0' }, mk('a', { href: `#agents/${r.id}`, textContent: r.title, style: 'font-size:15px' }), mk('div', { className: 'dim small', textContent: `${when(r.start)} · ${plural(r.n_agents, 'agent')} · ${plural(r.n_steps, 'step')} · ${plural(r.n_candidates, 'setup')} reported · ${plural(r.n_backtests, 'backtest')}` })));
}
async function draw() { TOKEN++; TOUCHED = false; ENV.main.onclick = () => { TOUCHED = true; }; ENV.main.onkeydown = ENV.main.onclick; try { if (ENV.aid) await drawAgent(); else if (ENV.rid) await drawRun(); else overview(); } catch (e) { fail(e); } }
export async function show(env) {
  ENV = env; ENV.status('');
  try { RUNS = RUNS || (await api('/api/agent-runs')).runs; } catch (e) { fail(e); return; }
  drawSide(); await draw(); window.scrollTo(0, 0); sync(false);
}
