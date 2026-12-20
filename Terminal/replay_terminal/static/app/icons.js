// Icons come from the folder static/icons (one `name.svg` per icon), served as one bundle at /api/icons and read once when the page starts.
// To add or swap an icon: drop `name.svg` in that folder and reload. An icon with no usable file falls back to TEXT, so nothing ever shows blank: `svg(name, cls, text)`,
// `icon(name, cls, text)` and `button(name, text)` all take the words to show instead; markup in static HTML says `data-icon="name"` and keeps its words in the element.
// Icons are drawn in the colour of the text around them (currentColor). Purely visual: no behaviour depends on them.
let SET = {};
try {
  const r = await fetch('/api/icons');
  if (r.ok) SET = await r.json();
} catch (e) { /* offline or server too old: every icon shows its text */ }

export const names = Object.keys(SET);
export const has = (name) => !!SET[name];
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const markup = (name, cls) => `<svg class="ic ${cls}" viewBox="${esc(SET[name].vb)}" width="1em" height="1em" aria-hidden="true" focusable="false">${SET[name].body}</svg>`;

/** Markup for innerHTML templates: the icon, or `text` (default: nothing) when the folder has none by that name. */
export const svg = (name, cls = '', text = '') => (has(name) ? markup(name, cls) : esc(text));

/** A ready element: the icon, or a text node when the folder has none by that name. */
export function icon(name, cls = '', text = '') {
  if (!has(name)) return document.createTextNode(text);
  const t = document.createElement('template');
  t.innerHTML = markup(name, cls);
  return t.content.firstChild;
}

/** An icon followed by its words: the content of a button that keeps its label. Without the icon file it is just the words. */
export function label(name, text) {
  const s = document.createElement('span');
  s.className = 'iclabel';
  s.append(icon(name), document.createTextNode(text));
  return s;
}

/** Make `el` an icon-only control that keeps its words as the tooltip and the accessible name; with no icon file the words stay on it. */
export function button(el, name, text, title) {
  const t = title || text;
  if (has(name)) {
    el.replaceChildren(icon(name));
    if (!el.title) el.title = t;
    el.setAttribute('aria-label', t);
    el.classList.add('iconly');
  } else {
    el.textContent = text;
  }
  return el;
}

/** Static markup: every element with data-icon="name" becomes icon-only (its text becomes the tooltip) when the folder has that icon, else it keeps its text. */
export function apply(root = document) {
  for (const el of root.querySelectorAll('[data-icon]:not([data-icon-done])')) {
    el.setAttribute('data-icon-done', '');
    const text = el.textContent.trim();
    if (has(el.dataset.icon)) button(el, el.dataset.icon, text, el.dataset.iconTitle || '');
  }
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => apply());
else apply();
