// Theme editor: colours for the app chrome and the chart canvases, applied live and saved in user/settings.json (key `theme`).
// Keys: bg, panel, line, text, dim, accent, buy, sell -> CSS variables (and the dockview tab colours derived from them);
// chartBg, chartGrid -> the chart engine. A chart's own colours (its gear menu) still win over buy / sell.
// Not themed: the cross-market canvases (grid, overlay, activity) keep their fixed palette; presets are dark for that reason.
import { App, bus, j } from './store.js';
import { showPopover, closePopover } from './panel.js';

export const THEME_FIELDS = [
  ['bg', 'Background', '#0e0f11'], ['panel', 'Panels / bars', '#161719'], ['line', 'Borders', '#2b2d31'], ['text', 'Text', '#d1d3d7'],
  ['dim', 'Dim text', '#8b8f94'], ['accent', 'Accent / selected', '#5b8fd0'], ['buy', 'Up / buy', '#3da57f'], ['sell', 'Down / sell', '#d9645f'],
  ['chartBg', 'Chart background', '#111213'], ['chartGrid', 'Chart grid', '#222528'],
];
export const PRESETS = {
  'Default dark': {},
  Darker: { bg: '#070809', panel: '#0d0e10', line: '#222528', chartBg: '#070809', chartGrid: '#1a1c1e' },
  Slate: { bg: '#1a1c1e', panel: '#242629', line: '#3a3e44', text: '#d7dde8', dim: '#a1a5ab', chartBg: '#1e2022', chartGrid: '#31353a' },
  'High contrast': { bg: '#000000', panel: '#0a0a0a', line: '#444444', text: '#eef0f3', dim: '#b0b0b0', accent: '#17a2e8', buy: '#15d175', sell: '#ea2c51', chartBg: '#000000', chartGrid: '#2a2a2a' },
  Amber: { bg: '#080602', panel: '#0e0b04', line: '#2e250c', text: '#d4a64a', dim: '#926a0e', accent: '#d4a64a', chartBg: '#080602', chartGrid: '#221a08' },
};
const DV = { bg: ['--dv-background-color', '--dv-group-view-background-color'], panel: ['--dv-tabs-and-actions-container-background-color', '--dv-activegroup-hiddenpanel-tab-background-color', '--dv-inactivegroup-hiddenpanel-tab-background-color'],
  line: ['--dv-paneview-header-border-color', '--dv-separator-border', '--dv-tab-divider-color'], text: ['--dv-activegroup-visiblepanel-tab-color'], dim: ['--dv-activegroup-hiddenpanel-tab-color', '--dv-inactivegroup-hiddenpanel-tab-color'] };
const dflt = Object.fromEntries(THEME_FIELDS.map(([k, , d]) => [k, d]));

App.theme = {};

/** Apply a theme (object of overrides) to the page and to every chart. */
export function applyTheme(theme) {
  App.theme = { ...(theme || {}) };
  const root = document.documentElement, dock = document.getElementById('dock');
  for (const [k] of THEME_FIELDS) {
    const v = App.theme[k];
    if (['chartBg', 'chartGrid'].includes(k)) continue;
    if (v) root.style.setProperty('--' + k, v); else root.style.removeProperty('--' + k);
    for (const dv of DV[k] || []) { if (v && dock) dock.style.setProperty(dv, v); else if (dock) dock.style.removeProperty(dv); }
  }
  bus.emit('theme', App.theme);
}
/** Chart-engine colours implied by the theme (merged into each engine's theme by the chart panel). */
export function engineTheme() {
  const t = App.theme || {};
  const out = {};
  if (t.chartBg) out.bg = t.chartBg;
  if (t.chartGrid) { out.grid = t.chartGrid; out.axis = t.chartGrid; }
  if (t.text) out.textStrong = t.text;
  if (t.dim) out.text = t.dim;
  return out;
}

let saveTimer = null;
function save() { clearTimeout(saveTimer); saveTimer = setTimeout(async () => { try { App.settings = await j('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ theme: App.theme }) }); } catch (e) { console.error(e); } }, 400); }

export function themeEditor(anchor) {
  showPopover(anchor, (el) => {
    el.style.minWidth = '280px';
    const h = document.createElement('div'); h.className = 'pophead'; h.textContent = 'Theme'; el.appendChild(h);
    const presets = document.createElement('div'); presets.style.cssText = 'display:flex;flex-wrap:wrap;gap:4px;padding:4px 8px';
    const inputs = {};
    const sync = () => { for (const [k] of THEME_FIELDS) inputs[k].value = App.theme[k] || dflt[k]; };
    for (const [name, vals] of Object.entries(PRESETS)) { const b = document.createElement('button'); b.textContent = name; b.onclick = () => { applyTheme(vals); sync(); save(); }; presets.appendChild(b); }
    el.appendChild(presets);
    for (const [k, label] of THEME_FIELDS) {
      const row = document.createElement('label'); row.className = 'setrow'; row.append(Object.assign(document.createElement('span'), { textContent: label }));
      const inp = document.createElement('input'); inp.type = 'color'; inputs[k] = inp; inp.value = App.theme[k] || dflt[k];
      inp.oninput = () => { applyTheme({ ...App.theme, [k]: inp.value }); save(); };
      row.appendChild(inp); el.appendChild(row);
    }
    const note = document.createElement('div'); note.className = 'dim small'; note.style.padding = '4px 8px 6px';
    note.textContent = 'A chart\'s own colours (its gear menu) override up/down. Grid, overlay and activity panels keep a fixed palette.';
    el.appendChild(note);
    const done = document.createElement('button'); done.textContent = 'Close'; done.style.margin = '0 8px 8px'; done.onclick = closePopover; el.appendChild(done);
  });
}
