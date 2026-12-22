// The evidence viewer (/backtest#file/<repository path>): a finding's evidence opens here, read-only, inside the Terminal. Markdown reports are rendered, JSON and text shown as they are, CSV and the first rows of a
// parquet file as tables, a folder as a listing, a chart in a sandboxed frame. Everything is built with textContent / DOM nodes (files are free text), never innerHTML.
const mk = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); for (const k of kids) e.append(k); return e; };
const REPO_PATH = /^(results|docs|research|config|prompts|tools|src|tests|Terminal)\/[^\s`'"()<>]+$/;
const hashFor = (p) => `#file/${p.split('/').map(encodeURIComponent).join('/')}`;
export const linkFor = (p) => hashFor(String(p).replace(/\\/g, '/'));
const human = (n) => (n == null ? '' : n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`);
const norm = (base, rel) => { const out = base.split('/').slice(0, -1); for (const s of rel.split('/')) { if (s === '..') out.pop(); else if (s !== '.' && s !== '') out.push(s); } return out.join('/'); };

// ---- a small markdown renderer: headings, paragraphs, lists, tables, code, quotes, rules, links, bold, italic, inline code
function inline(text, from, into) {
  const re = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\[[^\]]*\]\([^)\s]+\))|(\*[^*\s][^*]*\*)/g;
  let i = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > i) into.append(text.slice(i, m.index));
    const t = m[0];
    if (t[0] === '`') {
      const code = t.slice(1, -1), p = code.replace(/:\d+(-\d+)?$/, '').replace(/[.,;]+$/, '');
      if (REPO_PATH.test(p)) into.append(mk('a', { href: linkFor(p), textContent: code, style: 'font-family:monospace;font-size:12px' }));
      else into.append(mk('code', { textContent: code, style: 'background:#1f2124;padding:0 3px;border-radius:3px' }));
    } else if (t.startsWith('**')) into.append(mk('b', { textContent: t.slice(2, -2) }));
    else if (t[0] === '[') {
      const mm = /^\[([^\]]*)\]\(([^)\s]+)\)$/.exec(t), label = mm[1], url = mm[2];
      if (/^https?:\/\//.test(url)) into.append(mk('a', { href: url, textContent: label, target: '_blank', rel: 'noopener noreferrer' }));
      else if (url.startsWith('#') || /^[a-z]+:/i.test(url)) into.append(label);
      else { const q = norm(from, decodeURIComponent(url.split('#')[0])); into.append(REPO_PATH.test(q) || /^CLAUDE\.md$/.test(q) ? mk('a', { href: linkFor(q), textContent: label }) : label); }
    } else into.append(mk('i', { textContent: t.slice(1, -1) }));
    i = m.index + t.length;
  }
  if (i < text.length) into.append(text.slice(i));
  return into;
}
const cells = (l) => l.trim().replace(/^\|/, '').replace(/\|$/, '').split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, '|'));
const isSep = (l) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(l || '') && (l || '').includes('-');
export function markdown(src, from) {
  const root = mk('div', { style: 'max-width:980px;line-height:1.5' });
  let L = src.replace(/\r\n?/g, '\n').split('\n');
  if (L[0] === '---') { const e = L.indexOf('---', 1); if (e > 0) L = L.slice(e + 1); }
  let i = 0;
  const TD = 'border:1px solid #2a2c30;padding:2px 7px;font-size:12px;vertical-align:top';
  while (i < L.length) {
    const l = L[i];
    if (!l.trim()) { i++; continue; }
    if (/^\s*<!--/.test(l)) { while (i < L.length && !L[i].includes('-->')) i++; i++; continue; }
    const f = /^\s*(```|~~~)/.exec(l);
    if (f) { const buf = []; i++; while (i < L.length && !L[i].trim().startsWith(f[1])) buf.push(L[i++]); i++; root.append(mk('pre', { textContent: buf.join('\n'), style: 'background:#16181b;padding:8px;overflow-x:auto;font-size:12px' })); continue; }
    const h = /^(#{1,6})\s+(.*)$/.exec(l);
    if (h) { root.append(inline(h[2], from, mk(`h${Math.min(h[1].length + 1, 6)}`, { style: 'margin:16px 0 6px' }))); i++; continue; }
    if (/^\s*([-*_])\1{2,}\s*$/.test(l)) { root.append(mk('hr', { style: 'border:0;border-top:1px solid #2a2c30;margin:12px 0' })); i++; continue; }
    if (l.includes('|') && isSep(L[i + 1])) {
      const head = cells(l); i += 2; const rows = [];
      while (i < L.length && L[i].includes('|') && L[i].trim()) rows.push(cells(L[i++]));
      const t = mk('table', { style: 'border-collapse:collapse;margin:8px 0' }), th = mk('tr');
      for (const c of head) th.append(inline(c, from, mk('th', { style: `${TD};text-align:left;background:#1b1d20` })));
      t.append(th);
      for (const r of rows) { const tr = mk('tr'); for (const c of r) tr.append(inline(c, from, mk('td', { style: TD }))); t.append(tr); }
      root.append(mk('div', { style: 'overflow-x:auto' }, t)); continue;
    }
    if (/^\s*>/.test(l)) { const buf = []; while (i < L.length && /^\s*>/.test(L[i])) buf.push(L[i++].replace(/^\s*>\s?/, '')); root.append(mk('div', { style: 'border-left:3px solid #3a3d42;padding:2px 10px;margin:8px 0;color:#c8ccd0' }, markdown(buf.join('\n'), from))); continue; }
    if (/^\s*([-*+]|\d+[.)])\s+/.test(l)) {
      const ol = /^\s*\d/.test(l), ul = mk(ol ? 'ol' : 'ul', { style: 'margin:6px 0;padding-left:22px' });
      while (i < L.length && /^\s*([-*+]|\d+[.)])\s+/.test(L[i])) {
        const ind = L[i].match(/^\s*/)[0].length;
        const li = mk('li', { style: ind >= 2 ? `margin-left:${Math.min(ind, 12) * 6}px` : '' }), no = /^\s*(\d+)/.exec(L[i]);
        if (ol && no) li.value = +no[1]; else if (ol) li.style.listStyleType = 'disc';                      // keep the numbers as written; a bullet nested under one stays a bullet
        inline(L[i].replace(/^\s*([-*+]|\d+[.)])\s+/, ''), from, li); i++;
        while (i < L.length && L[i].trim() && !/^\s*([-*+]|\d+[.)])\s+/.test(L[i]) && /^\s{2,}/.test(L[i])) { li.append(' '); inline(L[i++].trim(), from, li); }
        ul.append(li);
      }
      root.append(ul); continue;
    }
    const buf = [l]; i++;
    while (i < L.length && L[i].trim() && !/^(\s*(```|~~~|#{1,6}\s|>|([-*+]|\d+[.)])\s)|\s*([-*_])\4{2,}\s*$)/.test(L[i]) && !(L[i].includes('|') && isSep(L[i + 1]))) buf.push(L[i++]);
    root.append(inline(buf.join(' '), from, mk('p', { style: 'margin:6px 0' })));
  }
  return root;
}

// ---- csv / tsv
function parseCsv(text, sep) {
  const rows = []; let row = [], cur = '', q = false;
  for (let i = 0; i < text.length && rows.length < 501; i++) {
    const c = text[i];
    if (q) { if (c === '"') { if (text[i + 1] === '"') { cur += '"'; i++; } else q = false; } else cur += c; }
    else if (c === '"') q = true;
    else if (c === sep) { row.push(cur); cur = ''; }
    else if (c === '\n') { row.push(cur.replace(/\r$/, '')); rows.push(row); row = []; cur = ''; }
    else cur += c;
  }
  if (cur || row.length) { row.push(cur); rows.push(row); }
  return rows;
}
function table(cols, rows, types) {
  const TD = 'border:1px solid #2a2c30;padding:2px 7px;font-size:12px;white-space:nowrap';
  const t = mk('table', { style: 'border-collapse:collapse;margin:8px 0' }), h = mk('tr');
  cols.forEach((c, k) => h.append(mk('th', { textContent: c, title: types ? types[k] : '', style: `${TD};text-align:left;background:#1b1d20;position:sticky;top:0` })));
  t.append(h);
  for (const r of rows) { const tr = mk('tr'); for (const v of r) tr.append(mk('td', { textContent: v == null ? '' : String(v), style: TD })); t.append(tr); }
  return mk('div', { style: 'overflow:auto;max-height:75vh' }, t);
}

export async function show(env, path) {
  const m = env.main; m.textContent = '';
  const head = mk('div', { style: 'display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;margin-bottom:8px' });
  const back = mk('button', { className: 'p', textContent: '← back', onclick: () => history.back() });
  const crumbs = mk('span', { style: 'font-family:monospace;font-size:13px' });
  const parts = path.replace(/\/+$/, '').split('/');
  parts.forEach((p, k) => { if (k) crumbs.append(' / '); const sub = parts.slice(0, k + 1).join('/'); crumbs.append(k === parts.length - 1 ? mk('b', { textContent: p }) : mk('a', { href: linkFor(sub), textContent: p })); });
  head.append(back, crumbs); m.append(head);
  let d;
  try {
    const r = await fetch(`/api/file?path=${encodeURIComponent(path)}`);
    d = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
    if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
  } catch (e) { m.append(mk('div', { className: 'err', textContent: `cannot open ${path}: ${e.message}` })); return; }
  const meta = mk('span', { className: 'dim small', textContent: d.size != null ? `${human(d.size)}${d.n_rows != null ? `  ·  ${d.n_rows.toLocaleString()} rows` : ''}` : '' });
  head.append(meta);
  if (d.type === 'dir') {
    m.append(mk('div', { className: 'dim small', textContent: `${d.n_entries} item${d.n_entries === 1 ? '' : 's'}${d.n_entries > d.entries.length ? ` (first ${d.entries.length} shown)` : ''}` }));
    const box = mk('div', { style: 'margin-top:6px;font-family:monospace;font-size:13px;line-height:1.7' });
    if (d.parent) box.append(mk('div', {}, mk('a', { href: linkFor(d.parent), textContent: '..' })));
    for (const e of d.entries) box.append(mk('div', {}, mk('a', { href: linkFor(`${d.path}/${e.name}`), textContent: e.name + (e.dir ? '/' : '') }), mk('span', { className: 'dim small', textContent: e.size == null ? '' : `   ${human(e.size)}` })));
    m.append(box); return;
  }
  if (d.type === 'html') {
    head.append(mk('a', { href: d.raw, target: '_blank', rel: 'noopener', textContent: 'open the chart in its own tab' }));
    if (d.needs_network) m.append(mk('div', { className: 'err', textContent: 'This older chart loads its plotting library from the internet, so it stays blank while the Terminal is offline. The numbers behind it are in the report and the .json files in the same phase folder.' }));
    m.append(mk('iframe', { src: d.raw, sandbox: 'allow-scripts', style: 'width:100%;height:80vh;border:1px solid #2a2c30;background:#fff' })); return;
  }
  if (d.type === 'image') { m.append(mk('img', { src: d.raw, style: 'max-width:100%;border:1px solid #2a2c30' })); return; }
  if (d.type === 'pdf') { head.append(mk('a', { href: d.raw, target: '_blank', rel: 'noopener', textContent: 'open the PDF in its own tab' })); m.append(mk('iframe', { src: d.raw, style: 'width:100%;height:80vh;border:1px solid #2a2c30' })); return; }
  if (d.type === 'table') {
    m.append(mk('div', { className: 'dim small', textContent: `first ${d.shown} of ${d.n_rows.toLocaleString()} rows, ${d.columns.length} columns (hover a heading for its type)` }), table(d.columns, d.rows, d.types)); return;
  }
  if (d.type === 'other') { m.append(mk('div', { className: 'dim', textContent: d.note || 'this file type is not shown in the Terminal' })); return; }
  if (d.truncated) m.append(mk('div', { className: 'err', textContent: 'The file is longer than the viewer shows; the first 600 KB follow.' }));
  if (d.ext === '.md') { m.append(markdown(d.text, d.path)); return; }
  if (d.ext === '.csv' || d.ext === '.tsv') {
    const rows = parseCsv(d.text, d.ext === '.tsv' ? '\t' : ',');
    m.append(mk('div', { className: 'dim small', textContent: `first ${Math.min(500, Math.max(0, rows.length - 1))} data rows` }), table(rows[0] || [], rows.slice(1, 501))); return;
  }
  let txt = d.text;
  if ((d.ext === '.json') && !d.truncated) { try { txt = JSON.stringify(JSON.parse(d.text), null, 2); } catch (e) { /* shown as it is */ } }
  m.append(mk('pre', { textContent: txt, style: 'background:#16181b;padding:10px;overflow:auto;font-size:12px;max-height:80vh;white-space:pre-wrap;word-break:break-word' }));
}
