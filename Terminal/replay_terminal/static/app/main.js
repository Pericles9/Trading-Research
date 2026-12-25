// Boot: dockview shell, header menus (layouts, panels, shortcuts), global keyboard shortcuts, sealed-2025 switch.
import { Panel, showPopover, closePopover } from './panel.js';
import { icon, svg, label } from './icons.js';
import { ChartPanel } from './chartpanel.js';
import { TransportPanel, jumpMarker, setReplayMode, stepBy } from './transportpanel.js';
import { EventsPanel } from './eventspanel.js';
import { MboListPanel } from './mbolistpanel.js';
import { L2Panel } from './l2panel.js';
import { OrderMapPanel } from './ordermappanel.js';
import { QueuePanel } from './queuepanel.js';
import { CallPanel } from './callpanel.js';
import { TimelinePanel } from './timelinepanel.js';
import { ScannerPanel, jumpAlert } from './scannerpanel.js';
import { GridPanel } from './gridpanel.js';
import { OverlayPanel } from './overlaypanel.js';
import { LeaderboardPanel } from './leaderboardpanel.js';
import { ActivityPanel } from './activitypanel.js';
import { Fundamentals, QuoteBox, Tape } from './infopanels.js';
import { BookmarksPanel, addBookmarkHere } from './bookmarks.js';
import { BacktestPanel } from './backtestpanel.js';
import { applyTheme, themeEditor } from './theme.js';
import { downloadLayoutPNG } from './snapshot.js';
import { DayBar, stepTarget } from './daybar.js';
import { BUILTINS, PANEL_LABELS, apply, applyBuiltin, capture, nextId, server } from './layouts.js';
import { App, bestEvent, bus, clearEventsCache, ctxOf, eventsFor, j, panelsOfType, sealedDate, setCtx } from './store.js';

const $ = (s) => document.querySelector(s);
const TYPES = { mbolist: MboListPanel, l2: L2Panel, ordermap: OrderMapPanel, orderqueue: QueuePanel, callit: CallPanel, chart: ChartPanel, transport: TransportPanel, events: EventsPanel, scanner: ScannerPanel, grid: GridPanel, overlay: OverlayPanel, leaderboard: LeaderboardPanel, activity: ActivityPanel, timeline: TimelinePanel, quote: QuoteBox, tape: Tape, fundamentals: Fundamentals, bookmarks: BookmarksPanel, backtest: BacktestPanel };
const dv = window['dockview-core'];
let api = null, layoutName = null;

// ------------------------------------------------------------------ banners
function refreshGlobalBanner() {
  const el = $('#banners'); el.textContent = '';
  const open = panelsOfType('chart').filter((c) => c.cur && sealedDate(c.cur.date));
  if (open.length) { const d = document.createElement('div'); d.className = 'banner seal'; d.textContent = 'SEALED YEAR (D40): a 2025 day is open. 2025 is reserved for the strategy book; you are seeing it because "show sealed 2025" is on.'; el.appendChild(d); }
}
bus.on('mode', () => App.refreshClockRange());
bus.on('day-opened', refreshGlobalBanner); bus.on('ctx', () => setTimeout(refreshGlobalBanner, 300));
bus.on('ctx', ({ ctx }) => { if (ctx && ctx.date && ctx.ticker) { try { history.replaceState(null, '', `#${ctx.date}/${ctx.ticker}`); } catch (e) { /* ignore */ } } });

// ------------------------------------------------------------------ layouts
async function startupLayout() {
  const want = new URLSearchParams(location.search).get('layout');                    // /?layout=MBO opens a built-in layout by name
  if (want && BUILTINS[want]) { layoutName = null; applyBuiltin(api, want); return; }
  const lst = await server.list().catch(() => ({ names: [], default: null }));
  if (lst.default) { try { const d = await server.get(lst.default); layoutName = lst.default; apply(api, d); return; } catch (e) { console.error('default layout failed', e); } }
  layoutName = null; applyBuiltin(api, 'Single event');
}

/** `/?bt=<run hash>#date/ticker` (the results page's event links): the saved backtest run's trades for that event, drawn on the chart. Kept in App.btOverlay so a chart opened later still gets them. */
async function loadBtOverlay() {
  const h = new URLSearchParams(location.search).get('bt'), m = location.hash.match(/#(\d{4}-\d{2}-\d{2})\/([A-Za-z.-]+)/);
  if (!h || !m || !/^[0-9a-f]{6,32}$/.test(h)) return;
  const [date, ticker] = [m[1], m[2].toUpperCase()];
  try {
    const [t, runs] = await Promise.all([fetch(`/api/backtest/runs/${h}/trades?ticker=${ticker}&date=${date}&limit=5000`).then((r) => r.json()), fetch('/api/backtest/runs').then((r) => r.json())]);
    const run = (runs.runs || []).find((r) => r.hash === h);
    App.btOverlay = { ticker, date, label: `${run ? run.strategy_name || run.strategy : 'run'} · run ${h}`, trades: t.trades || [] };
    if (!App.btOverlay.trades.length) toast(`run ${h} has no trade on ${ticker} ${date}`);
  } catch (e) { console.error('backtest overlay failed', e); }
}

async function initialContext() {
  const m = location.hash.match(/#(\d{4}-\d{2}-\d{2})\/([A-Za-z.-]+)/);
  const pool = App.tickDays.length ? App.tickDays : App.days;             // open on a day that has something to draw
  let date = m ? m[1] : pool[Math.floor(pool.length * 0.6)], ticker = m ? m[2] : null;
  if (date && sealedDate(date) && !App.settings.show_sealed_2025) { date = App.days[App.days.length - 1]; ticker = null; }
  if (!ticker) { const evs = await eventsFor(date); const best = bestEvent(evs); ticker = best ? best.ticker : null; }
  return { date, ticker };
}

function layoutMenu(anchor) {
  showPopover(anchor, async (el) => {
    el.classList.add('wide');
    const lst = await server.list().catch(() => ({ names: [], default: null }));
    const head = (t) => { const h = document.createElement('div'); h.className = 'pophead'; h.textContent = t; el.appendChild(h); };
    const item = (txt, fn, extra, ic) => { const b = document.createElement('button'); b.className = 'menuitem'; b.innerHTML = (ic ? svg(ic, 'lead') : '') + txt; b.onclick = () => { closePopover(); fn(); }; el.appendChild(b); if (extra) extra(b); return b; };
    head('Built-in');
    for (const n of Object.keys(BUILTINS)) item(n, () => { layoutName = null; applyBuiltin(api, n); });
    head(`Saved${lst.names.length ? '' : ' (none yet)'}`);
    for (const n of lst.names) {
      const row = document.createElement('div'); row.className = 'menurow';
      const b = document.createElement('button'); b.className = 'menuitem grow'; b.replaceChildren(...(n === lst.default ? [icon('star-fill', 'starred'), ' '] : []), n); b.onclick = async () => { closePopover(); try { apply(api, await server.get(n)); layoutName = n; } catch (e) { alert('Could not load layout: ' + (e.body || e)); } };
      const star = document.createElement('button'); star.className = 'pbtn'; star.replaceChildren(icon(n === lst.default ? 'star-fill' : 'star')); star.title = 'make this the default layout (loaded at startup)'; star.onclick = async () => { await server.setDefault(n === lst.default ? null : n); closePopover(); };
      const del = document.createElement('button'); del.className = 'pbtn'; del.replaceChildren(icon('x')); del.title = 'delete'; del.onclick = async () => { if (confirm(`Delete layout "${n}"?`)) { await server.remove(n); closePopover(); } };
      row.append(b, star, del); el.appendChild(row);
    }
    head('Current layout');
    item('Save…', async () => { const n = prompt('Layout name', layoutName || 'My layout'); if (!n) return; try { await server.save(n, capture(api, n)); layoutName = n; } catch (e) { alert('Could not save: ' + (e.body || e)); } }, null, 'save');
    if (layoutName) item(`Save over “${layoutName}”`, async () => { await server.save(layoutName, capture(api, layoutName)); }, null, 'save');
    item('Set as default…', async () => { let n = layoutName; if (!n) { n = prompt('Save the current layout as (it becomes the default)', 'My layout'); if (!n) return; await server.save(n, capture(api, n)); layoutName = n; } await server.setDefault(n); }, null, 'star');
    item('Export JSON', () => { const blob = new Blob([JSON.stringify(capture(api, layoutName), null, 1)], { type: 'application/json' }); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `${(layoutName || 'layout').replace(/\W+/g, '_')}.json`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); }, null, 'download');
    item('Import JSON…', () => { const inp = document.createElement('input'); inp.type = 'file'; inp.accept = '.json,application/json'; inp.onchange = async () => { const f = inp.files[0]; if (!f) return; try { const d = JSON.parse(await f.text()); apply(api, d); layoutName = null; if (d.name && confirm(`Also save it as "${d.name}"?`)) { await server.save(d.name, d); layoutName = d.name; } } catch (e) { alert('Not a valid layout file: ' + e.message); } }; inp.click(); }, null, 'upload');
  });
}

/** The strategy library is a page (/backtest#library), not a dock panel: this opens it in its own tab. */
const openLibrary = () => window.open('/backtest#library', '_blank');
function panelsMenu(anchor) {
  showPopover(anchor, (el) => {
    const h = document.createElement('div'); h.className = 'pophead'; h.textContent = 'Add a panel'; el.appendChild(h);
    for (const t of Object.keys(PANEL_LABELS)) {
      const b = document.createElement('button'); b.className = 'menuitem'; b.textContent = PANEL_LABELS[t];
      b.onclick = () => { closePopover(); addPanel(t); }; el.appendChild(b);
    }
    const sep = document.createElement('div'); sep.className = 'pophead'; sep.textContent = 'Not a panel'; el.appendChild(sep);
    const lib = document.createElement('button'); lib.className = 'menuitem';
    lib.append(label('library', 'Strategy library'), ' ', icon('external', 'after')); lib.title = 'every strategy with its latest saved results and your notes (opens in a new tab)';
    lib.onclick = () => { closePopover(); openLibrary(); }; el.appendChild(lib);
  });
}
function addPanel(type) {
  const ref = api.activePanel;
  const p = api.addPanel({ id: nextId(type), component: type, title: PANEL_LABELS[type], params: { link: 'A' }, ...(ref ? { position: { referencePanel: ref, direction: 'right' } } : {}) });
  p.api.setActive();
}

const SHORTCUTS = [
  ['Space', 'play / pause the shared clock'], ['← / →', 'step back / forward (1 print, 1 second or 1 minute: the Clock panel’s step selector)'],
  ['↑ / ↓', 'faster / slower (1× … 1000×)'], ['N / Shift+N', 'next / previous marker: crossing, gap start or end, 09:30 open, 16:00 close'],
  ['A / Shift+A', 'next / previous scanner alert (needs a Scanner panel)'], ['B', 'bookmark the focused chart at the clock (Bookmarks panel lists them)'], ['H', 'toggle Replay / Hindsight'], ['[  /  ]', 'previous / next event day in the focused panel’s link group'], ['{  /  }', 'a week back / forward (then the nearest event day that way)'],
  ['Day bar', 'top strip: ‹ › day, « » week, click a bar or type a date; the coloured chip picks the link group it moves'],
  ['Wheel', 'chart: zoom time about the cursor (Shift: zoom price); timeline: zoom years → days'], ['Drag', 'chart / timeline: pan'], ['Double-click', 'chart: fit the data; timeline: show everything'],
  ['Click a bar', 'timeline: load that day'], ['Click a row', 'events: open that ticker in the linked charts'], ['?', 'this sheet'],
];
function shortcutSheet() {
  const m = document.createElement('div'); m.className = 'modal';
  m.innerHTML = `<div class="card"><div class="pophead">Keyboard shortcuts <button class="pbtn close">${svg('x')}</button></div><table>${SHORTCUTS.map(([k, d]) => `<tr><td><kbd>${k}</kbd></td><td>${d}</td></tr>`).join('')}</table></div>`;
  m.onclick = (e) => { if (e.target === m || e.target.classList.contains('close')) m.remove(); };
  document.body.appendChild(m);
}

// ------------------------------------------------------------------ toast, theme, screenshot
function toast(text) { const t = document.createElement('div'); t.className = 'toast'; t.textContent = text; document.body.appendChild(t); setTimeout(() => t.remove(), 3500); }
bus.on('toast', toast);

// ------------------------------------------------------------------ keyboard
window.addEventListener('keydown', (e) => {
  const tag = document.activeElement && document.activeElement.tagName;
  if (['INPUT', 'SELECT', 'TEXTAREA'].includes(tag) || e.ctrlKey || e.metaKey || e.altKey) return;
  const k = e.key, clock = App.clock;
  const unit = () => { const t = panelsOfType('transport')[0]; return t ? t.$('#stepUnit').value : 'print'; };
  if (k === ' ') { e.preventDefault(); clock.toggle(); }
  else if (k === 'ArrowRight') { e.preventDefault(); stepBy(1, unit()); } else if (k === 'ArrowLeft') { e.preventDefault(); stepBy(-1, unit()); }
  else if (k === 'ArrowUp') { e.preventDefault(); clock.faster(); } else if (k === 'ArrowDown') { e.preventDefault(); clock.slower(); }
  else if (k === 'n') jumpMarker(1); else if (k === 'N') jumpMarker(-1);
  else if (k === 'a') jumpAlert(1); else if (k === 'A') jumpAlert(-1);
  else if (k === 'h' || k === 'H') setReplayMode(!App.replay);
  else if (k === 'b' || k === 'B') addBookmarkHere().then((b) => b && toast(`Bookmarked ${b.label}`));
  else if (k === '?') shortcutSheet();
  else if (k === '[' || k === ']') stepDay(k === ']' ? 1 : -1);
  else if (k === '{' || k === '}') stepDay(k === '}' ? 7 : -7);
});
/** dir +-1: previous / next event day; +-7: a week back / forward (then the nearest event day that way). Same rule as the day bar. */
function stepDay(dir) {
  const ap = api.activePanel, panel = ap && App.panels.get(ap.id) || panelsOfType('chart')[0]; if (!panel) return;
  const t = stepTarget(App.days, ctxOf(panel).date || null, dir);
  if (t) setCtx(panel, { date: t });
}

// ------------------------------------------------------------------ sealed 2025 (D40)
$('#sealed').onchange = async (e) => {
  App.settings = await j('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ show_sealed_2025: e.target.checked }) });
  clearEventsCache();
  const cal = await j('/api/calendar'); App.days = cal.days.map((d) => d.d);
  bus.emit('sealed-changed');
  if (!App.settings.show_sealed_2025) {                                    // turned off: anything showing a 2025 day moves to the last open day
    const last = App.days[App.days.length - 1];
    for (const g of ['A', 'B', 'C', 'D']) if (sealedDate(App.groups[g].date)) { const p = [...App.panels.values()].find((x) => x.state.link === g); if (p) await setCtx(p, { date: last }); }
    for (const p of App.panels.values()) if (p.state.link === 'none' && sealedDate(p.state.date)) await setCtx(p, { date: last });
  } else { for (const p of App.panels.values()) if (p.type === 'events' || p.type === 'scanner') p._date = null; for (const p of App.panels.values()) p.onContext(ctxOf(p)); }
  refreshGlobalBanner();
};

// ------------------------------------------------------------------ start at end of yesterday (system-wide, see store.js startFor)
async function startChanged() {
  const wasAtStart = App.clock.t != null && !App.clock.playing && App.clock.t === App.clock.lo;
  App.settings = await j('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ start_prior_close: $('#leadOn').checked }) });
  bus.emit('start-setting');                                  // every chart re-derives its axis and default view
  App.refreshClockRange();                                    // the clock range of every panel (either mode)
  if (wasAtStart && App.clock.t !== App.clock.lo) App.clock.set(App.clock.lo, { jump: true });      // a clock parked at the start moves with it; one mid-day stays put
}
$('#leadOn').onchange = startChanged;
$('#haltsOn').onchange = async () => {                      // indicators re-read the source: every chart refetches its indicators
  App.settings = await j('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ exclude_halts: $('#haltsOn').checked }) });
  bus.emit('halts-setting');
};

// ------------------------------------------------------------------ boot
async function boot() {
  const [cond, settings, cal] = await Promise.all([j('/api/conditions'), j('/api/settings'), j('/api/calendar')]);
  App.cond = cond; App.settings = settings; App.days = cal.days.map((d) => d.d); App.tickDays = cal.days.filter((d) => d.n_ticks > 0).map((d) => d.d);
  $('#sealed').checked = settings.show_sealed_2025;
  applyTheme(settings.theme);
  $('#leadOn').checked = !!settings.start_prior_close;
  $('#haltsOn').checked = settings.exclude_halts !== false;
  api = dv.createDockview($('#dock'), {
    className: 'dockview-theme-dark',
    createComponent: (options) => new TYPES[options.name](),
  });
  window.__dock = api; window.__clock = App.clock;
  window.__app = { App, addPanel, capture: (n) => capture(api, n), apply: (d) => apply(api, d), applyBuiltin: (n) => applyBuiltin(api, n), setCtx, eventsFor, panelsOfType };
  App.groups.A = await initialContext();
  await loadBtOverlay();
  $('#layoutsBtn').onclick = (e) => layoutMenu(e.currentTarget);
  $('#panelsBtn').onclick = (e) => panelsMenu(e.currentTarget);
  $('#helpBtn').onclick = shortcutSheet;
  $('#libBtn').replaceChildren(label('library', 'Strategy library'), ' ', icon('external', 'after')); $('#libBtn').onclick = openLibrary;
  $('#themeBtn').onclick = (e) => themeEditor(e.currentTarget);
  $('#shotBtn').onclick = async () => { try { const n = await downloadLayoutPNG('replay_terminal'); toast(`Saved layout PNG (${Math.round(n / 1024)} kB)`); } catch (e) { console.error(e); toast('Layout PNG failed: ' + e.message); } };
  await startupLayout();
  App.daybar = new DayBar($('#daybar'));
  window.__ready = true;
}
boot().catch((e) => { console.error(e); const d = document.createElement('div'); d.className = 'banner warn'; d.textContent = 'Startup failed: ' + (e.body || e.message || e); $('#banners').appendChild(d); });
