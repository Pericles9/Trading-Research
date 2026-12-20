// Bookmarks: named (ticker, date, clock time) places you want to get back to. Stored on the server (user/bookmarks.json), shared by
// every layout. Click a row to open that name on that day with the clock put at the bookmarked time. Press B (or the ★ on a chart)
// to bookmark where you are. A bookmark is navigation only: opening one in Replay does not reveal anything after its time.
import { fmtClock } from '../engine/format.js';
import { Panel } from './panel.js';
import { icon, label as withIcon, svg } from './icons.js';
import { App, bus, j, panelsOfType, primaryChart, setCtx, sealedDate } from './store.js';

let cache = null;
export async function loadBookmarks(force = false) { if (!cache || force) cache = (await j('/api/bookmarks')).bookmarks; return cache; }
const emit = () => bus.emit('bookmarks');

/** Bookmark the chart you are looking at, at the clock (or the view centre when there is no clock). Returns the bookmark or null. */
export async function addBookmarkHere(label) {
  const ch = primaryChart('A') || panelsOfType('chart')[0]; if (!ch || !ch.cur) return null;
  const e = ch.engine, t_ms = App.clock.t != null ? App.clock.t : (e.view.x0 + e.view.x1) / 2;
  const lab = label || `${ch.cur.ticker} ${fmtClock(t_ms, 0)}`;
  const r = await j('/api/bookmarks', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ticker: ch.cur.ticker, date: ch.cur.date, t_ms, label: lab }) });
  await loadBookmarks(true); emit(); return r.bookmark;
}

/** Open a bookmark: the linked chart takes its ticker and date, then the clock goes to its time. */
export async function gotoBookmark(b) {
  if (sealedDate(b.date) && !App.settings.show_sealed_2025) { bus.emit('toast', 'That bookmark is in sealed 2025 (D40): turn on "show sealed 2025" to open it.'); return false; }
  const ch = primaryChart('A') || panelsOfType('chart')[0]; if (!ch) return false;
  const same = ch.cur && ch.cur.ticker === b.ticker && ch.cur.date === b.date;
  const opened = same ? Promise.resolve() : new Promise((res) => { const off = bus.on('day-opened', ({ meta }) => { if (meta.ticker === b.ticker && meta.date === b.date) { off(); res(); } }); setTimeout(() => { off(); res(); }, 15000); });
  if (!same) await setCtx(ch, { ticker: b.ticker, date: b.date });
  await opened;
  App.clock.pause(); App.clock.set(b.t_ms, { jump: true });
  return true;
}

export class BookmarksPanel extends Panel {
  constructor() { super('bookmarks', 'Bookmarks'); this.state = { ...this.state, link: 'none' }; this.filter = ''; }
  build() {
    const tools = document.createElement('div'); tools.className = 'etools';
    const add = Object.assign(document.createElement('button'), { title: 'bookmark the focused chart at the clock (B)' }); add.append(withIcon('star', 'Bookmark here'));
    add.onclick = () => addBookmarkHere();
    const f = Object.assign(document.createElement('input'), { placeholder: 'filter…', size: 12, spellcheck: false }); f.oninput = () => { this.filter = f.value.trim().toLowerCase(); this.render(); };
    this.count = document.createElement('span'); this.count.className = 'dim small';
    tools.append(add, f, this.count);
    this.list = document.createElement('div'); this.list.className = 'bmlist';
    this.body.append(tools, this.list);
    this.off = bus.on('bookmarks', () => this.reload());
    this.reload();
  }
  onDispose() { this.off && this.off(); }
  async reload() { try { await loadBookmarks(true); } catch (e) { /* offline */ } this.render(); }
  render() {
    const rows = (cache || []).filter((b) => !this.filter || `${b.label} ${b.ticker} ${b.date} ${b.note}`.toLowerCase().includes(this.filter)).sort((a, b) => (b.created || '').localeCompare(a.created || ''));
    this.count.textContent = `${rows.length} bookmark${rows.length === 1 ? '' : 's'}`;
    this.list.textContent = '';
    if (!rows.length) { const d = document.createElement('div'); d.className = 'dim pad'; d.textContent = 'No bookmarks yet. Press B on a chart, or use Bookmark here above.'; this.list.appendChild(d); return; }
    for (const b of rows) {
      const row = document.createElement('div'); row.className = 'bmrow'; row.dataset.id = b.id;
      const lab = document.createElement('span'); lab.className = 'bmlabel'; lab.textContent = b.label || '(untitled)'; lab.title = 'double-click to rename';
      lab.ondblclick = (e) => { e.stopPropagation(); const inp = Object.assign(document.createElement('input'), { value: b.label, size: 22 }); lab.replaceWith(inp); inp.focus(); inp.select();
        const done = async (ok) => { if (ok) await j(`/api/bookmarks/${b.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ label: inp.value }) }); await this.reload(); };
        inp.onkeydown = (ev) => { if (ev.key === 'Enter') done(true); else if (ev.key === 'Escape') done(false); }; inp.onblur = () => done(true); };
      const meta = document.createElement('span'); meta.className = 'dim small'; meta.textContent = `${b.ticker}  ${b.date}  ${fmtClock(b.t_ms, 0)} ET`;
      const del = Object.assign(document.createElement('button'), { title: 'delete this bookmark', className: 'pbtn' }); del.append(icon('x'));
      del.onclick = async (e) => { e.stopPropagation(); await j(`/api/bookmarks/${b.id}`, { method: 'DELETE' }); await this.reload(); };
      row.append(lab, meta, del); row.onclick = () => gotoBookmark(b);
      this.list.appendChild(row);
    }
  }
}
