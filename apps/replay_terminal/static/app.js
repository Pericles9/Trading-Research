import { ChartEngine } from './engine/chart.js';
import { ClockStore, SPEEDS, parseClock } from './engine/clock.js';
import { QuotePanel, Scrub, StatePoller, TapePanel } from './engine/panels.js';
import { fmtClock, fmtNum } from './engine/format.js';

const $ = (s) => document.querySelector(s);
const state = { date: null, ticker: null, days: [], cond: {}, settings: { show_sealed_2025: false } };

async function j(url, opt) {
  const r = await fetch(url, opt);
  if (!r.ok) { const e = new Error(`${r.status} ${url}`); e.status = r.status; e.body = await r.text(); throw e; }
  return r.json();
}

// ------------------------------------------------------------------ engine, shared clock, panels
const clock = new ClockStore();
const engine = new ChartEngine($('#chart'), {
  condName: (c) => state.cond[c] || '',
  onStatus: (s) => {
    const f = (x) => x.toFixed(1);
    $('#status').textContent = `${state.ticker || ''} ${state.date || ''} | ${s.replay ? 'REPLAY' : 'hindsight'} | ${s.mode} ${fmtNum(s.drawn, 0)} marks | frame ${f(s.frameMedian)} ms med, ${f(s.frameP95)} p95, ${f(s.frameMax)} max | ` +
      `coarse-drawn ${s.staleWidthPct.toFixed(1)}% of width | fetch trades ${f(s.fetchMs.trades)} ms, bars ${f(s.fetchMs.bars)} ms, quotes ${f(s.fetchMs.quotes)} ms${s.inflight ? ' (loading…)' : ''} | span ${(s.span / 1000).toFixed(3)} s`;
  },
});
const qa = engine.cfg.quoteAge;
const quotePanel = new QuotePanel($('#quote'), () => engine.prior, qa);
const tapePanel = new TapePanel($('#tape'), (c) => state.cond[c] || '', qa);
const scrub = new Scrub($('#scrub'), engine, clock);
const poller = new StatePoller(
  () => (state.ticker && clock.t != null ? { ticker: state.ticker, date: state.date, clock: clock.t, n: 40 } : null),
  (st) => { quotePanel.render(st); tapePanel.render(st); engine.clockQuote = st.quote; engine.invalidate(); },
);
window.__engine = engine; window.__clock = clock; window.__poller = poller;     // for the tests and for poking from the console

clock.on((kind, c, extra) => {
  if (kind === 'tick' || kind === 'set') {
    engine.setClock(c.t, { jump: kind === 'set' && extra.jump });
    $('#clockText').textContent = fmtClock(c.t, 3);
    $('#clockInfo').textContent = c.playing ? ` ${c.speed}× real time` : '';
    scrub.draw(); poller.poke(kind === 'set');
  }
  if (kind === 'play' || kind === 'pause') { $('#tPlay').textContent = c.playing ? '❚❚' : '▶'; $('#clockInfo').textContent = c.playing ? ` ${c.speed}× real time` : ''; }
  if (kind === 'speed') { renderSpeeds(); $('#clockInfo').textContent = c.playing ? ` ${c.speed}× real time` : ''; }
});

function renderSpeeds() {
  const el = $('#speeds'); el.textContent = '';
  for (const s of SPEEDS) { const b = document.createElement('button'); b.textContent = `${s}×`; b.className = s === clock.speed ? 'on' : ''; b.onclick = () => clock.setSpeed(s); el.appendChild(b); }
}
renderSpeeds();

function banner(kind, text) { const d = document.createElement('div'); d.className = 'banner ' + kind; d.textContent = text; $('#banners').appendChild(d); }

// ------------------------------------------------------------------ days and events
async function loadSettings() { state.settings = await j('/api/settings'); $('#sealed').checked = state.settings.show_sealed_2025; }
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
  clock.pause(); poller.reset();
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
  if (t.n && !q.n) banner('warn', 'No quotes for this event (trades-only). Bid/ask, side colouring and quote age are unavailable.');
  if (meta.prior_close && meta.prior_close.price == null) banner('warn', `No prior close available (${meta.prior_close.note || meta.prior_close.source}); % from prior close is disabled.`);
  state.meta = meta;
  const d = meta.data_ms || [0, meta.day_ms];
  clock.setRange(d[0], d[1]);
  engine.clockMs = null;
  const rp = engine.replay;
  await engine.setDay(meta);
  clock.t = d[0]; clock.set(d[0], { jump: true });          // start at the first print (replay) / show the clock line there (hindsight)
  if (rp) engine.setClock(d[0], { jump: true });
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

async function goDate(date) {
  if (!date) return;
  state.date = date;
  const evs = await loadEvents(date);
  const pick = evs.find((e) => e.in_scope) || evs[0];
  if (pick) await openDay(date, pick.ticker);
}

// ------------------------------------------------------------------ transport
function markerTimes() {
  const m = state.meta; if (!m) return [];
  const ts = new Set([clock.lo, clock.hi]);
  if (m.rth_ms) { ts.add(m.rth_ms[0]); ts.add(m.rth_ms[1]); }
  for (const k of m.markers || []) { ts.add(k.t_ms); if (k.t_end_ms != null) ts.add(k.t_end_ms); }
  return [...ts].filter((x) => x >= clock.lo && x <= clock.hi).sort((a, b) => a - b);
}
function jumpMarker(dir) {
  const ts = markerTimes(), c = clock.t ?? clock.lo;
  const t = dir > 0 ? ts.find((x) => x > c + 0.5) : [...ts].reverse().find((x) => x < c - 0.5);
  if (t != null) clock.set(t, { jump: true });
}
async function stepBy(dir) {
  if (clock.t == null) return;
  const u = $('#stepUnit').value;
  if (u === 'print') {
    const r = await j(`/api/step?ticker=${state.ticker}&date=${state.date}&from=${clock.t}&dir=${dir}`);
    if (r.t_ms != null) clock.set(r.t_ms, { jump: true });
  } else clock.set(clock.t + dir * +u, { jump: true });
}
$('#tPlay').onclick = () => clock.toggle();
$('#tStart').onclick = () => clock.set(clock.lo, { jump: true });
$('#tBack').onclick = () => stepBy(-1); $('#tFwd').onclick = () => stepBy(1);
$('#mPrev').onclick = () => jumpMarker(-1); $('#mNext').onclick = () => jumpMarker(1);
$('#jumpGo').onclick = () => { const t = parseClock($('#jumpTo').value); if (t == null) { $('#jumpTo').style.borderColor = '#ef5b57'; return; } $('#jumpTo').style.borderColor = ''; clock.set(t, { jump: true }); };
$('#jumpTo').onkeydown = (e) => { if (e.key === 'Enter') $('#jumpGo').click(); };
$('#follow').onclick = () => { engine.follow = !engine.follow; $('#follow').classList.toggle('on', engine.follow); };
document.querySelectorAll('#viewMode button').forEach((b) => b.onclick = () => {
  document.querySelectorAll('#viewMode button').forEach((x) => x.classList.remove('on')); b.classList.add('on');
  const rp = b.dataset.vm === 'replay';
  engine.setReplay(rp);
  if (rp && clock.t != null) engine.setClock(clock.t, { jump: true });
  scrub.draw();
});
window.addEventListener('keydown', (e) => {
  if (['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement && document.activeElement.tagName)) return;
  const k = e.key;
  if (k === ' ') { e.preventDefault(); clock.toggle(); }
  else if (k === 'ArrowRight') { e.preventDefault(); stepBy(1); } else if (k === 'ArrowLeft') { e.preventDefault(); stepBy(-1); }
  else if (k === 'ArrowUp') { e.preventDefault(); clock.faster(); } else if (k === 'ArrowDown') { e.preventDefault(); clock.slower(); }
  else if (k === 'n') jumpMarker(1); else if (k === 'N') jumpMarker(-1);
  else if (k === 'h' || k === 'H') document.querySelector(`#viewMode button[data-vm="${engine.replay ? 'hindsight' : 'replay'}"]`).click();
});

// ------------------------------------------------------------------ header controls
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
toggle('#tQuotes', 'quotes'); toggle('#tVol', 'volume'); toggle('#tSpread', 'spread'); toggle('#tQAge', 'qageLine'); toggle('#log', 'log'); $('#log').classList.remove('on');
$('#tAuto').onclick = () => { const on = !engine.cfg.autoY; $('#tAuto').classList.toggle('on', on); engine.setConfig({ autoY: on }); };
$('#yPrice').onclick = () => { engine.setConfig({ yMode: 'price' }); $('#yPrice').classList.add('on'); $('#yPct').classList.remove('on'); };
$('#yPct').onclick = () => { engine.setConfig({ yMode: 'pct' }); $('#yPct').classList.add('on'); $('#yPrice').classList.remove('on'); };
document.querySelectorAll('#modeGrp button').forEach((b) => b.onclick = () => {
  document.querySelectorAll('#modeGrp button').forEach((x) => x.classList.remove('on')); b.classList.add('on');
  if (b.dataset.mode) engine.setConfig({ mode: 'dots' }); else engine.setConfig({ mode: 'candles', barSeconds: +b.dataset.bar });
  setTimeout(() => scrub.draw(), 400);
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
