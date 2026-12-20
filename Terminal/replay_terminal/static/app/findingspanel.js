// The findings library (/backtest#findings): every finding and observation, newest first - what was looked at, on which data, what was found, what has NOT been tried, the evidence.
// Nothing here is closed: "not supported here" means the tested approach did not work on that data. Findings are tracked files (Terminal/replay_terminal/findings/*.json, one per finding), written by
// the agents' `record_finding` tool and by the form at the bottom of a finding; this page only reads them and appends dated updates. All text is set with textContent (findings are free text).
import { linkFor } from '/static/app/fileview.js';
const $ = (s, el = document) => el.querySelector(s);
const mk = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); for (const k of kids) e.append(k); return e; };
const when = (t) => (t ? new Date(t * 1000).toLocaleString() : '');
const api = async (u, method = 'GET', body) => {
  const r = await fetch(u, { method, ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }) });
  const t = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
  if (!r.ok) throw new Error(t.error || `HTTP ${r.status}`);
  return t;
};
const LABEL = { supported: 'supported', not_supported_here: 'not supported here', inconclusive: 'inconclusive', observation: 'observation', superseded: 'superseded' };
const COLOR = { supported: '#5fae7a', not_supported_here: '#c9a04e', inconclusive: '#8b8f94', observation: '#6aaec6', superseded: '#6b6f75' };

let ENV = null, LIST = null, CUR = null;
const filt = { q: '', status: '', tag: '' };
let ALL = null;

const badge = (st) => mk('span', { textContent: LABEL[st] || st || '–', style: `display:inline-block;padding:0 6px;border-radius:3px;font-size:11px;border:1px solid ${COLOR[st] || '#8b8f94'};color:${COLOR[st] || '#8b8f94'}` });

async function loadList() {
  const q = new URLSearchParams({ q: filt.q, status: filt.status, tag: filt.tag });
  LIST = await api(`/api/findings?${q}`);
  drawItems();
}
function drawList() {
  const side = ENV.side; side.textContent = '';
  const q = mk('input', { type: 'text', placeholder: 'search: words in a finding…', value: filt.q, spellcheck: false });
  const st = mk('select'); st.add(new Option('any status', ''));
  for (const s of LIST.statuses) st.add(new Option(LABEL[s] || s, s)); st.value = filt.status;
  let t = null;
  q.oninput = () => { filt.q = q.value; clearTimeout(t); t = setTimeout(() => loadList().catch(fail), 250); };
  st.onchange = () => { filt.status = st.value; loadList().catch(fail); };
  const ov = mk('a', { href: '#findings', textContent: 'Overview and contents', style: `display:block;padding:6px 4px;border-bottom:1px solid #2a2c30;font-weight:${CUR ? 400 : 700}` });
  const chip = filt.tag ? mk('div', { className: 'small', style: 'padding:3px 4px' }, `tag: ${filt.tag} `, mk('a', { href: '#findings', textContent: '✕ clear', onclick: () => { filt.tag = ''; loadList().catch(fail); drawList(); } })) : '';
  side.append(ov, q, st, chip, mk('div', { id: 'finditems' }));
  drawItems();
}
function drawItems() {
  const box = $('#finditems', ENV.side); if (!box) return;
  box.textContent = '';
  box.append(mk('div', { className: 'dim small', textContent: `${LIST.n} finding${LIST.n === 1 ? '' : 's'}, newest first (never best first)` }));
  for (const f of LIST.findings) {
    const d = mk('div', { className: `item${CUR === f.id ? ' on' : ''}`, style: 'cursor:pointer;padding:5px 4px;border-bottom:1px solid #2a2c30' },
      mk('div', { className: 'dim small', textContent: `${f.date}  ·  ${f.kind}${f.n_updates ? `  ·  ${f.n_updates} update${f.n_updates === 1 ? '' : 's'}` : ''}` }),
      mk('div', { textContent: f.title }), badge(f.status));
    d.onclick = () => { location.hash = `findings/${f.id}`; };
    box.append(d);
  }
}
const fail = (e) => { ENV.main.textContent = ''; ENV.main.append(mk('div', { className: 'err', textContent: `findings: ${e.message}` })); };
const section = (title, text) => (text && String(text).trim()
  ? mk('div', { style: 'margin:10px 0' }, mk('div', { className: 'dim small', textContent: title }), mk('div', { textContent: text, style: 'white-space:pre-wrap' })) : null);

async function showOne(fid) {
  CUR = fid; drawItems();
  const m = ENV.main; m.textContent = '';
  let f;
  try { f = (await api(`/api/findings/${fid}`)); } catch (e) { fail(e); return; }
  m.append(mk('h2', { textContent: f.title, style: 'margin:0 0 4px' }),
    mk('div', { className: 'dim small' }, badge(f.status), ` ${f.id}  ·  ${f.kind}  ·  by ${f.author}  ·  recorded ${when(f.created)}${f.updated !== f.created ? `  ·  updated ${when(f.updated)}` : ''}`));
  for (const [t, v] of [['Looked at', f.looked_at], ['Data and period', f.data], ['Found', f.found], ['Not tried (open doors)', f.not_tried]]) { const s = section(t, v); if (s) m.append(s); }
  if ((f.evidence || []).length) m.append(mk('div', { style: 'margin:10px 0' }, mk('div', { className: 'dim small', textContent: 'Evidence (opens here in the Terminal, read-only)' }),
    ...f.evidence.map((x) => mk('div', { style: 'font-family:monospace;font-size:12px;margin:1px 0' }, /^run:/.test(x) ? mk('a', { href: `#${x.slice(4).trim()}`, textContent: x }) : mk('a', { href: linkFor(x), textContent: x })))));
  if ((f.strategies || []).length) m.append(mk('div', { style: 'margin:10px 0' }, mk('div', { className: 'dim small', textContent: 'Strategies' }),
    ...f.strategies.map((s) => mk('a', { href: `#library/${s}`, textContent: s, style: 'margin-right:10px' }))));
  if ((f.tags || []).length) m.append(mk('div', { className: 'dim small', textContent: `tags: ${f.tags.join(', ')}` }));
  const ups = mk('div', { style: 'margin:14px 0' }, mk('div', { className: 'dim small', textContent: `Updates (${(f.updates || []).length}), oldest first; history is kept` }));
  for (const u of f.updates || []) ups.append(mk('div', { style: 'border-left:2px solid #2a2c30;padding:2px 8px;margin:4px 0' },
    mk('div', { className: 'dim small', textContent: `${when(u.t)}  ·  ${u.author}${u.status ? `  ·  status ${LABEL[u.was] || u.was || '–'} → ${LABEL[u.status] || u.status}` : ''}` }), mk('div', { textContent: u.text, style: 'white-space:pre-wrap' })));
  m.append(ups);
  const ta = mk('textarea', { rows: 3, placeholder: 'What changed or was learned (a dated update; nothing is overwritten)…', style: 'width:100%', maxLength: 4000 });
  const st = mk('select'); st.add(new Option('keep status', '')); for (const s of LIST.statuses) if (s !== f.status) st.add(new Option(`set ${LABEL[s]}`, s));
  const msg = mk('span', { className: 'dim small' });
  const go = mk('button', { className: 'p', textContent: 'add update' });
  go.onclick = async () => {
    msg.textContent = 'saving…';
    try { await api(`/api/findings/${fid}/updates`, 'POST', { text: ta.value, status: st.value }); await loadList(); await showOne(fid); } catch (e) { msg.textContent = `NOT SAVED: ${e.message}`; }
  };
  m.append(ta, mk('div', { style: 'display:flex;gap:8px;align-items:center;margin-top:4px' }, st, go, msg));
}
// ---- the overview and table of contents: what is in the library, by line of work, with every finding one click away
const TOPICS = [
  ['Data foundation: sources, corruption, repairs and coverage', /^(data-infrastructure-2026-07|phases-0-to-1c|data-layer|data-quality|coverage|2025|data|dev-sample|event-table)$/, 'Where the data came from, what was wrong with it, what was repaired, and what the archive does and does not hold.', 5],
  ['Universe, event selection and the analysis clock', /^(universe|selection|clock|extended-hours|spine|flags|strategy|long-only|live-vs-archive|universe-scan)$/, 'Which events are in the universe, how they were chosen, the development sample, and the clocks measurements are read on.', 4],
  ['Costs, markouts and the long thesis (barriers, horizons, tails)', /^(markout|retracement|runway|detection|barriers|cost|costs|spread|long-thesis|short-side|tail-risk|closeout|synthesis|horizon|latency|cross-session|survivorship)$/, 'What a trade after detection earns against the measured cost stack, at every horizon tried, and the risk in the tails.', 3],
  ['Bursts, timescales and the scale-space field', /^(bursts|sub-bursts|timing|allan|allan-factor|scale-space|intensity|segmentation|timescale|detector|interval-field|resolution-floor|order-fragmentation)$/, 'Attempts to find a burst object or timescale on the tape, and what survived (mainly the resolution floor).', 2],
  ['Fundamentals and filings', /^(fundamentals|filings|earnings|point-in-time|share-counts)$/, 'The fundamentals data layer and tests of share counts, filings and splits against outcomes.', 1],
  ['Attention, relative momentum, participation and exits', /^(attention|attention-score|relative-momentum|participation-gate|excursion|exit|participation|iso-share|execution|hold-length|qualification)$/, 'Whether relative volume, participation or an exit rule improves the trades of the earlier gate.', 3],
  ['Path shapes and regime filters', /^(shape|shape-atlas|chop|chop-regime|classifier|regime-filter|path-types)$/, 'What kinds of path follow detection, whether they can be predicted, and the chop measures built to filter them.', 2],
  ['Halts and short-sale rules', /^(halts|luld)$/, 'Halt identification and the short-sale circuit breaker check.', 1],
  ['Nasdaq book (order-level) studies, scalp models and agent searches', /^(mbo|nasdaq-book|scalp|agent-search|levels|resting-orders)$/, 'The order-level book studies of December 2026, the scalp models, and the five-agent search.', 1],
  ['Earlier (pre-programme) builds', /^(legacy|ml)$/, 'The first machine-learning pipeline and scanner build, before the numbered programme.', 2],
  ['Method, controls and lessons', /^(method|controls|lessons|uncertainty|reproducibility|index)$/, 'What the work learned about how to measure: controls, clustering, defects caught, where records are.', 6],
];
const topicOf = (f) => {
  const t = (f.tags || []).find((x) => x.startsWith('topic:')); if (t) return t.slice(6);
  let best = null;
  for (const [name, re, , prio] of TOPICS) if ((f.tags || []).some((x) => re.test(x)) && (best === null || prio < best[1])) best = [name, prio];      // lowest priority number wins; a tie goes to the earlier topic
  if (best) return best[0];
  return 'Other (not yet sorted into a line of work)';
};
const MEANING = { supported: 'a measurement held up under its controls on this data', not_supported_here: 'the tested approach did not show an effect that survives costs and controls on this data and period; says nothing about other approaches', inconclusive: 'the test could not tell (too little power, or a check stopped it)', observation: 'described or measured, not tested as a hypothesis', superseded: 'a later finding replaces it' };

async function overview() {
  const m = ENV.main; m.textContent = '';
  try { ALL = await api('/api/findings?limit=500'); } catch (e) { fail(e); return; }
  const rows = ALL.findings, n = rows.length;
  const by = {}; for (const f of rows) by[f.status] = (by[f.status] || 0) + 1;
  const dates = rows.map((f) => f.date).sort();
  m.append(mk('h2', { textContent: 'Findings: overview and contents', style: 'margin:0 0 6px' }),
    mk('div', { style: 'max-width:820px', textContent: `Every study and observation recorded so far: what was looked at, on which data, what was found, and what has not been tried yet. ${n} findings, dated ${dates[0] || ''} to ${dates[n - 1] || ''}. Nothing here is closed: "not supported here" means the tested approach did not work on that data and period, and the "not tried" list on each finding is where new approaches start. The agents add findings as they work (record_finding); evidence links open the report, chart or table here in the Terminal.` }));
  const boxes = mk('div', { style: 'display:flex;gap:10px;flex-wrap:wrap;margin:12px 0' });
  for (const st of LIST.statuses) {
    const c = by[st] || 0;
    const b = mk('div', { style: `border:1px solid ${COLOR[st]};border-radius:4px;padding:6px 12px;cursor:${c ? 'pointer' : 'default'};min-width:110px`, title: MEANING[st] },
      mk('div', { textContent: String(c), style: `font-size:22px;color:${COLOR[st]}` }), mk('div', { className: 'small', textContent: LABEL[st] }));
    if (c) b.onclick = () => { filt.status = filt.status === st ? '' : st; loadList().then(drawList).catch(fail); };
    boxes.append(b);
  }
  m.append(boxes, mk('div', { className: 'dim small', style: 'max-width:820px', textContent: 'What the statuses mean: ' + LIST.statuses.map((st) => `${LABEL[st]} (${MEANING[st]})`).join('; ') + '. Click a count to filter the list on the left.' }));
  // latest
  const latest = [...rows].sort((a, b) => (b.updated || 0) - (a.updated || 0)).slice(0, 6);
  m.append(mk('h3', { textContent: 'Most recently recorded or updated', style: 'margin:18px 0 4px' }),
    ...latest.map((f) => mk('div', { style: 'margin:2px 0' }, badge(f.status), ' ', mk('a', { href: `#findings/${f.id}`, textContent: f.title }), mk('span', { className: 'dim small', textContent: `  ${f.date}` }))));
  // contents by line of work
  const groups = new Map([...TOPICS.map((t) => [t[0], []]), ['Other (not yet sorted into a line of work)', []]]);
  for (const f of rows) { const g = topicOf(f); if (!groups.has(g)) groups.set(g, []); groups.get(g).push(f); }
  m.append(mk('h3', { textContent: 'Contents, by line of work', style: 'margin:18px 0 4px' }));
  for (const [name, list] of groups) {
    if (!list.length) continue;
    const desc = (TOPICS.find((t) => t[0] === name) || [])[2] || '';
    const cnt = {}; for (const f of list) cnt[f.status] = (cnt[f.status] || 0) + 1;
    const sum = mk('summary', { style: 'cursor:pointer;padding:4px 0;font-weight:600' }, `${name}  `, mk('span', { className: 'dim small', style: 'font-weight:400', textContent: `${list.length} finding${list.length === 1 ? '' : 's'}: ` + LIST.statuses.filter((st) => cnt[st]).map((st) => `${cnt[st]} ${LABEL[st]}`).join(', ') }));
    const body = mk('div', { style: 'margin:2px 0 10px 14px' });
    if (desc) body.append(mk('div', { className: 'dim small', textContent: desc, style: 'margin-bottom:4px' }));
    for (const f of [...list].sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id)))
      body.append(mk('div', { style: 'display:flex;gap:8px;align-items:baseline;margin:2px 0' }, mk('span', { className: 'dim small', textContent: f.date, style: 'flex:0 0 76px' }), badge(f.status), mk('a', { href: `#findings/${f.id}`, textContent: f.title })));
    m.append(mk('details', { open: false }, sum, body));
  }
  // tags
  const tc = {}; for (const f of rows) for (const t of f.tags || []) if (!/^backfilled-|^phases-|^data-infrastructure|^topic:/.test(t)) tc[t] = (tc[t] || 0) + 1;
  const tags = Object.entries(tc).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 60);
  m.append(mk('h3', { textContent: 'Tags (click to filter the list on the left)', style: 'margin:18px 0 4px' }),
    mk('div', { style: 'max-width:900px;line-height:1.9' }, ...tags.map(([t, c]) => mk('a', { href: '#findings', textContent: `${t} (${c})`, style: 'margin-right:12px;white-space:nowrap', onclick: (e) => { e.preventDefault(); filt.tag = t; loadList().then(drawList).catch(fail); } }))),
    mk('div', { className: 'dim small', style: 'margin-top:14px', textContent: 'A finding can set its own line of work with a tag "topic:<name>"; otherwise it is placed by its tags.' }));
}

export async function show(env) {
  ENV = env;
  try { await loadList(); } catch (e) { fail(e); return; }
  drawList();
  if (env.file) { CUR = null; drawItems(); await env.view({ main: ENV.main }, env.file); } else if (env.fid) await showOne(env.fid); else { CUR = null; drawItems(); await overview(); }
}
export const leave = () => {};
