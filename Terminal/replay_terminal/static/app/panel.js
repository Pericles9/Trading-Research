// Base class for every dockable panel: title bar with the link-group picker and a settings menu, state that saves
// with the layout (dockview panel parameters), and the contract dockview's vanilla renderer expects (element, init, dispose).
import { App, GROUPS, GROUP_COLOR, adoptIfEmpty, ctxOf } from './store.js';
import { icon, button as iconBtn } from './icons.js';

let popover = null;
export function closePopover() { if (popover) { popover.remove(); popover = null; } }
document.addEventListener('pointerdown', (e) => { if (popover && !popover.contains(e.target) && !e.target.closest('[data-keep-popover]')) closePopover(); }, true);

export function showPopover(anchor, build) {
  closePopover();
  const el = document.createElement('div'); el.className = 'popover'; popover = el;
  build(el);
  document.body.appendChild(el);
  const r = anchor.getBoundingClientRect();
  el.style.left = Math.max(4, Math.min(window.innerWidth - el.offsetWidth - 4, r.left)) + 'px';
  el.style.top = Math.min(window.innerHeight - el.offsetHeight - 4, r.bottom + 2) + 'px';
  return el;
}

export class Panel {
  /** @param {string} type  @param {string} label */
  constructor(type, label) {
    this.type = type; this.label = label; this.state = { link: 'A' };
    this.element = document.createElement('div'); this.element.className = `panel panel-${type}`;
    this.bar = document.createElement('div'); this.bar.className = 'pbar';
    this.body = document.createElement('div'); this.body.className = 'pbody';
    this.element.append(this.bar, this.body);
  }

  // ---- dockview contract
  init(p) {
    this.api = p.api; this.containerApi = p.containerApi; this.id = p.api.id;
    Object.assign(this.state, p.params || {});
    App.panels.set(this.id, this);
    this._buildBar();
    this.build();
    adoptIfEmpty(this);
    this.onContext(ctxOf(this));
  }
  dispose() { App.panels.delete(this.id); this.onDispose(); }

  // ---- to override
  build() {}
  onContext() {}
  onDispose() {}
  onSetting() {}
  settingsSchema() { return []; }
  extraBar() {}

  // ---- state
  serialize() { return { ...this.state }; }
  saveState() { try { this.api.updateParameters(this.serialize()); } catch (e) { /* not yet attached */ } }
  setLink(l) {
    this.state.link = l;
    const c = ctxOf(this);
    if (l !== 'none' && !(App.groups[l] && App.groups[l].ticker) && this.state.ticker) App.groups[l] = { ticker: this.state.ticker, date: this.state.date };
    this.saveState(); this._paintLink(); this.onContext(ctxOf(this)); void c;
  }
  setSetting(k, v) { this.state[k] = v; this.saveState(); this.onSetting(k, v); }

  // ---- title bar
  _buildBar() {
    this.bar.textContent = '';
    const title = document.createElement('span'); title.className = 'ptitle'; title.textContent = this.label; this.bar.appendChild(title);
    this.extraBar(this.bar);
    const sp = document.createElement('span'); sp.className = 'grow'; this.bar.appendChild(sp);
    this.linkBtn = document.createElement('button'); this.linkBtn.className = 'pbtn'; this.linkBtn.title = 'link group: panels in the same colour share the ticker and date'; this.linkBtn.setAttribute('data-keep-popover', '');
    this.linkBtn.onclick = () => showPopover(this.linkBtn, (el) => {
      for (const g of GROUPS) {
        const b = document.createElement('button'); b.className = 'menuitem';
        b.innerHTML = `<i class="dot" style="background:${GROUP_COLOR[g]}"></i>${g === 'none' ? 'unlinked' : 'group ' + g}`;
        b.onclick = () => { this.setLink(g); closePopover(); }; el.appendChild(b);
      }
    });
    this.bar.appendChild(this.linkBtn); this._paintLink();
    const schema = this.settingsSchema();
    if (schema.length) {
      const gear = document.createElement('button'); gear.className = 'pbtn'; gear.replaceChildren(icon('sliders')); gear.title = 'panel settings'; gear.setAttribute('data-keep-popover', '');
      gear.onclick = () => showPopover(gear, (el) => this._settingsForm(el));
      this.bar.appendChild(gear);
    }
    const fl = document.createElement('button'); fl.className = 'pbtn'; fl.title = 'float / dock this panel'; iconBtn(fl, 'float', '⧉');
    fl.onclick = () => {
      const panel = this.containerApi.getPanel(this.id);
      try {
        if (panel.group.api.location.type === 'floating') {
          const ref = this.containerApi.groups.find((g) => g.api.location.type === 'grid');
          if (ref) this.containerApi.moveGroupOrPanel({ from: { groupId: panel.group.id, panelId: this.id }, to: { group: ref, position: 'center' } });
        } else this.containerApi.addFloatingGroup(panel, { x: 60, y: 60, width: 520, height: 380 });
      } catch (e) { console.error(e); }
    };
    this.bar.appendChild(fl);
  }
  _paintLink() { this.linkBtn.innerHTML = `<i class="dot" style="background:${GROUP_COLOR[this.state.link || 'none']}"></i>${this.state.link && this.state.link !== 'none' ? this.state.link : ''}`; }

  _settingsForm(el) {
    const h = document.createElement('div'); h.className = 'pophead'; h.textContent = `${this.label} settings`; el.appendChild(h);
    for (const f of this.settingsSchema()) {
      const row = document.createElement('label'); row.className = 'setrow'; row.append(Object.assign(document.createElement('span'), { textContent: f.label }));
      let inp; const cur = this.state[f.key] ?? f.default;
      if (f.type === 'bool') { inp = document.createElement('input'); inp.type = 'checkbox'; inp.checked = !!cur; inp.onchange = () => this.setSetting(f.key, inp.checked); }
      else if (f.type === 'select') { inp = document.createElement('select'); for (const [v, t] of f.options) inp.add(new Option(t, v)); inp.value = String(cur); inp.onchange = () => this.setSetting(f.key, isNaN(+inp.value) ? inp.value : +inp.value); }
      else if (f.type === 'color') { inp = document.createElement('input'); inp.type = 'color'; inp.value = cur; inp.oninput = () => this.setSetting(f.key, inp.value); }
      else if (f.type === 'number') { inp = document.createElement('input'); inp.type = 'number'; inp.step = f.step || 1; inp.min = f.min ?? 0; inp.max = f.max ?? 99; inp.value = cur; inp.style.width = '70px'; inp.onchange = () => this.setSetting(f.key, +inp.value); }
      row.appendChild(inp); el.appendChild(row);
    }
  }
}
