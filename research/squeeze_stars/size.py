"""How much can each Terminal trade take? Walks the Nasdaq book (Nasdaq only, so depth is understated) at the run's own entry and exit times.  size.py TRADES.csv
Buy: take asks from the best up until the dollars are spent. Sell: hit bids from the best down until the shares are gone. Compared with the Terminal's fill at the consolidated touch."""
import sys, os, time
sys.path.insert(0, os.getcwd())
import numpy as np, pandas as pd
from concurrent.futures import ProcessPoolExecutor
from Terminal.replay_terminal import mbo_store as B
NS = (1e3, 2e3, 5e3, 1e4, 2.5e4, 5e4, 1e5); ST = None
def walk(px, sz, shares=None, dollars=None):   # average price, share of the order the book could fill
    c = np.cumsum(sz.astype(float)); usd = np.cumsum(px * sz)
    if not len(px): return np.nan, 0.
    if dollars is not None:
        if usd[-1] < dollars: return usd[-1] / c[-1], usd[-1] / dollars
        k = int(np.searchsorted(usd, dollars)); d0 = usd[k - 1] if k else 0.; q = (c[k - 1] if k else 0.) + (dollars - d0) / px[k]; return dollars / q, 1.
    if c[-1] < shares: return usd[-1] / c[-1], c[-1] / shares
    k = int(np.searchsorted(c, shares)); return ((usd[k - 1] if k else 0.) + (shares - (c[k - 1] if k else 0.)) * px[k]) / shares, 1.
def one(a):
    global ST; tk, d, te, tx, ep, xp = a
    if ST is None: ST = B.MboStore()
    r = ST.inventory().get((tk, d))
    if r is None: return [np.nan] * (4 * len(NS) + 2)
    x = B.read_mbo_csv(B.raw_file(r)); tr = B.build_track(x["action"], x["side"], np.where(x["price"] == B.UNDEF_PRICE, 0, x["price"]), x["size"], x["order_id"], x["ts_event"]); tr["t_ms"] = (tr["t_ns"] - B.session_window(d)[2]) / 1e6; ST.track = lambda *k: tr
    _, e = ST.ladder(tk, d, te, 400, None); _, s = ST.ladder(tk, d, tx, 400, None); o = []
    for n in NS:
        p, f = walk(e["apx"], e["asz"], dollars=n); sh = n * f / p if f else 0.; q, g = walk(s["bpx"], s["bsz"], shares=sh) if sh else (np.nan, 0.); o += [p, f, q, g]
    return o + [e["apx"][0] / ep * 1e4 - 1e4 if len(e["apx"]) else np.nan, s["bpx"][0] / xp * 1e4 - 1e4 if len(s["bpx"]) else np.nan]
if __name__ == "__main__":
    t = time.time(); T = pd.read_csv(sys.argv[1], keep_default_na=False); J = list(zip(T.ticker, T.date, T.entry_t, T.exit_t, T.entry_px, T.exit_px))
    with ProcessPoolExecutor(2) as ex: Z = np.array(list(ex.map(one, J)), float)
    k = np.isfinite(Z[:, 0]); print("trades", len(T), "with a Nasdaq book", int(k.sum()), "| best Nasdaq price vs the Terminal's fill, median bp: buy", round(np.nanmedian(Z[:, -2]), 1), "sell", round(np.nanmedian(Z[:, -1]), 1)); O = []; base = T.net_bp[k]
    for j, n in enumerate(NS):
        p, f, q, g = Z[k, 4 * j: 4 * j + 4].T; ok = (f >= 1) & (g >= 1); net = (q - p - .013) / p * 1e4; imp = 1e4 * (p / T.entry_px[k] - 1); imx = 1e4 * (1 - q / T.exit_px[k])
        O.append(dict(dollars=int(n), n=int(k.sum()), fills_whole=int(ok.sum()), net_all=np.nanmean(net), net_same_trades_at_touch=base.mean(), median_net=np.nanmedian(net), extra_buy_bp_med=np.nanmedian(imp), extra_buy_bp_mean=np.nanmean(imp), extra_sell_bp_med=np.nanmedian(imx), extra_sell_bp_mean=np.nanmean(imx)))
    O = pd.DataFrame(O); O.to_csv("results/squeeze_stars/terminal_size.csv", index=False); print(O.round(0).to_string()); print(round(time.time() - t), "s")
