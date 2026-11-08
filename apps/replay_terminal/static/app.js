import { ChartEngine } from './engine/chart.js';
import { fmtNum } from './engine/format.js';

const $ = (s) => document.querySelector(s);
const state = { date: null, ticker: null, days: [], cond: {}, settings: { show_sealed_2025: false } };

async function j(url, opt) {
  const r = await fetch(url, opt);
  if (!r.ok) { const e = new Error(`${r.status} ${url}`); e.status = r.status; e.body = await r.text(); throw e; }
  return r.json();
}

const engine = new ChartEngine($('#chart'), {
  condName: (c) => state.cond[c] || '',
  onStatus: (s) => {
    const f = (x) => x.toFixed(1);
    $('#status').textContent = `${state.ticker || ''} ${state.date || ''} | ${s.mode} ${fmtNum(s.drawn, 0)} marks | frame ${f(s.frameMedian)} ms med, ${f(s.frameP95)} p95, ${f(s.frameMax)} max | ` +
      `stale frames ${s.stale}/${s.frames} | fetch trades ${f(s.fetchMs.trades)} ms, bars ${f(s.fetchMs.bars)} ms, quotes ${f(s.fetchMs.quotes)} ms${s.inflight ? ' (loading…)' : ''} | span ${(s.span / 1000).toFixed(3)} s`;
  },
});
window.__engine = engine;     // for the frame-budget test and for poking from the console

function banner(kind, text) { const d = document.createElement('div'); d.className = 'banner ' + kind; d.textContent = text; $('#banners').appendChild(d); }

async function loadSettings() {
  state.settings = await j('/api/settings');
  $('#sealed').checked = state.settings.show_sealed_2025;
}
async function loadCalendar() { state.days = (await j('/api/calendar')).days.map((d) => d.d); }

async function loadEvents(date) {
  const el = $('#events'); el.textContent = '';
  let res;
  try { res = await j(`/api/events?date=${date}`); }
  catch (e) { el.textContent = e.status === 403 ? 'Sealed (D40): 2025 is hidden.' : String(e); $('#evCount').textContent = ''; return []; }
  const evs = res.events;
  $('#evCount').textContent = `(${evs.filter((e) => e.in_scope).length} in scope / ${evs.length})`;
  for (const e of evs) {
    const d = document.createElement('div'); d.className = 'ev' + (e.in_scope ? '' : ' out') + (e.ticker === state.ticker ? ' sel' : ''); d.dataset.t = e.ticker;
    const seg = e.tau_session_segment ? e.tau_session_segment.slice(0, 3) : '–';
    d.innerHTML = `<b>${e.ticker}</b><small>+${Math.round(e.momentum_pct)}% · ${seg}${e.quotes_ingested ? '' : ' · no quotes'}</small><span class="chip">${e.in_scope ? (e.coverage_class === 'full_window' ? '±3d' : '1d') : 'out'}</span>`;
    d.onclick = () => openDay(date, e.ticker);
    el.appendChild(d);
  }
  return evs;
}

async function openDay(date, ticker) {
  state.date = date; state.ticker = ticker;
  $('#date').value = date; $('#ticker').value = ticker;
  location.hash = `${date}/${ticker}`;
  $('#banners').textContent = '';
  document.querySelectorAll('.ev').forEach((e) => e.classList.toggle('sel', e.dataset.t === ticker));
  let meta;
  try { meta = await j(`/api/day?ticker=${ticker}&date=${date}`); }
  catch (e) { banner('warn', e.status === 403 ? 'That day is in sealed 2025 (D40). Turn on "show sealed 2025" to open it.' : `Could not open ${ticker} ${date}: ${e.body || e}`); return; }
  const t = meta.trades || {}, q = meta.quotes || {};
  if (meta.sealed_day) banner('seal', 'SEALED YEAR (D40): 2025 is reserved for the strategy book. You are viewing it because "show sealed 2025" is on.');
  if (t.possible_row_cap) banner('warn', `Trades may be row-capped: ${t.n.toLocaleString()} rows (a round vendor page count); first print ${t.first_print_min_after_0400} min after 04:00 ET. The start of the session may be missing.`);
  if (!t.n) banner('warn', 'No trades for this ticker on this date.');
  if (t.n && !q.n) banner('warn', 'No quotes for this event (trades-only). Bid/ask and side colouring are unavailable.');
  if (meta.prior_close && meta.prior_close.price == null) banner('warn', `No prior close available (${meta.prior_close.note || meta.prior_close.source}); % from prior close is disabled.`);
  await engine.setDay(meta);
}

async function init() {
  const [cond] = await Promise.all([j('/api/conditions'), loadSettings(), loadCalendar()]);
  state.cond = cond;
  const m = location.hash.match(/#(\d{4}-\d{2}-\d{2})\/([A-Za-z.\-]+)/);
  const date = m ? m[1] : state.days[Math.floor(state.days.length * 0.6)];
  let ticker = m ? m[2] : null;
  $('#date').value = date;
  const evs = await loadEvents(date);
  if (!ticker && evs.length) ticker = (evs.find((e) => e.in_scope) || evs[0]).ticker;
  if (ticker) await openDay(date, ticker);
}

// ---- controls
async function goDate(date) {
  if (!date) return;
  state.date = date;
  const evs = await loadEvents(date);
  const pick = evs.find((e) => e.in_scope) || evs[0];
  if (pick) await openDay(date, pick.ticker);
}
$('#date').onchange = (e) => goDate(e.target.value);
const step = (dir) => {
  const i = state.days.findIndex((d) => d >= (state.date || ''));
  const k = dir > 0 ? (state.days[i] === state.date ? i + 1 : i) : i - 1;
  if (state.days[k]) goDate(state.days[k]);
};
$('#prevDay').onclick = () => step(-1); $('#nextDay').onclick = () => step(1);
$('#go').onclick = () => { const t = $('#ticker').value.trim().toUpperCase(); if (t) openDay($('#date').value, t); };
$('#ticker').onkeydown = (e) => { if (e.key === 'Enter') $('#go').click(); };

const toggle = (id, key) => { const b = $(id); b.onclick = () => { const on = !engine.cfg[key]; b.classList.toggle('on', on); engine.setConfig({ [key]: on }); }; };
toggle('#tQuotes', 'quotes'); toggle('#tVol', 'volume'); toggle('#tSpread', 'spread'); toggle('#log', 'log'); $('#log').classList.remove('on');
$('#tAuto').onclick = () => { const on = !engine.cfg.autoY; $('#tAuto').classList.toggle('on', on); engine.setConfig({ autoY: on }); };
$('#yPrice').onclick = () => { engine.setConfig({ yMode: 'price' }); $('#yPrice').classList.add('on'); $('#yPct').classList.remove('on'); };
$('#yPct').onclick = () => { engine.setConfig({ yMode: 'pct' }); $('#yPct').classList.add('on'); $('#yPrice').classList.remove('on'); };
document.querySelectorAll('#modeGrp button').forEach((b) => b.onclick = () => {
  document.querySelectorAll('#modeGrp button').forEach((x) => x.classList.remove('on')); b.classList.add('on');
  if (b.dataset.mode) engine.setConfig({ mode: 'dots' }); else engine.setConfig({ mode: 'candles', barSeconds: +b.dataset.bar });
});
$('#fit').onclick = () => engine.fitData(); $('#fitDay').onclick = () => engine.fitSession();
$('#png').onclick = () => { const a = document.createElement('a'); a.href = engine.toPNG(); a.download = `${state.ticker}_${state.date}.png`; a.click(); };
setInterval(() => $('#tAuto').classList.toggle('on', engine.cfg.autoY), 300);

$('#sealed').onchange = async (e) => {
  state.settings = await j('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ show_sealed_2025: e.target.checked }) });
  await loadCalendar();
  if (!state.settings.show_sealed_2025 && state.date >= '2025-01-01') { $('#banners').textContent = ''; await goDate(state.days[state.days.length - 1]); }
  else if (state.date) { await loadEvents(state.date); }
};

init().catch((e) => { console.error(e); banner('warn', 'Startup failed: ' + (e.body || e)); });
