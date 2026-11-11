"""One-off patch (kept as history): per-bin quote age for the quote-age indicator line, in lod.quotes_view (aggregate mode)."""
from pathlib import Path

p = Path(__file__).resolve().parents[1] / "lod.py"
s = p.read_text(encoding="utf-8")

helper = '''def quote_age_bins(ts: np.ndarray, edges: np.ndarray, idx: np.ndarray, ne: np.ndarray, base: int, t1: int) -> np.ndarray:
    """Dense per-bin MAX quote age in ms over every bin in [edges[0], edges[-1]), empty bins included.

    Age at time t = t - ts[last quote <= t]. Within a bin its maximum is either just before a quote resets it (the gap
    since the previous quote, attributed to the bin that holds the new quote) or at the end of the bin (end - ts[prevailing]).
    Empty bins matter most: they are where the age is largest. `t1` (view end / replay clock) caps the last bin's end,
    so nothing after the clock enters."""
    nb = len(edges) - 1
    out = np.full(nb, np.nan)
    top = int(idx[-1])
    if top > base:
        gi = np.arange(base, top)
        gap = np.where(gi >= 1, (ts[gi] - ts[np.maximum(gi - 1, 0)]) / 1e6, np.nan)
        rel = (idx[:-1] - base)[ne]
        out[ne] = np.fmax.reduceat(gap, rel)
    bin_end = np.minimum(edges[1:], t1)
    p = np.searchsorted(ts, bin_end, "right") - 1
    end_age = np.where(p >= 0, (bin_end - ts[np.maximum(p, 0)]) / 1e6, np.nan)
    return np.fmax(out, end_age)


'''
s = s.replace("def quotes_view(", helper + "def quotes_view(", 1)
old = '''           "mid_last": (bid[last] + ask[last]) / 2,
           "n": (ends - starts)[ne].astype(np.uint32)}
    carry_q = None'''
new = '''           "mid_last": (bid[last] + ask[last]) / 2,
           "n": (ends - starts)[ne].astype(np.uint32),
           "age_max": quote_age_bins(ts, edges, idx, ne, base, t1).astype(np.float32)}      # dense: bin b0 + j
    carry_q = None'''
assert s.count(old) == 1
s = s.replace(old, new)
p.write_text(s, encoding="utf-8")
print("lod.py patched")
