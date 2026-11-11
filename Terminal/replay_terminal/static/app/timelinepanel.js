// Timeline: events per day across the whole date range as a histogram (the shared CalendarStrip, calendar.js). Wheel zooms
// (years -> months -> days), drag pans, double-click resets, click a bar to load that day into the linked panels. Colour by
// crossing session, year, or in-scope. The day bar above the header draws the same strip, smaller.
import { Panel } from './panel.js';
import { App, bus, ctxOf, setCtx } from './store.js';
import { CalendarStrip, loadCalendar } from './calendar.js';

export class TimelinePanel extends Panel {
  constructor() { super('timeline', 'Timeline'); this.state = { ...this.state, colorBy: 'session', includeOut: false }; }
  settingsSchema() {
    return [{ key: 'colorBy', label: 'Colour by', type: 'select', options: [['session', 'session of the crossing'], ['year', 'year'], ['scope', 'in scope / out of scope']], default: 'session' },
      { key: 'includeOut', label: 'Count out-of-scope events', type: 'bool', default: false }];
  }
  build() {
    this.cv = document.createElement('canvas'); this.cv.className = 'tlcanvas'; this.body.appendChild(this.cv);
    this.tip = document.createElement('div'); this.tip.className = 'tltip'; this.body.appendChild(this.tip);
    this.strip = new CalendarStrip(this.cv, this.tip, { style: () => this.state, selected: () => (ctxOf(this) || {}).date, pick: (d) => setCtx(this, { date: d.d }) });
    this.load();
    this.offSealed = bus.on('sealed-changed', () => this.load(true));
  }
  onDispose() { this.strip && this.strip.dispose(); this.offSealed && this.offSealed(); }
  onSetting() { this.draw(); }
  onContext() { this.draw(); }

  async load(fresh) {
    const days = await loadCalendar(fresh);
    App.days = days.filter((d) => d.n_in > 0).map((d) => d.d);
    this.strip.setDays(days); this.strip.fitAll(); this.draw();
  }
  draw() { if (this.strip) this.strip.draw(); }
  // the strip's state, for the browser checks
  get days() { return this.strip.days; } get hit() { return this.strip.hit; } get view() { return this.strip.view; }
  get mx() { return this.strip.mx; } set mx(v) { this.strip.mx = v; }
  onWheel(e) { this.strip.onWheel(e); }
  click() { const d = this.mx != null ? this.strip.dayAt(this.mx) : null; if (d) setCtx(this, { date: d.d }); }
}
