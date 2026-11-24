// The regime-conditions form, shared by the relationship-plots page (which times the plots read) and the chart (which stretches of the day to shade).
// A regime form is { on, combine: 'all'|'any', confirm_s, hold_s, conds: [{ expr, kind: 'states'|'range'|'z'|'pctile', states: [], text: '>1.5; -1..0', unit: 'min'|'prints',
// window_min, window_n, invert }] }; specFromForm turns it into the server's spec (plotting/regime.py). Nothing here talks to the server.

export const KIND_LABEL = { states: 'is one of these states', range: 'value is in these bands', z: 'rolling z-score is in these bands', pctile: 'rolling percentile (0-100) is in these bands' };

const CSS = `
.rgui .row { display: flex; gap: 6px; align-items: center; margin: 4px 0; flex-wrap: wrap; }
.rgui .cond { border: 1px solid var(--line, #2b2d31); border-radius: 3px; padding: 5px 8px 6px; margin: 6px 0; background: #121415; } .rgui .cond .bad { color: #d9645f; font-size: 11px; }
.rgui .cond .x { margin-left: auto; color: var(--dim, #8b8f94); cursor: pointer; } .rgui .cond .x:hover { color: var(--sell, #d9645f); } .rgui .cond label.cb { color: var(--text, #d1d3d7); margin-right: 8px; display: inline-flex; gap: 4px; align-items: center; }
.rgui input[type=text], .rgui input[type=number], .rgui select { background: #1d1f22; color: var(--text, #d1d3d7); border: 1px solid var(--line, #2b2d31); border-radius: 3px; padding: 2px 6px; font: 12px Cascadia Mono, Consolas, monospace; max-width: 100%; }
.rgui .cond input[type=text] { flex: 1; min-width: 150px; }
`;
/** The conditions form styled for a page that has no CSS of its own for it (the chart's menu): put it inside an element with class "rgui". */
export function ensureRegimeStyle() { if (!document.getElementById('rgui-style')) document.head.append(Object.assign(document.createElement('style'), { id: 'rgui-style', textContent: CSS })); }

const mk = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); for (const k of kids) e.append(k); return e; };
const keyOf = (o) => (typeof o === 'string' ? o : o.key);

/** lookup = { indicators: [{ id, outputs: ['key' | {key}] }], states: { id: { output: { values, names } } } }  (what /api/plots/meta and /api/indicators give). */
export function indOf(expr, lookup) {
  const m = (expr || '').trim().match(/^([A-Za-z_][A-Za-z0-9_]*)(?:\.([A-Za-z_][A-Za-z0-9_]*))?/); if (!m) return null;
  const i = (lookup.indicators || []).find((x) => x.id === m[1]);
  return i ? { ind: i, out: m[2] || keyOf((i.outputs || [])[0] || 'value') } : null;
}
export function stateInfo(expr, lookup) {
  const o = indOf(expr, lookup); if (!o || (expr.trim().match(/^[^{]*[+\-*/(]/))) return null;
  const si = lookup.states && lookup.states[o.ind.id];
  return si && si[o.out] ? { ...si[o.out], id: o.ind.id } : null;
}

export function parseBands(text) {
  const out = [], num = /^[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?$/;
  for (const raw of String(text || '').split(/[;,]/).map((t) => t.trim()).filter(Boolean)) {
    let m;
    if ((m = raw.match(/^>=?\s*(\S+)$/)) && num.test(m[1])) out.push([+m[1], null]);
    else if ((m = raw.match(/^<=?\s*(\S+)$/)) && num.test(m[1])) out.push([null, +m[1]]);
    else if (raw.includes('..')) { const [a, b] = raw.split('..').map((t) => t.trim()); if ((a && !num.test(a)) || (b && !num.test(b))) return { err: `'${raw}' is not lo..hi` }; out.push([a ? +a : null, b ? +b : null]); }
    else return { err: `'${raw}': write a band as lo..hi, >x or <x` };
  }
  return { bands: out };
}

export function condIssue(c) {
  if (!(c.expr || '').trim()) return 'needs an expression';
  if (c.kind === 'states') return (c.states || []).length ? null : 'tick at least one state';
  const p = parseBands(c.text); if (p.err) return p.err; if (!p.bands.length) return 'give at least one band, e.g. >1.5  or  -1..1';
  return null;
}

/** The server's regime spec from a form (the valid conditions only), or null when none is valid. Ignores `R.on`: the caller decides whether it is switched on. */
export function specFromForm(R) {
  if (!R) return null;
  const conds = (R.conds || []).filter((c) => !condIssue(c)).map((c) => (c.kind === 'states' ? { expr: c.expr.trim(), kind: 'states', states: c.states, invert: !!c.invert }
    : { expr: c.expr.trim(), kind: c.kind, bands: parseBands(c.text).bands, ...(c.kind === 'range' ? {} : c.unit === 'prints' ? { window_ticks: Math.max(2, Math.round(+c.window_n || 500)) } : { window_s: Math.round((+c.window_min || 30) * 60) }), invert: !!c.invert }));
  return conds.length ? { conditions: conds, combine: R.combine === 'any' ? 'any' : 'all', confirm_s: +R.confirm_s || 0, hold_s: +R.hold_s || 0 } : null;
}

export function newCond(expr, lookup) {
  const si = stateInfo(expr || '', lookup);
  return si ? { expr, kind: 'states', states: [], text: '', window_min: 30, invert: false } : { expr: expr || '', kind: 'z', states: [], text: '>1', window_min: 30, invert: false };
}

export function newForm(expr, lookup) { return { on: true, combine: 'all', confirm_s: 0, hold_s: 0, conds: [newCond(expr, lookup)] }; }

/** One-line description of a form, for lists: "kalman_intensity z > 1 · hawkes_regime in 1, 2". */
export function formText(R) {
  return (R.conds || []).map((c) => (c.kind === 'states' ? `${c.expr} in ${(c.states || []).join(', ') || '…'}` : `${c.kind === 'range' ? '' : c.kind === 'z' ? 'z-score of ' : 'percentile of '}${c.expr} ${c.text || '…'}`)).join(R.combine === 'any' ? ' or ' : ' and ');
}

/** Draw the conditions of R into `box`. ctx: { lookup, listId (a <datalist> of expressions or null), onChange(redraw?) , onFocusInput(input) }.
 *  Every edit calls ctx.onChange(); the caller redraws (draw again) and refreshes whatever depends on the spec. */
export function renderConditions(box, R, ctx) {
  box.textContent = '';
  R.conds.forEach((c, i) => {
    const issue = condIssue(c), upd = () => ctx.onChange();
    const ex = mk('input', { type: 'text', value: c.expr || '', placeholder: 'indicator or expression', spellcheck: false });
    if (ctx.listId) ex.setAttribute('list', ctx.listId);
    if (ctx.onFocusInput) ex.onfocus = () => ctx.onFocusInput(ex);
    ex.onchange = () => { c.expr = ex.value.trim(); upd(); };
    const kind = mk('select'); for (const k of Object.keys(KIND_LABEL)) kind.add(new Option(KIND_LABEL[k], k, false, k === c.kind));
    kind.onchange = () => { c.kind = kind.value; if (c.kind !== 'states' && !c.text) c.text = c.kind === 'pctile' ? '>80' : '>1'; upd(); };
    const inv = mk('input', { type: 'checkbox', checked: !!c.invert }); inv.onchange = () => { c.invert = inv.checked; upd(); };
    const row3 = mk('div', { className: 'row' });
    if (c.kind === 'states') {
      const si = stateInfo(c.expr, ctx.lookup), vals = si ? si.values : [0, 1, 2, 3];
      if (!si) row3.append(mk('span', { className: 'dim small', textContent: 'state values:' }));
      for (const v of vals) {
        const cb = mk('input', { type: 'checkbox', checked: (c.states || []).includes(v) });
        cb.onchange = () => { const on = new Set(c.states || []); if (cb.checked) on.add(v); else on.delete(v); c.states = [...on].sort((a, b) => a - b); upd(); };
        row3.append(mk('label', { className: 'cb' }, cb, ` ${si && si.names && si.names[String(v)] ? `${si.names[String(v)]} (${v})` : v}`));
      }
    } else {
      const t = mk('input', { type: 'text', value: c.text || '', placeholder: c.kind === 'pctile' ? '>80   or   0..20; 90..' : '>1.5   or   -1..1; 2..', spellcheck: false, title: 'bands of the value that count as in: lo..hi (either end may be blank), >x, <x. Several, separated by ; = in any of them' });
      t.onchange = () => { c.text = t.value; upd(); }; row3.append(t);
      if (c.kind !== 'range') {
        const ticks = c.unit === 'prints';
        const w = mk('input', { type: 'number', value: ticks ? (c.window_n ?? 500) : (c.window_min ?? 30), min: ticks ? 2 : 1, step: ticks ? 50 : 5, style: 'width:64px', title: ticks ? 'trailing window: the last N prints' : 'trailing window' });
        w.onchange = () => { if (ticks) c.window_n = Math.max(2, Math.round(+w.value || 500)); else c.window_min = Math.max(1, +w.value || 30); upd(); };
        const u = mk('select', { title: 'window in minutes, or in prints (ticks): the last N prints, whatever time they span' }); u.add(new Option('min', 'min', false, !ticks)); u.add(new Option('prints', 'prints', false, ticks));
        u.onchange = () => { c.unit = u.value; upd(); };
        row3.append(mk('span', { className: 'dim small', textContent: 'window' }), w, u);
      }
    }
    box.append(mk('div', { className: 'cond' }, mk('div', { className: 'row' }, ex, mk('span', { className: 'x', textContent: '×', title: 'remove this condition', onclick: () => { R.conds.splice(i, 1); upd(); } })),
      mk('div', { className: 'row' }, kind, mk('label', { className: 'cb' }, inv, ' not')), row3, ...(issue ? [mk('div', { className: 'bad', textContent: `${issue} (not used until fixed)` })] : [])));
  });
}
