// Layouts: dockview's own JSON (panel positions, tabs, splits, floating groups, each panel's saved settings and link) plus
// the link-group contexts and the replay mode. Saved on the server under user/layouts/, one can be the default;
// export/import are plain JSON files. Two built-in starting layouts are built in code.
import { App, bus, j, setCtx } from './store.js';

export const PANEL_LABELS = { mbolist: 'MBO events', l2: 'L2 book', ordermap: 'Order map', orderqueue: 'Order queue', callit: 'Call the pause', chart: 'Chart', transport: 'Clock', events: 'Events', scanner: 'Scanner', grid: 'Grid', overlay: 'Overlay', leaderboard: 'Leaderboard', activity: 'Activity', timeline: 'Timeline', quote: 'Quote', tape: 'Tape', fundamentals: 'Fundamentals', bookmarks: 'Bookmarks', backtest: 'Backtest' };
let seq = 0;
export const nextId = (type) => `${type}-${Date.now().toString(36)}${(seq++).toString(36)}`;

export const BUILTINS = {
  'Order flow': (api) => {                                   // every Nasdaq order as a line, the queue at the clock, the ordinary chart above, and random pauses to call by eye
    App.replay = true;                                       // Replay: nothing after the clock is on the screen, so a pause can be called honestly
    const chart = api.addPanel({ id: nextId('chart'), component: 'chart', title: 'Chart', params: { link: 'A' } });
    const map = api.addPanel({ id: nextId('ordermap'), component: 'ordermap', title: 'Order map', params: { link: 'A' }, position: { referencePanel: chart, direction: 'below' } });
    const queue = api.addPanel({ id: nextId('orderqueue'), component: 'orderqueue', title: 'Order queue', params: { link: 'A' }, position: { direction: 'right' }, initialWidth: 430 });
    const call = api.addPanel({ id: nextId('callit'), component: 'callit', title: 'Call the pause', params: { link: 'A' }, position: { referencePanel: queue, direction: 'below' } });
    const list = api.addPanel({ id: nextId('mbolist'), component: 'mbolist', title: 'MBO events', params: { link: 'A' }, position: { referencePanel: call, direction: 'within' } });
    const clock = api.addPanel({ id: nextId('transport'), component: 'transport', title: 'Clock', params: { link: 'A' }, position: { referencePanel: map, direction: 'below' } });
    call.api.setActive(); void list;
    for (const [p, size] of [[queue, { width: 430 }], [clock, { height: 130 }], [chart, { height: 230 }], [call, { height: 330 }]]) { try { p.api.setSize(size); } catch (e) { /* sizes are a nicety */ } }
    bus.emit('mode');
  },
  'MBO': (api) => {                                          // every purchased MBO event-day in a list, the chart with the MBO layer on, the clock, and the quote / tape
    const list = api.addPanel({ id: nextId('mbolist'), component: 'mbolist', title: 'MBO events', params: { link: 'A' } });
    const chart = api.addPanel({ id: nextId('chart'), component: 'chart', title: 'Chart', params: { link: 'A', mbo: true, mboTrades: true }, position: { referencePanel: list, direction: 'right' }, initialWidth: 1000 });
    const clock = api.addPanel({ id: nextId('transport'), component: 'transport', title: 'Clock', params: { link: 'A' }, position: { referencePanel: chart, direction: 'below' }, initialHeight: 190 });
    const quote = api.addPanel({ id: nextId('quote'), component: 'quote', title: 'Quote', params: { link: 'A' }, position: { referencePanel: chart, direction: 'right' }, initialWidth: 300 });
    const tape = api.addPanel({ id: nextId('tape'), component: 'tape', title: 'Tape', params: { link: 'A' }, position: { referencePanel: quote, direction: 'below' } });
    for (const [p, size] of [[list, { width: 400 }], [clock, { height: 190 }], [quote, { width: 300, height: 270 }]]) { try { p.api.setSize(size); } catch (e) { /* sizes are a nicety */ } }
    const l2 = api.addPanel({ id: nextId('l2'), component: 'l2', title: 'L2 book', params: { link: 'A' }, position: { referencePanel: tape, direction: 'within' } });   // the book as price levels, a tab beside the tape
    l2.api.setActive();
    j('/api/mbo/events').then((r) => {                       // open the newest visible MBO day, so the layout is never empty
      const ev = (r.events || []).filter((x) => x.in_scope !== false).sort((a, b) => (a.date < b.date ? 1 : -1))[0] || (r.events || [])[0];
      const ch = [...App.panels.values()].find((x) => x.type === 'chart');
      if (ev && ch) setCtx(ch, { ticker: ev.ticker, date: ev.date });
    }).catch(() => {});
  },
  'Single event': (api) => {
    const chart = api.addPanel({ id: nextId('chart'), component: 'chart', title: 'Chart', params: { link: 'A' } });
    api.addPanel({ id: nextId('events'), component: 'events', title: 'Events', params: { link: 'A' }, position: { referencePanel: chart, direction: 'left' }, initialWidth: 330 });
    api.addPanel({ id: nextId('transport'), component: 'transport', title: 'Clock', params: { link: 'A' }, position: { referencePanel: chart, direction: 'below' }, initialHeight: 200 });
    const quote = api.addPanel({ id: nextId('quote'), component: 'quote', title: 'Quote', params: { link: 'A' }, position: { referencePanel: chart, direction: 'right' }, initialWidth: 330 });
    const tape = api.addPanel({ id: nextId('tape'), component: 'tape', title: 'Tape', params: { link: 'A' }, position: { referencePanel: quote, direction: 'below' } });
    api.addPanel({ id: nextId('fundamentals'), component: 'fundamentals', title: 'Fundamentals', params: { link: 'A' }, position: { referencePanel: tape, direction: 'within' } });
    quote.api.setActive && tape.api.setActive();
  },
  'Backtest': (api) => {                                     // the event list, the chart with the trades on it, and a roomy Backtest panel; Replay follows the clock
    const chart = api.addPanel({ id: nextId('chart'), component: 'chart', title: 'Chart', params: { link: 'A' } });
    api.addPanel({ id: nextId('events'), component: 'events', title: 'Events', params: { link: 'A' }, position: { referencePanel: chart, direction: 'left' }, initialWidth: 300 });
    const bt = api.addPanel({ id: nextId('backtest'), component: 'backtest', title: 'Backtest', params: { link: 'A' }, position: { referencePanel: chart, direction: 'right' }, initialWidth: 540 });
    const clock = api.addPanel({ id: nextId('transport'), component: 'transport', title: 'Clock', params: { link: 'A' }, position: { referencePanel: chart, direction: 'below' }, initialHeight: 190 });
    for (const [p, size] of [[bt, { width: 540 }], [clock, { height: 190 }]]) { try { p.api.setSize(size); } catch (e) { /* sizes are a nicety */ } }
  },
  'Scanner replay': (api) => {
    App.replay = true;                                       // a scanner replay starts in Replay mode, before any panel reads the mode
    const sc = api.addPanel({ id: nextId('scanner'), component: 'scanner', title: 'Scanner', params: { link: 'A' } });
    const chart = api.addPanel({ id: nextId('chart'), component: 'chart', title: 'Chart', params: { link: 'A' }, position: { referencePanel: sc, direction: 'right' }, initialWidth: 880 });
    api.addPanel({ id: nextId('transport'), component: 'transport', title: 'Clock', params: { link: 'A' }, position: { referencePanel: chart, direction: 'below' }, initialHeight: 200 });
    const quote = api.addPanel({ id: nextId('quote'), component: 'quote', title: 'Quote', params: { link: 'A' }, position: { referencePanel: sc, direction: 'below' }, initialHeight: 230 });
    api.addPanel({ id: nextId('fundamentals'), component: 'fundamentals', title: 'Fundamentals', params: { link: 'A' }, position: { referencePanel: quote, direction: 'within' } });
  },
  'Cross-market': (api) => {
    App.replay = true;                                       // scanner, leaderboard, grid, overlay and activity strip all follow one replay clock
    const sc = api.addPanel({ id: nextId('scanner'), component: 'scanner', title: 'Scanner', params: { link: 'A' } });
    const grid = api.addPanel({ id: nextId('grid'), component: 'grid', title: 'Grid', params: { link: 'A' }, position: { referencePanel: sc, direction: 'right' }, initialWidth: 760 });
    const ov = api.addPanel({ id: nextId('overlay'), component: 'overlay', title: 'Overlay', params: { link: 'A' }, position: { referencePanel: grid, direction: 'right' }, initialWidth: 560 });
    api.addPanel({ id: nextId('leaderboard'), component: 'leaderboard', title: 'Leaderboard', params: { link: 'A' }, position: { referencePanel: sc, direction: 'below' }, initialHeight: 330 });
    api.addPanel({ id: nextId('activity'), component: 'activity', title: 'Activity', params: { link: 'A' }, position: { referencePanel: grid, direction: 'below' }, initialHeight: 260 });
    const clock = api.addPanel({ id: nextId('transport'), component: 'transport', title: 'Clock', params: { link: 'A' }, position: { referencePanel: ov, direction: 'below' }, initialHeight: 210 });
    const lb = [...api.panels].find((p) => p.id.startsWith('leaderboard')), act = [...api.panels].find((p) => p.id.startsWith('activity'));
    for (const [p, size] of [[sc, { width: 520 }], [grid, { width: 760 }], [lb, { height: 300 }], [act, { height: 250 }], [clock, { height: 200 }]]) { try { p.api.setSize(size); } catch (e) { /* sizes are a nicety */ } }
  },
  'Market day': (api) => {
    const tl = api.addPanel({ id: nextId('timeline'), component: 'timeline', title: 'Timeline', params: { link: 'A' } });
    const ev = api.addPanel({ id: nextId('events'), component: 'events', title: 'Events', params: { link: 'A' }, position: { referencePanel: tl, direction: 'below' }, initialHeight: 520 });
    const chart = api.addPanel({ id: nextId('chart'), component: 'chart', title: 'Chart', params: { link: 'A' }, position: { referencePanel: ev, direction: 'right' }, initialWidth: 760 });
    api.addPanel({ id: nextId('transport'), component: 'transport', title: 'Clock', params: { link: 'A' }, position: { referencePanel: chart, direction: 'below' }, initialHeight: 200 });
    const quote = api.addPanel({ id: nextId('quote'), component: 'quote', title: 'Quote', params: { link: 'A' }, position: { referencePanel: ev, direction: 'below' }, initialHeight: 220 });
    api.addPanel({ id: nextId('fundamentals'), component: 'fundamentals', title: 'Fundamentals', params: { link: 'A' }, position: { referencePanel: quote, direction: 'within' } });
    tl.api.setSize && tl.api.setSize({ height: 150 });
  },
};

export function capture(api, name) {
  return { app: 'replay_terminal', version: 1, name: name || null, savedAt: new Date().toISOString(),
    dock: api.toJSON(), groups: JSON.parse(JSON.stringify(App.groups)), watch: JSON.parse(JSON.stringify(App.watch || {})), replay: App.replay, follow: App.follow };
}

export function apply(api, data) {
  if (!data || !data.dock) throw new Error('not a Replay Terminal layout');
  App.clock.pause();
  api.clear();
  if (data.groups) App.groups = { A: {}, B: {}, C: {}, D: {}, ...data.groups };
  App.replay = !!data.replay; App.follow = data.follow !== false; App.watch = data.watch || {};
  api.fromJSON(data.dock);
  bus.emit('mode');
}

export function applyBuiltin(api, name) {
  App.clock.pause();
  api.clear();
  BUILTINS[name](api);
}

export const server = {
  list: () => j('/api/layouts'),
  get: (n) => j(`/api/layouts/${encodeURIComponent(n)}`),
  save: (n, data) => j(`/api/layouts/${encodeURIComponent(n)}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }),
  remove: (n) => j(`/api/layouts/${encodeURIComponent(n)}`, { method: 'DELETE' }),
  setDefault: (n) => j('/api/layouts-default', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: n }) }),
};
