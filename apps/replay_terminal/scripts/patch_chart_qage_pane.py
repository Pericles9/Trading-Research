"""One-off patch (kept as history): quote-age indicator LINE pane in chart.js, same family as the spread pane."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
p = root / "static" / "engine" / "chart.js"
s = p.read_text(encoding="utf-8")


def rep(old, new, count=1):
    global s
    n = s.count(old)
    assert n == count, f"expected {count}, found {n}: {old[:70]!r}"
    s = s.replace(old, new)


rep("spread: false, spreadUnit: 'bps',", "spread: false, qageLine: false, spreadUnit: 'bps',")

# layout: a third optional pane under the spread pane
a = s.index("  _layout() {")
b = s.index("  _pw() {")
s = s[:a] + '''  _layout() {
    const w = this._w, h = this._h, usable = h - AXIS_B;
    const volH = this.cfg.volume ? Math.round(usable * 0.2) : 0, sprH = this.cfg.spread ? Math.round(usable * 0.14) : 0;
    const ageH = this.cfg.qageLine ? Math.round(usable * 0.14) : 0;
    const gaps = 6 * ((volH ? 1 : 0) + (sprH ? 1 : 0) + (ageH ? 1 : 0));
    const ph = Math.max(10, usable - volH - sprH - ageH - gaps);
    const L = { pw: Math.max(10, w - AXIS_R), ph, vh: volH, sh: sprH, ah: ageH, W: w, H: h };
    L.vy = ph + (volH ? 6 : 0); L.sy = L.vy + volH + (sprH ? 6 : 0); L.ay = L.sy + sprH + (ageH ? 6 : 0);
    L.bottom = ageH ? L.ay + ageH : sprH ? L.sy + sprH : volH ? L.vy + volH : ph;
    this.L = L;
  }
''' + s[b:]

rep("    if (this.cfg.spread) this._drawSpread(ctx);\n", "    if (this.cfg.spread) this._drawSpread(ctx);\n    if (this.cfg.qageLine) this._drawQuoteAgePane(ctx);\n")

rep("    if (L.sh) { ctx.fillText(this._sprLabel || '', L.pw + 6, L.sy + 8); ctx.fillText(this._sprMaxLabel || '', L.pw + 6, L.sy + 22); }",
    """    if (L.sh) { ctx.fillText(this._sprLabel || '', L.pw + 6, L.sy + 8); ctx.fillText(this._sprMaxLabel || '', L.pw + 6, L.sy + 22); }
    if (L.ah) {
      ctx.fillText('quote age', L.pw + 6, L.ay + 8);
      for (const tk of this._ageTicks || []) if (tk.y > L.ay + 14 && tk.y < L.ay + L.ah - 3) ctx.fillText(tk.label, L.pw + 6, tk.y);
    }""")

# quotes are needed by the spread and age panes even when the bid/ask lines are off
rep("    const list = [...this._active(), ...(this.cfg.quotes ? [this.quotes] : [])];",
    "    const needQ = this.cfg.quotes || this.cfg.spread || this.cfg.qageLine;\n    const list = [...this._active(), ...(needQ ? [this.quotes] : [])];")
rep("    if ('quotes' in patch) this._scheduleFetch(0);", "    if ('quotes' in patch || 'spread' in patch || 'qageLine' in patch) this._scheduleFetch(0);")

pane = '''  // ---- quote-age pane (optional): age of the standing quote over time, MAX per 2 px column, log scale.
  // Raw quotes: just before every quote the age equals the gap since the previous one (the sawtooth peak), and each
  // column also takes the age at its right edge, so quiet stretches keep climbing. Aggregated: the server sends a dense
  // per-bin max (empty bins included, where the age is largest). Replay: nothing past the clock is used.
  _drawQuoteAgePane(ctx) {
    const { L, theme: T, view: v } = this, sx = L.pw / (v.x1 - v.x0), CW = 2, nc = Math.ceil(L.pw / CW), qa = this.cfg.quoteAge;
    const arr = new Float64Array(nc).fill(NaN);
    const colOf = (ms) => Math.floor((ms - v.x0) * sx / CW);
    const put = (c, val) => { if (c >= 0 && c < nc && val != null && !Number.isNaN(val) && !(val <= arr[c])) arr[c] = val; };
    for (const sg of this._segments(this.quotes)) {
      const { buf, a, b } = sg, A = buf.a, h = buf.hdr; if (h.n === 0) continue;
      if (h.mode === 'raw') {
        const tt = A.t, n = tt.length, i0 = lowerBound(tt, a), i1 = lowerBound(tt, b + 1e-9);
        for (let k = Math.max(i0, 1); k < i1; k++) put(colOf(tt[k]), tt[k] - tt[k - 1]);
        let j = i0 - 1;
        const c0 = Math.max(0, colOf(a)), c1 = Math.min(nc - 1, colOf(b));
        for (let c = c0; c <= c1; c++) {
          const tEnd = Math.min(v.x0 + (c + 1) * CW / sx, b);
          while (j + 1 < n && tt[j + 1] <= tEnd) j++;
          if (j >= 0) put(c, tEnd - tt[j]);
        }
      } else if (A.age_max) {
        const w = h.bin_ms, b0 = h.bin0, tn = this._tainted(buf);
        for (let j = 0; j < A.age_max.length; j++) {
          const s0 = (b0 + j) * w, s1 = s0 + w; if (s1 < a || s0 > b) continue;
          if (tn && s1 > this.clockMs) continue;
          const ce = colOf(Math.min(s1, b));
          for (let c = colOf(Math.max(s0, a)); c <= ce; c++) put(c, A.age_max[j]);
        }
      }
    }
    let mx = 1; for (const x of arr) if (x > mx) mx = x;
    const topLog = Math.max(Math.log10(60000), Math.ceil(Math.log10(mx)));
    const base = L.ay + L.ah - 2, k = (L.ah - 6) / topLog, Y = (ms) => base - Math.log10(Math.max(ms, 1)) * k;
    ctx.save(); ctx.beginPath(); ctx.rect(0, L.ay, L.pw, L.ah); ctx.clip();
    const yw = Y(qa.warnS * 1000), yb = Y(qa.badS * 1000);                       // bands: fresh / aging / stale, same thresholds as the HUD
    ctx.fillStyle = 'rgba(47,191,143,0.07)'; ctx.fillRect(0, yw, L.pw, base + 2 - yw);
    ctx.fillStyle = 'rgba(224,165,38,0.07)'; ctx.fillRect(0, yb, L.pw, yw - yb);
    ctx.fillStyle = 'rgba(239,91,87,0.08)'; ctx.fillRect(0, L.ay, L.pw, Math.max(0, yb - L.ay));
    ctx.lineWidth = 1; ctx.setLineDash([3, 3]); ctx.strokeStyle = '#3a4560'; ctx.beginPath();
    for (const y of [yw, yb]) { ctx.moveTo(0, Math.round(y) + 0.5); ctx.lineTo(L.pw, Math.round(y) + 0.5); }
    ctx.stroke(); ctx.setLineDash([]);
    this._ageTicks = [[1, '1 ms'], [10, '10 ms'], [100, '100 ms'], [1000, '1 s'], [10000, '10 s'], [60000, '1 min'], [600000, '10 min']]
      .filter(([ms]) => Math.log10(ms) <= topLog + 1e-9).map(([ms, label]) => ({ y: Y(ms), label }));
    const paths = [new Path2D(), new Path2D(), new Path2D()], cls = (ms) => (ms < qa.warnS * 1000 ? 0 : ms < qa.badS * 1000 ? 1 : 2);
    const xs = (c) => c * CW + CW / 2;
    for (let c = 0; c < nc; c++) {
      const val = arr[c]; if (Number.isNaN(val)) continue;
      const prev = c > 0 ? arr[c - 1] : NaN, y = Y(val);
      if (Number.isNaN(prev)) paths[cls(val)].rect(xs(c) - 1, y - 1, 2, 2);          // an isolated column still shows
      else { const P = paths[cls(Math.max(val, prev))]; P.moveTo(xs(c - 1), Y(prev)); P.lineTo(xs(c), y); }
    }
    ctx.lineWidth = 1.2;
    [['#2fbf8f', 0], ['#e0a526', 1], ['#ef5b57', 2]].forEach(([col, i]) => { ctx.strokeStyle = col; ctx.fillStyle = col; ctx.stroke(paths[i]); ctx.fill(paths[i]); });
    ctx.restore();
  }

'''
rep("  // ---- bid/ask\n", pane + "  // ---- bid/ask\n")
p.write_text(s, encoding="utf-8")

# page: a button for it
h = root / "static" / "index.html"
t = h.read_text(encoding="utf-8")
old = '<button id="tSpread">Spread</button>'
assert t.count(old) == 1
t = t.replace(old, old + '<button id="tQAge" title="quote age over time (log scale)">Quote age</button>')
h.write_text(t, encoding="utf-8")
a = root / "static" / "app.js"
t = a.read_text(encoding="utf-8")
old = "toggle('#tSpread', 'spread');"
assert t.count(old) == 1
t = t.replace(old, old + " toggle('#tQAge', 'qageLine');")
a.write_text(t, encoding="utf-8")
print("chart quote-age pane patched")
