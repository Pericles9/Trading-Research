"""PLAN_orders.md: `order_rules.py`. Reads results/squeeze_live/trades_morning.csv for the entries; prints every scenario."""
import sys, os, time; sys.path.insert(0, os.getcwd()); os.environ["RT_INDICATOR_SELFTEST"] = os.environ["RT_STRATEGY_SELFTEST"] = "0"; t0 = time.time()
import numpy as np, pandas as pd
from Terminal.replay_terminal.backtest.engine import Market, Settings, fees_per_share
from Terminal.replay_terminal.plotting.load import Loader
ST = Settings.from_dict({"session": "rth", "step_s": 60, "fees": "retail"}); L = Loader(True); T = pd.read_csv("results/squeeze_live/trades_morning.csv", keep_default_na=False); M = 60_000.; LAT = 500.; rng = np.random.default_rng(1)
class Day:
    def __init__(s, r):
        src, cx = L.source(r.ticker, r.date, 1); s.mk = mk = Market(src.feed(None, 0., None, cx), src.halts); s.e = float(r.entry_t); s.net0 = float(r.net_bp); f = mk.fill(s.e, "buy", ST, True); s.px, s.te = f["price"], f["t"]; k = (mk.qt > s.te) & (mk.qt < 725 * M); s.q, s.b = mk.qt[k], mk.bid[k]; s.pk = np.maximum(s.px, np.maximum.accumulate(s.b))
def sell(d, trig, late=0.):
    f = d.mk.fill(trig + LAT + late, "sell", ST, False); return f["price"] if f and "price" in f else np.nan
def net(d, out, px=None, sh=None):
    px = d.px if px is None else px; n = int(2000 // px) if sh is None else sh; return ((out - px) - fees_per_share(ST, out, n, True, 0.)) / px * 1e4
def trigger(d, every=0., flat=715 * M, lost=None, broker=False, own=True):
    """When the exit order leaves. `every` = how often the stop is looked at (0 = each quote); `lost` = (from, to) without data; `broker` = a resting stop raised once a minute."""
    q, b, c = d.q, d.b, [flat if not lost or not lost[0] <= flat < lost[1] else lost[1]]; see = np.ones(len(q), bool) if not lost else (q < lost[0]) | (q >= lost[1]); pk = np.maximum(d.px, np.maximum.accumulate(np.where(see, b, 0.)))
    if own and every == 0: h = np.flatnonzero(see & (b <= .75 * pk)); c += [q[h[0]]] if len(h) else []
    if own and every > 0: g = np.arange(d.te + every, flat, every); j = np.searchsorted(q, g, "right") - 1; k = j >= 0; g, j = g[k], j[k]; h = np.flatnonzero(b[j] <= .75 * pk[j]); c += [g[h[0]]] if len(h) else []
    if broker: j = np.searchsorted(q, np.floor(q / M) * M, "left") - 1; lv = .75 * np.where(j >= 0, pk[np.maximum(j, 0)], d.px); h = np.flatnonzero(b <= lv); c += [q[h[0]] - LAT] if len(h) else []   # it already rests at the exchange: no delay to send
    return min(c)
D = [Day(r) for r in T.itertuples()]; base = np.array([net(d, sell(d, trigger(d))) for d in D]); print("trades", len(D), "| base", round(np.mean(base)), "| largest difference to the saved trades, bp", round(np.abs(base - [d.net0 for d in D]).max(), 1), "| loaded in", round(time.time() - t0), "s"); tk = T.ticker.values
def line(nm, v, note=""):
    v = np.asarray(v, float); x = v - base; ok = np.isfinite(x); g = pd.DataFrame(dict(t=tk[ok], x=x[ok])).groupby("t").x.agg(["sum", "size"]).values; s = g[np.random.default_rng(2).integers(0, len(g), (5000, len(g)))].sum(1); lo, hi = np.percentile(s[:, 0] / s[:, 1], [2.5, 97.5])
    return dict(scenario=nm, n=int(ok.sum()), mean=v[ok].mean(), change=x[ok].mean(), lo=lo, hi=hi, changed=int((np.abs(x[ok]) > 1).sum()), worst_change=x[ok].min(), best_change=x[ok].max(), note=note)
O = [line("base: every quote", base)]
for s in (1, 5, 60): O.append(line(f"1. stop looked at every {s} s", [net(d, sell(d, trigger(d, s * 1000.))) for d in D]))
for s in (5, 30, 60): O.append(line(f"2. exit order {s} s late", [net(d, sell(d, trigger(d), s * 1000.)) for d in D]))
for m in (1, 5, 15):
    for bk in (False, True):
        R = np.full((len(D), 200), np.nan)
        for i, d in enumerate(D):
            r = np.random.default_rng([3, m, i]); x = trigger(d)
            for k, a in enumerate(r.uniform(d.te, x, 200)): R[i, k] = net(d, sell(d, trigger(d, lost=(a, a + m * M), broker=bk)))
        z = R - base[:, None]; O.append(line(f"3. data lost {m} min, " + ("stop at the broker" if bk else "nothing at the broker"), np.nanmean(R, 1), f"exit differs in {100 * np.nanmean(np.abs(z) > 1):.1f}% of draws; worst draw {np.nanmin(z):.0f}"))
O.append(line("4. only the broker's stop, raised each minute", [net(d, sell(d, trigger(d, own=False, broker=True))) for d in D]))
v5, miss, v6, fr = [], 0, [], []
for i, d in enumerate(D):
    mk = d.mk; j = np.searchsorted(mk.qt, d.e - LAT, "right") - 1; cap = mk.ask[j] * 1.01; k = np.flatnonzero((mk.qt >= d.te) & (mk.qt <= d.te + 5000.) & (mk.ask <= cap)); p = d.px if d.px <= cap else mk.ask[k[0]] if len(k) else np.nan; miss += np.isnan(p); v5.append(net(d, sell(d, trigger(d)), p) if p == p else 0.)
    j0 = np.searchsorted(mk.qt, d.te, "right") - 1; want = left = int(2000 // d.px); cost = 0.; last = None
    for j in range(j0, np.searchsorted(mk.qt, d.te + 5000., "right")):
        key = (mk.ask[j], mk.asz[j]); n = 0 if key == last else int(min(left, mk.asz[j])); last = key; cost += n * mk.ask[j]; left -= n
        if not left: break
    got = want - left; fr.append(got / want); v6.append(net(d, sell(d, trigger(d)), cost / got, got) if got else 0.)
O.append(line("5. limit at the ask + 1%, 5 s", v5, f"{miss} not filled (counted as 0)")); O.append(line("6. only the shares shown, 5 s", v6, f"filled {100 * np.mean(fr):.0f}% of the shares; complete in {int(np.sum(np.array(fr) >= 1))}; mean weighted by shares filled {np.average(v6, weights=fr):.0f}"))
for t in (710, 718): O.append(line(f"7. out at 15:{t - 660}", [net(d, sell(d, trigger(d, flat=t * M))) for d in D]))
h = [(r.ticker, r.date) for r, d in zip(T.itertuples(), D) if d.mk.halt_end_at(715 * M) is not None and trigger(d) == 715 * M]; c = [(r.ticker, r.date) for r, d in zip(T.itertuples(), D) if ((d.mk.hs > d.te) & (d.mk.hs < 720 * M) & (d.mk.he >= 719.9 * M)).any()]; held = sum(d.mk.spans_halt(d.te, trigger(d)) for d in D)
o = pd.DataFrame(O); pd.set_option("display.width", 260); pd.set_option("display.max_colwidth", 90); print(o.to_string(float_format=lambda x: f"{x:.0f}")); print("\nheld through a halt:", held, "| in a halt at 15:55 while holding:", h, "| a halt after entry that ran to the close:", c); print(round(time.time() - t0), "s")
