// Search over the indicator catalogue (the chart's Indicators menu). Pure functions, no DOM: tested from Python through node (tests/test_indicator_search.py).
//
//   words            every word must match somewhere (AND); a word matches a name / id word start best, then anywhere in the name or id, then the category, the parameter and output
//                    names, the description, the long documentation, and finally as a subsequence of the id or name ("hwk exc" finds hawkes_excitation)
//   "exact phrase"   the phrase, as written, in the name, id, description or documentation
//   -word            leave out anything that matches the word
//   cat:book         only that category (also id:, unit:, pane:price|sub, is:composite)
//
// rank(list, query, longById) -> [{sx, score}] best first (all of them, by name, for an empty query); ranges(text, query) -> [[from, to], ...] to highlight.

const norm = (s) => String(s == null ? '' : s).toLowerCase();
const FIELDS = new Set(['cat', 'category', 'id', 'unit', 'pane', 'is']);

/** [{ t: 'word', neg: bool, field: 'cat'|null, phrase: bool }] */
export function parseQuery(text) {
  const out = [], re = /(-?)(?:(\w+):)?(?:"([^"]*)"|(\S+))/g;
  let m;
  while ((m = re.exec(String(text || '')))) {
    const neg = m[1] === '-', key = m[2] ? m[2].toLowerCase() : null, raw = m[3] != null ? m[3] : m[4];
    if (key && !FIELDS.has(key)) { const t = norm(`${key}:${raw}`); if (t.length > 1) out.push({ t, neg, field: null, phrase: m[3] != null }); continue; }
    const t = norm(raw).trim();
    if (t) out.push({ t, neg, field: key === 'category' ? 'cat' : key, phrase: m[3] != null });
  }
  return out;
}

const subseq = (t, s) => { let i = 0; for (let k = 0; k < s.length && i < t.length; k++) if (s[k] === t[i]) i++; return i === t.length; };
const words = (s) => norm(s).split(/[^a-z0-9]+/).filter(Boolean);

function fieldsOf(sx, long) {
  const name = norm(sx.name), id = norm(sx.id);
  return {
    id, name, cat: norm(sx.category), unit: norm(sx.unit), pane: norm(sx.pane),
    idWords: id.split('_').filter(Boolean), nameWords: words(sx.name),
    compact: (id + name).replace(/[^a-z0-9]/g, ''),
    params: norm([...(sx.params || []).flatMap((p) => [p.key, p.label]), ...(sx.outputs || []).flatMap((o) => [o.key, o.label])].join(' ')),
    doc: norm(sx.doc), expr: norm(sx.composite ? sx.composite.expr : ''), long: norm(long),
  };
}

function wordScore(t, f) {
  if (f.id === t || f.name === t) return 100;
  if (f.id.startsWith(t) || f.nameWords.some((w) => w.startsWith(t)) || f.idWords.some((w) => w.startsWith(t))) return 60;
  if (f.id.includes(t) || f.name.includes(t)) return 40;
  if (f.compact.includes(t.replace(/[^a-z0-9]/g, ''))) return 35;
  if (f.cat.includes(t)) return 25;
  if (f.params.includes(t)) return 15;
  if (f.expr.includes(t) || f.doc.includes(t)) return 10;
  if (f.long.includes(t)) return 5;
  if (t.length >= 3 && [...f.idWords, ...f.nameWords].some((w) => w[0] === t[0] && w.length > t.length && subseq(t, w))) return 8;       // an abbreviation of one word: hwk -> hawkes
  return 0;
}

function phraseScore(t, f) {
  if (f.name.includes(t) || f.id.includes(t)) return 50;
  if (f.doc.includes(t) || f.expr.includes(t)) return 20;
  return f.long.includes(t) ? 8 : 0;
}

/** null when the indicator does not match; else its score. */
export function score(sx, terms, long = '') {
  if (!terms.length) return 0;
  const f = fieldsOf(sx, long);
  let total = 0, positive = 0;
  for (const q of terms) {
    if (q.field) {
      const ok = q.field === 'cat' ? f.cat.includes(q.t) : q.field === 'id' ? f.id.includes(q.t) : q.field === 'unit' ? f.unit.includes(q.t) : q.field === 'pane' ? f.pane.startsWith(q.t)
        : q.field === 'is' ? (q.t === 'composite' ? !!sx.composite : f.pane.startsWith(q.t)) : true;
      if (ok === q.neg) return null;
      if (!q.neg) { total += 5; positive++; }
      continue;
    }
    const s = q.phrase ? phraseScore(q.t, f) : wordScore(q.t, f);
    if (q.neg) { if (s > 0) return null; continue; }
    if (!s) return null;
    total += s; positive++;
  }
  return positive || terms.every((q) => q.neg) ? total : null;
}

export function rank(list, query, longById = new Map()) {
  const terms = parseQuery(query);
  if (!terms.length) return list.map((sx) => ({ sx, score: 0 }));
  const out = [];
  for (const sx of list) { const s = score(sx, terms, longById.get(sx.id) || ''); if (s != null) out.push({ sx, score: s }); }
  return out.sort((a, b) => b.score - a.score || String(a.sx.name).localeCompare(String(b.sx.name)));
}

/** Character ranges of `text` to highlight for the plain words and phrases of the query (merged, sorted). */
export function ranges(text, query) {
  const t = norm(text), spans = [];
  for (const q of parseQuery(query)) {
    if (q.neg || q.field) continue;
    let from = 0, i;
    while (q.t && (i = t.indexOf(q.t, from)) >= 0) { spans.push([i, i + q.t.length]); from = i + q.t.length; }
  }
  spans.sort((a, b) => a[0] - b[0]);
  const out = [];
  for (const s of spans) { const last = out[out.length - 1]; if (last && s[0] <= last[1]) last[1] = Math.max(last[1], s[1]); else out.push([...s]); }
  return out;
}
