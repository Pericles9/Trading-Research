// One icon set for the whole UI: 16px line icons that take the colour of the text around them (currentColor), so they follow every theme and every button state.
// `svg(name)` is the markup (for innerHTML templates); `icon(name)` is a ready element; `label(name, text)` is an icon followed by a text label (a button's content).
// Purely visual: no behaviour depends on these.
const P = {
  x: '<path d="M4 4l8 8M12 4L4 12"/>',
  plus: '<path d="M8 3.2v9.6M3.2 8h9.6"/>',
  play: '<path class="f" d="M5.2 3.3v9.4L12.6 8z"/>',
  pause: '<path class="f" d="M4.8 3.3h2.3v9.4H4.8zM8.9 3.3h2.3v9.4H8.9z"/>',
  'step-back': '<path class="f" d="M11.2 3.3v9.4L4.4 8z"/>',
  'step-fwd': '<path class="f" d="M3.6 3.3v9.4L9.8 8z"/><path d="M12 3.6v8.8"/>',
  'skip-start': '<path d="M4 3.6v8.8"/><path class="f" d="M12.4 3.3v9.4L5.8 8z"/>',
  'skip-end': '<path class="f" d="M3.6 3.3v9.4L10.2 8z"/><path d="M12 3.6v8.8"/>',
  'marker-prev': '<path d="M6.2 4L2.8 8l3.4 4"/><path class="f" d="M12.3 8L9.8 5.1 7.3 8l2.5 2.9z"/>',
  'marker-next': '<path d="M9.8 4l3.4 4-3.4 4"/><path class="f" d="M3.7 8l2.5-2.9L8.7 8l-2.5 2.9z"/>',
  'chev-left': '<path d="M10 3.6L5.6 8l4.4 4.4"/>',
  'chev-right': '<path d="M6 3.6L10.4 8 6 12.4"/>',
  star: '<path d="M8 2.2l1.7 3.6 3.9.5-2.9 2.7.8 3.9L8 11l-3.5 1.9.8-3.9L2.4 6.3l3.9-.5z"/>',
  'star-fill': '<path class="f" d="M8 2.2l1.7 3.6 3.9.5-2.9 2.7.8 3.9L8 11l-3.5 1.9.8-3.9L2.4 6.3l3.9-.5z"/>',
  sliders: '<path d="M2.8 5h10.4M2.8 11h10.4"/><circle cx="6" cy="5" r="1.7" class="o"/><circle cx="10.2" cy="11" r="1.7" class="o"/>',
  warning: '<path d="M8 2.6L14 13H2z"/><path d="M8 6.6v3M8 11.3v.1"/>',
  external: '<path d="M6.2 3.6h6.2v6.2M12.4 3.6L4 12"/>',
  refresh: '<path d="M13 8a5 5 0 1 1-1.5-3.6"/><path d="M13 2.8v3.2h-3.2"/>',
  edit: '<path d="M3 13l.8-3.2L10.6 3a1.4 1.4 0 0 1 2 0l.4.4a1.4 1.4 0 0 1 0 2L6.2 12.2z"/><path d="M9.4 4.3l2.3 2.3"/>',
  'radio-on': '<circle cx="8" cy="8" r="4.6"/><circle cx="8" cy="8" r="2" class="f"/>',
  'radio-off': '<circle cx="8" cy="8" r="4.6"/>',
  pause2: '<path d="M5.4 3.8v8.4M10.6 3.8v8.4"/>',
};
export const names = Object.keys(P);
export const svg = (name, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 16 16" width="1em" height="1em" aria-hidden="true" focusable="false">${P[name] || ''}</svg>`;
export function icon(name, cls = '') {
  const t = document.createElement('template');
  t.innerHTML = svg(name, cls);
  return t.content.firstChild;
}
/** An icon followed by a text label: the content of a button. */
export function label(name, text) {
  const s = document.createElement('span');
  s.className = 'iclabel';
  s.append(icon(name), document.createTextNode(text));
  return s;
}
