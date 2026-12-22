"""Minute-path simulator for the moon_rx screen (hypothesis screen only; engine runs are the evidence).
Entry at the last price of minute tau+delay (+ half spread against us). Exits checked on minute high/low
(stop fills at the stop level + half spread, i.e. no gap modelling beyond the minute), trail on minute extremes,
time exit at last price of minute min(entry+hold, flat). Costs: half spread each side (minute tw spread),
retail fees ~ $0.013/share round trip, locate cents/share for shorts."""
import numpy as np, pandas as pd

P = np.load("research/moonshot/moon_rx/paths.npz")
HI, LO, LP, SP = P["HI"], P["LO"], P["LP"], P["SP"]

def load(years=None):
    df = pd.read_parquet("research/moonshot/moon_rx/screen.parquet")
    df["d"] = pd.to_datetime(df.d); df["row"] = np.arange(len(df))
    df = df.sort_values(["d", "tau_min"])
    df["n_crossed_before"] = df.groupby("d").cumcount()
    df["n_day"] = df.groupby("d").ticker.transform("count")  # hindsight count (diagnostic only)
    # prior events per ticker (count of earlier in-scope events, all years <2025)
    df = df.sort_values(["ticker", "d"])
    df["n_prior"] = df.groupby("ticker").cumcount()
    df["days_since_prior"] = df.groupby("ticker").d.diff().dt.days
    df["gap"] = df.open_px / df.pc - 1
    df["year"] = df.d.dt.year
    df = df.sort_values("row")
    if years is not None:
        df = df[df.year.isin(years)]
    return df

def sim(df, side="short", delay=5, stop=None, target=None, trail=None, hold=None, flat=715,
        locate_c=2.0, fee_ps=0.013, entry_min=None, max_entry=700):
    out = np.full(len(df), np.nan); mfe = out.copy(); mae = out.copy(); reason = np.empty(len(df), object)
    sgn = -1 if side == "short" else 1
    for k, (r, tau) in enumerate(zip(df.row.values, df.tau_min.values)):
        e = int(tau + delay) if entry_min is None else int(entry_min[k])
        if e < 330 or e > max_entry:
            continue
        ep = LP[r, e]
        if not ep > 0:
            continue
        sp_e = SP[r, e] if np.isfinite(SP[r, e]) else 200.0
        end = flat if hold is None else min(flat, e + hold)
        best = ep; worst = ep; xp = None; why = "time"
        for m in range(e + 1, end + 1):
            h, l = HI[r, m], LO[r, m]
            if not np.isfinite(h):
                continue
            if side == "short":
                adv, fav = h, l
                if stop is not None and adv >= ep * (1 + stop):
                    xp = ep * (1 + stop); why = "stop"; break
                if trail is not None and adv >= best * (1 + trail):
                    xp = best * (1 + trail); why = "trail"; break
                if target is not None and fav <= ep * (1 - target):
                    xp = ep * (1 - target); why = "target"; break
                best = min(best, fav); worst = max(worst, adv)
            else:
                adv, fav = l, h
                if stop is not None and adv <= ep * (1 - stop):
                    xp = ep * (1 - stop); why = "stop"; break
                if trail is not None and adv <= best * (1 - trail):
                    xp = best * (1 - trail); why = "trail"; break
                if target is not None and fav >= ep * (1 + target):
                    xp = ep * (1 + target); why = "target"; break
                best = max(best, fav); worst = min(worst, adv)
        if xp is None:
            xp = LP[r, end]; m = end
        sp_x = SP[r, min(m, 959)] if np.isfinite(SP[r, min(m, 959)]) else sp_e
        gross = sgn * (xp / ep - 1)
        cost = (min(sp_e, 3000) + min(sp_x, 3000)) / 2e4 + fee_ps / ep + (locate_c / 100 / ep if side == "short" else 0)
        out[k] = gross - cost
        mfe[k] = sgn * (best / ep - 1); mae[k] = sgn * (worst / ep - 1); reason[k] = why
    return pd.DataFrame({"net": out, "mfe": mfe, "mae": mae, "why": reason}, index=df.index)

def clus(x, t, reps=400, seed=0):
    m = pd.DataFrame({"x": x, "t": t}).dropna()
    if m.t.nunique() < 5: return np.nan, np.nan
    g = m.groupby("t").x.agg(["sum", "count"]); s, c = g["sum"].values, g["count"].values; k = len(g)
    rng = np.random.default_rng(seed)
    bs = [(s[i].sum() / c[i].sum()) for i in (rng.integers(0, k, k) for _ in range(reps))]
    return tuple(np.percentile(bs, [2.5, 97.5]))

def report(df, res, label):
    x = res.net; ok = x.notna()
    lo, hi = clus(x[ok].values, df.ticker[ok].values)
    return dict(label=label, n=int(ok.sum()), tick=df.ticker[ok].nunique(), mean_bp=round(1e4 * x.mean(), 1),
                med_bp=round(1e4 * x.median(), 1), lo=round(1e4 * lo, 1), hi=round(1e4 * hi, 1), win=round((x[ok] > 0).mean(), 3))
