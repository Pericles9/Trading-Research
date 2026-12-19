// The findings library (/backtest#findings): every finding and observation, newest first - what was looked at, on which data, what was found, what has NOT been tried, the evidence.
// Nothing here is closed: "not supported here" means the tested approach did not work on that data. Findings are tracked files (Terminal/replay_terminal/findings/*.json, one per finding), written by
// the agents' `record_finding` tool and by the form at the bottom of a finding; this page only reads them and appends dated updates. All text is set with textContent (findings are free text).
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
const filt = { q: '', status: '' };

const badge = (st) => mk('span', { textContent: LABEL[st] || st || '–', style: `display:inline-block;padding:0 6px;border-radius:3px;font-size:11px;border:1px solid ${COLOR[st] || '#8b8f94'};color:${COLOR[st] || '#8b8f94'}` });

async function loadList() {
  const q = new URLSearchParams({ q: filt.q, status: filt.status });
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
  side.append(q, st, mk('div', { id: 'finditems' }));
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
  if ((f.evidence || []).length) m.append(mk('div', { style: 'margin:10px 0' }, mk('div', { className: 'dim small', textContent: 'Evidence' }), ...f.evidence.map((x) => mk('div', { textContent: x, style: 'font-family:monospace;font-size:12px' }))));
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
function intro() {
  ENV.main.textContent = '';
  ENV.main.append(mk('h2', { textContent: 'Findings', style: 'margin:0 0 6px' }),
    mk('div', { textContent: 'Every study and observation: what was looked at, on which data, what was found, and what has not been tried yet. Nothing here is closed: "not supported here" means the tested approach did not work on that data and period, and the list of what has not been tried is where new approaches start. The agents add findings as they work (record_finding); pick one on the left to read it or to add a dated update.', style: 'max-width:760px' }));
}

export async function show(env) {
  ENV = env;
  try { await loadList(); } catch (e) { fail(e); return; }
  drawList();
  if (env.fid) await showOne(env.fid); else { CUR = null; drawItems(); intro(); }
}
export const leave = () => {};
