"""moon_fade: load a moon_fade dataset with readable column names and approximate short net (bp) per horizon.
short net ~= -fwd_mid - spread (one full spread, bid in / ask out) - (2c locate + 1.3c retail fees per share) / price."""
import json, numpy as np, pandas as pd
NAMES = {"moon_fade_state.since_tau_s":"since_tau","moon_fade_state.pc_gain":"pc_gain","moon_fade_state.hi_gain":"hi_gain","moon_fade_state.dd_day":"dd_day",
 "moon_fade_state.tau_ret":"tau_ret","moon_fade_state.vwap_all":"vwap_all","agent_rth_state.rth_gap":"rth_gap","agent_rth_state.dd":"dd","agent_rth_state.vwap_dist":"vwap_dist",
 "agent_rth_state.since_hod_s":"since_hod","spread_tw{window_s=60}":"spread","ret(mid, 60)":"r60","ret(mid, 300)":"r300","ret(mid, 1800)":"r1800","tod":"tod","price":"price",
 "trades_per_min":"tpm","rz(trades_per_min, 1800)":"tpm_z","rv_ratio":"rv_ratio","agent_tape_mix.big_share":"big_share","luld_proximity.up":"luld_up","dollar_volume":"dvol"}
def load(name="moon_fade_ds_2022", locate_c=2.0):
    base = f"Terminal/replay_terminal/user/datasets/{name}/"
    m = json.load(open(base + "meta.json"))
    df = pd.read_parquet(base + "data.parquet")
    df = df.rename(columns={f["col"]: NAMES.get(f["expr"], f["expr"]) for f in m["features"]})
    df["ev"] = df.ticker + ":" + df.date.astype(str)
    df["cps"] = (locate_c + 1.3) * 100.0 / df.price            # per-share costs in bp
    for h in (900, 1800, 3600, 7200, 14400):
        df[f"s{h}"] = -df[f"fwd_mid_bp_{h}"] - df.spread.clip(upper=5000) - df.cps
    return df
def cl_ci(v, t, reps=400, seed=0):
    g = pd.DataFrame({"v": v, "t": t}).groupby("t").v; s = g.sum().values; c = g.count().values
    rng = np.random.default_rng(seed); bs = [s[i].sum() / c[i].sum() for i in (rng.choice(len(s), len(s)) for _ in range(reps))]
    return np.percentile(bs, [2.5, 97.5])
def line(d, col, label):
    d = d[d[col].notna()]
    if len(d) < 10: print(f"{label:44s} n={len(d)}"); return
    lo, hi = cl_ci(d[col].values, d.ticker.values)
    print(f"{label:44s} n={len(d):5d} tk={d.ticker.nunique():4d} {col}: mean={d[col].mean():7.1f} [{lo:6.0f},{hi:6.0f}] med={d[col].median():6.0f} win={np.mean(d[col]>0):.2f}")
