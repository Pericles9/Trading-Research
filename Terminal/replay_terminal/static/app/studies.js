// Studies (/backtest#studies/<collection>[/<study>|/conversation[/<message>]]): a line of work in order, each study with the question as it was asked, the answer, the numbers, what was corrected, and charts the server
// computes from committed files (backtest/studies.py). Adding a study is adding a JSON file: Terminal/replay_terminal/studies/README.md. All text is set with DOM nodes, never innerHTML, except the escaped caption.
import { linkFor, markdown } from '/static/app/fileview.js';
import { bestFor, bestTag, setBest } from './best.js';
const mk = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); for (const k of kids) if (k != null) e.append(k); return e; };
const api = async (u) => { const r = await fetch(u), t = await r.json().catch(() => ({ error: `HTTP ${r.status}` })); if (!r.ok) throw new Error(t.error || `HTTP ${r.status}`); return t; };
const LABEL = { supported: 'supported', not_supported_here: 'not supported here', inconclusive: 'inconclusive', observation: 'observation', superseded: 'superseded', running: 'running' };
const COLOR = { supported: '#5fae7a', not_supported_here: '#c9a04e', inconclusive: '#8b8f94', observation: '#6aaec6', superseded: '#6b6f75', running: '#6aaec6' };
const badge = (st) => mk('span', { textContent: LABEL[st] || st, style: `display:inline-block;padding:0 6px;border-radius:3px;font-size:11px;border:1px solid ${COLOR[st] || '#8b8f94'};color:${COLOR[st] || '#8b8f94'}` });
const when = (t) => new Date(t).toLocaleString([], { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
const h3 = (t) => mk('h3', { className: 'sec', textContent: t });
const list = (rows) => mk('ul', { style: 'margin:4px 0;padding-left:20px;max-width:980px;line-height:1.55' }, ...rows.map((t) => mk('li', { textContent: t })));
const note = (t, warn) => mk('div', { className: `note${warn ? ' warn' : ''}`, textContent: t, style: 'max-width:980px' });

let ENV = null, SEQ = 0, WATCH = null;

function tableOf(t) {
  const el = plain(t);
  return t.rows.length > 12 ? mk('details', {}, mk('summary', { className: 'dim small', textContent: `the numbers behind this chart (${t.rows.length} rows)`, style: 'cursor:pointer' }), el) : el;
}
function plain(t) {
  const el = mk('table', { className: 't params' }), left = (i) => (i < 2 ? 'l' : '');
  el.append(mk('tr', {}, ...t.columns.map((c, i) => mk('th', { textContent: c, className: left(i) }))));
  for (const r of t.rows) el.append(mk('tr', {}, ...r.map((v, i) => mk('td', { textContent: v, className: left(i) }))));
  return el;
}

/** One chart card. An equity card has a bet-size slider: the server recomputes the account at that bet. */
function chartCard(cid, sid, id) {
  const card = mk('section', { className: 'card wide', style: 'min-height:320px' }), body = mk('div', { className: 'dim small', textContent: 'loading the chart…' });
  card.dataset.chart = id;
  card.append(body);
  const url = (bet) => `/api/studies/${cid}/${sid}/charts/${id}${bet ? `?bet=${bet}` : ''}`;
  let latest = 0;
  const draw = async () => {
    let d;
    try { d = await api(url()); } catch (e) { body.className = 'err'; body.textContent = `${id}: ${e.message}`; card.dataset.state = 'error'; return; }
    card.textContent = '';
    const fig = mk('div'), tab = mk('div', { style: 'overflow-x:auto;margin-top:4px' }, tableOf(d.table));
    card.append(mk('h3', { textContent: d.title }), mk('div', { className: 'q', textContent: `Question: ${d.question}` }));
    if (d.bet != null) {
      const out = mk('b', { textContent: `${Math.round(100 * d.bet)}%` }), r = mk('input', { type: 'range', min: 1, max: 100, step: 1, value: Math.round(100 * d.bet), style: 'width:260px' });
      r.setAttribute('aria-label', 'bet per trade, percent of the account');
      let t = null;
      r.oninput = () => {
        out.textContent = `${r.value}%`; clearTimeout(t);
        t = setTimeout(async () => {
          const k = ++latest;
          try { const x = await api(url(r.value / 100)); if (k !== latest) return; Plotly.react(fig, x.figure.data, x.figure.layout); tab.replaceChildren(tableOf(x.table)); } catch (e) { out.textContent = e.message; }
        }, 120);
      };
      card.append(mk('div', { className: 'toolrow' }, mk('label', { className: 'dim small' }, 'bet per trade, share of the account ', r, out)));
    }
    card.append(fig, tab, mk('div', { className: 'fail', textContent: `Looks like this if the idea is wrong: ${d.failure}` }));
    if (d.notes.length) card.append(mk('ul', {}, ...d.notes.map((n) => mk('li', { textContent: n }))));
    card.append(mk('div', { className: 'cap', innerHTML: d.caption }));
    await Plotly.newPlot(fig, d.figure.data, d.figure.layout, { responsive: true, displaylogo: false });
    card.style.minHeight = ''; card.dataset.state = 'done';
  };
  card._draw = draw;
  return card;
}
/** Charts are built when they come near the screen, so a long page opens at once. */
function charts(main, cid, sid, ids) {
  const box = mk('div', { className: 'cardsgrid', style: 'grid-template-columns:minmax(0,1fr);max-width:1240px' });
  for (const id of ids) { const c = chartCard(cid, sid, id); box.append(c); WATCH.observe(c); }
  main.append(box);
}

function side(C, on) {
  const s = ENV.side; s.textContent = '';
  const link = (href, id, ...kids) => mk('a', { href, className: `lsall${on === id ? ' on' : ''}` }, ...kids);
  s.append(link(`#studies/${C.id}`, null, 'Overview and the strategy\'s curves'));
  C.studies.forEach((x, i) => s.append(link(`#studies/${C.id}/${x.id}`, x.id, mk('div', { className: 'dim small', textContent: `${i + 1}  ·  ${x.date}` }), mk('div', { textContent: x.title, style: 'margin:1px 0 3px' }), badge(x.status), C.best && C.best.study === x.id ? mk('span', {}, ' ', bestTag(C.best)) : null)));
  if (C.conversation) s.append(link(`#studies/${C.id}/conversation`, 'conversation', 'The whole conversation'));
}

/** Which version is the best one, its rules, why, and how sure that is. Its numbers are in the chart tables right below, computed from the files. */
function bestCard(C) {
  const b = C.best;
  return mk('section', { className: 'bestcard' }, mk('div', {}, bestTag(b, 'Best so far')), mk('div', { textContent: b.title, style: 'font-size:16px;font-weight:600;margin:6px 0' }), list(b.rules),
    mk('p', {}, mk('b', { textContent: 'Why this one: ' }), b.why), mk('p', {}, mk('b', { textContent: 'How sure: ' }), b.sure),
    mk('div', { className: 'small' }, mk('a', { href: `#studies/${C.id}/${b.study}`, textContent: 'its study' }), '  ·  ', mk('a', { href: `#${b.run}`, textContent: 'its saved run' }), '  ·  ', mk('a', { href: `#library/${b.strategy}`, textContent: 'the strategy' })));
}

function overview(C, all) {
  const m = ENV.main;
  if (all.length > 1) m.append(mk('div', { className: 'dim small' }, 'Collections: ', ...all.map((c) => mk('a', { href: `#studies/${c.id}`, textContent: c.title, style: 'margin-right:12px' }))));
  m.append(mk('h2', { textContent: C.title, style: 'margin:4px 0 6px' }), mk('p', { textContent: C.summary, style: 'max-width:980px;line-height:1.55;margin:6px 0' }));
  if (C.best) m.append(bestCard(C));
  for (const t of C.limits) m.append(note(t, true));
  m.append(h3('The best version: account, trades and what it depends on'));
  charts(m, C.id, 'collection', C.charts);
  m.append(h3('The studies, in order'));
  C.studies.forEach((x, i) => m.append(mk('div', { style: 'margin:10px 0;max-width:980px' }, mk('div', {}, `${i + 1}. `, mk('a', { href: `#studies/${C.id}/${x.id}`, textContent: x.title }), '  ', badge(x.status), C.best && C.best.study === x.id ? mk('span', {}, ' ', bestTag(C.best)) : null), mk('div', { textContent: x.answer, style: 'margin:2px 0 0 18px;line-height:1.5' }))));
}

async function one(C, sid, live) {
  const s = await api(`/api/studies/${C.id}/${sid}`);
  if (!live()) return;
  const m = ENV.main, i = C.studies.findIndex((x) => x.id === sid);
  m.append(mk('div', { className: 'dim small', textContent: `Study ${i + 1} of ${C.studies.length}  ·  ${s.date || ''}` }), mk('h2', { textContent: s.title, style: 'margin:2px 0 6px' }), badge(s.status), ...(C.best && C.best.study === sid ? [' ', bestTag(C.best)] : []));
  if (s.asked.length) m.append(h3('What Cooper said'));
  for (const q of s.asked) m.append(mk('div', { style: 'border-left:3px solid #4a76a8;padding:2px 12px;margin:6px 0;max-width:980px;max-height:220px;overflow:auto' }, q.reply_to ? mk('div', { className: 'dim small', textContent: `Claude asked: ${q.reply_to}` }) : null, markdown(q.text, 'README.md'), q.n ? mk('a', { className: 'small', href: `#studies/${C.id}/conversation/${q.n}`, textContent: 'read it in the conversation' }) : null));
  m.append(h3('Answer'), mk('p', { textContent: s.answer, style: 'max-width:980px;font-size:15px;line-height:1.55;margin:4px 0' }));
  if (s.corrections.length) m.append(h3('Mistakes and corrections'), ...s.corrections.map((t) => note(t, true)));
  if (s.charts.length) { m.append(h3('Charts')); charts(m, C.id, sid, s.charts); }
  for (const [t, k] of [['The numbers', 'numbers'], ['What was done', 'done'], ['Limits', 'limits']]) if (s[k].length) m.append(h3(t), list(s[k]));
  if (s.runs.length) m.append(h3('Saved runs'), ...s.runs.map((r) => mk('div', { style: 'margin:3px 0' }, r.saved ? mk('a', { href: `#${r.hash}`, textContent: r.hash, style: 'font-family:monospace' }) : mk('span', { textContent: r.hash, style: 'font-family:monospace' }), `  ${r.label}`,
    mk('span', { className: 'dim small', textContent: `  ·  ${r.n ?? '?'} trades${r.config_hash ? `  ·  config ${r.config_hash}` : ''}${r.saved ? '' : '  ·  the full run is not saved on this computer; the charts use the committed copy of its trades'}` }), bestFor('run', r.hash, C.id) ? mk('span', {}, '  ', bestTag(C.best)) : null)));
  if (s.findings.length) m.append(h3('In the findings library'), ...s.findings.map((f) => mk('div', { style: 'margin:3px 0' }, f.missing ? null : badge(f.status), ' ', f.missing ? mk('span', { textContent: `${f.id} (not in this copy of the library)` }) : mk('a', { href: `#findings/${f.id}`, textContent: f.title }))));
  if (s.files.length) m.append(h3('Plans, code and results'), ...s.files.map((f) => mk('div', { style: 'font-family:monospace;font-size:12px;margin:2px 0' }, f.missing ? mk('span', { className: 'dim', textContent: `${f.path} (missing)` }) : mk('a', { href: linkFor(f.path), textContent: f.path }))));
  const nav = mk('div', { style: 'display:flex;gap:24px;margin:26px 0' });
  for (const [k, t] of [[i - 1, '← '], [i + 1, '']]) if (C.studies[k]) nav.append(mk('a', { href: `#studies/${C.id}/${C.studies[k].id}`, textContent: `${t}${C.studies[k].title}${t ? '' : ' →'}` }));
  m.append(nav);
}

async function talk(C, n, live) {
  const d = await api(`/api/studies/${C.id}/conversation`);
  if (!live()) return;
  const m = ENV.main, by = {};
  for (const s of d.studies) for (const k of s.messages) by[k] = s;
  m.append(mk('h2', { textContent: 'The whole conversation', style: 'margin:4px 0 6px' }),
    mk('p', { style: 'max-width:980px;line-height:1.55;margin:6px 0', textContent: `${d.messages.length} messages, word for word: what Cooper wrote or clicked, and Claude's closing reply to each. Left out: ${Object.entries(d.left_out).map(([k, v]) => `${v} ${k}`).join(', ')}, and all tool calls.${Object.keys(d.removed).length ? ` Private details removed: ${Object.entries(d.removed).map(([k, v]) => `${v} ${k}`).join(', ')}.` : ''}` }));
  for (const g of d.gaps) m.append(note(`Gap: ${g}`, true));
  let hit = null;
  for (const x of d.messages) {
    const me = x.who === 'Cooper', box = mk('article', { style: `max-width:980px;margin:14px 0;padding:8px 14px;border:1px solid var(--line);border-left:3px solid ${me ? '#4a76a8' : '#3a3d42'};border-radius:3px;background:${me ? '#161c24' : '#121415'};overflow-x:auto` });
    box.append(mk('div', { className: 'dim small' }, mk('b', { textContent: x.who }), `  ·  ${x.n}  ·  ${when(x.time)}`, by[x.n] ? '  ·  ' : '', by[x.n] ? mk('a', { href: `#studies/${C.id}/${by[x.n].id}`, textContent: by[x.n].title }) : null));
    if (d.notes[x.n]) box.append(note(d.notes[x.n], true));
    box.append(markdown(x.text, 'README.md'));
    m.append(box);
    if (n === x.n) hit = box;
  }
  if (hit) { hit.style.borderColor = 'var(--accent)'; hit.scrollIntoView({ block: 'start' }); window.scrollBy(0, -60); }
}

export async function show(env) {
  ENV = env;
  const seq = ++SEQ, live = () => seq === SEQ;
  leave();
  WATCH = new IntersectionObserver((es) => { for (const e of es) if (e.isIntersecting) { WATCH.unobserve(e.target); e.target._draw(); } }, { rootMargin: '600px' });
  env.main.textContent = '';
  if (!env.keep) window.scrollTo(0, 0);
  try {
    const all = (await api('/api/studies')).collections;
    if (!live()) return;
    setBest(all);
    if (!all.length) { env.side.textContent = ''; env.main.append(mk('div', { className: 'dim', textContent: 'No study collections yet. Terminal/replay_terminal/studies/README.md says how to add one.' })); return; }
    const C = env.cid ? all.find((c) => c.id === env.cid) : all[0];
    if (!C) throw new Error(`no collection ${env.cid}`);
    side(C, env.sid || null);
    if (!env.sid) overview(C, all); else if (env.sid === 'conversation') await talk(C, +env.msg || null, live); else await one(C, env.sid, live);
  } catch (e) { if (live()) env.main.append(mk('div', { className: 'err', textContent: `studies: ${e.message}` })); }
}
export const leave = () => { if (WATCH) WATCH.disconnect(); for (const p of document.querySelectorAll('#libmain .js-plotly-plot')) Plotly.purge(p); };
