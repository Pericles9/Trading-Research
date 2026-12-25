// The "best so far" mark. A study collection names its best version once (`best` in studies/<collection>/collection.json); the runs list, the strategy library and the Studies tab all read it from here.
const mk = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); for (const k of kids) if (k != null) e.append(k); return e; };
let LOAD = null, BEST = [];
export const setBest = (collections) => { BEST = collections.filter((c) => c.best).map((c) => ({ ...c.best, collection: c.id, about: c.title })); };
/** Reads the marks once. A failure leaves the lists unmarked, never broken. */
export const loadBest = () => (LOAD = LOAD || fetch('/api/studies').then((r) => (r.ok ? r.json() : { collections: [] })).then((d) => setBest(d.collections)).catch(() => { LOAD = null; }));
/** The best version a run, a strategy or a study belongs to, or undefined. */
export const bestFor = (kind, id, collection) => BEST.find((b) => b[kind] === id && (!collection || b.collection === collection));
export const bestTag = (b, text = 'best so far') => mk('span', { className: 'badge best', textContent: `★ ${text}`, title: `${b.about ? `${b.about}: ` : ""}${b.title}` });
