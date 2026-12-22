"""moon_md screen 2 (DISCOVERY 2020-2022 ONLY): corporate-action flag (any consecutive-session ratio T-1..T+3 of closes/opens with |log| >= ln 1.8), then the gap-up fade and strong-closer families, with stops."""
import numpy as np, pandas as pd, pathlib
D = pathlib.Path(__file__).resolve().parent
df = pd.read_parquet(D / "screen_events.parquet"); df["d"] = pd.to_datetime(df.d)
df = df[(df.d >= "2020-01-01") & (df.d <= "2022-12-31")].copy()
L = np.log(1.8)
pairs = [("m1_close", "0_open"), ("0_close", "1_open"), ("1_close", "2_open"), ("2_close", "3_open")]
df["ca_flag"] = np.zeros(len(df), bool)
for a, b in pairs:
    r = np.abs(np.log(df[b] / df[a]))
    df["ca_flag"] |= (r >= L).fillna(False).values
print("flagged", df.ca_flag.sum(), "of", len(df))
sp = df.spread_close_bp.fillna(df.spread_close_bp.median()).clip(lower=5)

def ci(net, tick, reps=1000):
    x = pd.Series(net.values, index=tick.values); g = x.groupby(level=0); s, n = g.sum().values, g.count().values
    rng = np.random.default_rng(0); k = len(s)
    return np.quantile([s[i].sum() / n[i].sum() for i in (rng.integers(0, k, k) for _ in range(reps))], [.025, .975])

def rep(name, ent, ex, m, nights, stop=None, his=()):
    """short: entry ent, exit ex; optional stop (bp) checked against the RTH highs `his` of the held sessions in order (fill at max(stop level, that session's open) - a gap through the stop pays the open)."""
    m = m & np.isfinite(ent) & np.isfinite(ex)
    e, x = ent[m].values, ex[m].values.copy()
    if stop:
        lvl = e * (1 + stop / 1e4); hit = np.zeros(m.sum(), bool)
        for o, h in his:
            oo, hh = o[m].values, h[m].values
            newly = ~hit & (hh >= lvl)
            x[newly] = np.maximum(lvl[newly], np.nan_to_num(oo[newly], nan=0))
            hit |= newly
    g = (1 - x / e) * 1e4
    cost = sp[m].values + (2 * 0.0065 + 0.02) / e * 1e4 + nights * 1.0 * 1.4 / 365 * 1e4
    net = pd.Series(g - cost)
    lo, hi = ci(net, df.loc[m, "ticker"])
    print(f"{name:72s} n={m.sum():5d} tk={df.loc[m,'ticker'].nunique():4d} net mean {net.mean():6.0f} [{lo:6.0f},{hi:6.0f}] med {net.median():6.0f} win {np.mean(net>0):.2f} min {net.min():7.0f}")

ok = ~df.ca_flag
e0 = df["0_p1555"]; o1 = df["1_open"]
H1 = [(df["1_open"], df["1_hi"])]; H12 = H1 + [(df["2_open"], df["2_hi"])]; H123 = H12 + [(df["3_open"], df["3_hi"])]
for flag, mm in (("all", np.ones(len(df), bool)), ("no-CA", ok.values)):
    print("=====", flag)
    rep("short T0 15:55 -> T+1 close", e0, df["1_close"], mm, 1)
    rep("short T0 15:55 -> T+3 close", e0, df["3_close"], mm, 3)
    rep("short T+1 open -> T+1 close", o1, df["1_close"], mm, 0)
    rep("short T+1 open -> T+3 close", o1, df["3_close"], mm, 2)
gap = df["1_open"] / df["0_close"] - 1
gain = df["0_close"] / df["m1_close"] - 1
print("===== gap-up fade at T+1 open (no-CA)")
for g0 in (0.05, 0.10, 0.15, 0.25, 0.40):
    m = (ok & (gap >= g0)).values
    rep(f"short T+1 open, gap>={g0} -> T+1 close", o1, df["1_close"], m, 0)
    rep(f"short T+1 open, gap>={g0} -> T+1 10:30", o1, df["1_p1030"], m, 0)
    rep(f"short T+1 open, gap>={g0} -> T+2 close", o1, df["2_close"], m, 1)
    rep(f"short T+1 open, gap>={g0} -> T+1 close, stop 2000", o1, df["1_close"], m, 0, 2000, [(df["1_open"]*np.nan, df["1_hi"])])
print("===== strong closer overnight (no-CA)")
for g0 in (0.3, 0.5, 1.0, 2.0):
    m = (ok & (gain >= g0)).values
    rep(f"short T0 15:55, gain>={g0} -> T+1 open", e0, df["1_open"], m, 1)
    rep(f"short T0 15:55, gain>={g0} -> T+1 close", e0, df["1_close"], m, 1)
    rep(f"short T0 15:55, gain>={g0} -> T+3 close", e0, df["3_close"], m, 3)
    rep(f"short T0 15:55, gain>={g0} -> T+1 close stop 3000", e0, df["1_close"], m, 1, 3000, H1)
print("===== by year, T+1 gap>=0.15 fade to close, no-CA")
for y in (2020, 2021, 2022):
    m = (ok & (gap >= 0.15) & (df.d.dt.year == y)).values
    rep(f"{y} short T+1 open gap>=0.15 -> T+1 close", o1, df["1_close"], m, 0)
    m = (ok & (gain >= 0.5) & (df.d.dt.year == y)).values
    rep(f"{y} short T0 15:55 gain>=0.5 -> T+1 close", e0, df["1_close"], m, 1)
