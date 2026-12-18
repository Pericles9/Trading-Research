"""Build the regime-label tables for the two Nasdaq-book studies (config/regimes.json). Measurement only: labels and coverage, no outcome is read.

    PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/build_labels.py jobs [WORKERS=2]   # per event-day label caches (resumable)
    PYTHONPATH=E:/Trading Research .venv/Scripts/python.exe research/databento_mbo/regimes/build_labels.py assemble          # R6 cut points, label parquets, coverage

Only event-days dated 2020-01-01 .. 2023-12-31 are ever opened (2024 is a seen slice, 2025 is sealed: D40). Event lists are the studies' own frozen lists
(resting_orders event_list.json stage2 + stage3; level_crossings events_S1 + events_S2). Source artifacts are read-only; the Terminal's day cache is read and never written.
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import os
import sys
import time
import traceback
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("E:/Trading Research")
for _p in (str(ROOT),):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from research.databento_mbo.regimes import labels as LB  # noqa: E402

RES = ROOT / "results" / "databento_mbo" / "regimes"
ART = RES / "artifacts"
CACHE = ART / f"cache_v{LB.LABEL_VERSION}"
RO_LIST = ROOT / "results/databento_mbo/resting_orders/artifacts/event_list.json"
RO_NPZ = ROOT / "Terminal/replay_terminal/cache/mbo_orders"
LC_ART = ROOT / "results/databento_mbo/level_crossings/artifacts"
LC_ROWS = LC_ART / "event_rows"
LC_VERSION = 5
RO_VERSION = 2
RANKED = ROOT / "results/databento_mbo/artifacts/sample_ranked_351c968555.parquet"
TAU = ROOT / "results/attention_excursion/b1/artifacts/t2_tau.parquet"
CATALOG = ROOT / "Terminal/replay_terminal/cache/events_catalog.parquet"
LAST_DATE = "2023-12-31"
DEVELOP_YEARS = (2020, 2021, 2022)


# ------------------------------------------------------------------------------------------------ event lists
def sha1_file(p, n=12):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()[:n]


def event_lists():
    """{(ticker, date): {'ro': bool, 'lc': bool}} for the studies' own frozen lists, restricted to dates <= 2023-12-31."""
    ev = {}
    el = json.load(open(RO_LIST))
    for st in ("stage2", "stage3"):
        for e in el[st]:
            ev.setdefault((e["ticker"], e["date"]), {"ro": False, "lc": False})["ro"] = True
    for sl in ("S1", "S2"):
        for e in json.load(open(LC_ART / f"events_{sl}.json")):
            ev.setdefault((e["ticker"], e["date"]), {"ro": False, "lc": False})["lc"] = True
    assert all(d <= LAST_DATE for _, d in ev), "a date after 2023 entered the event list"
    return ev


def static_tables():
    s = pd.read_parquet(RANKED)
    s["date"] = s["date"].astype(str).str[:10]
    d = s[s.duplicated(["ticker", "date"], keep=False)]
    chk = d.groupby(["ticker", "date"])[["mom_b", "venue", "first_seen"]].nunique().max().max() if len(d) else 0
    s = s.drop_duplicates(["ticker", "date"], keep="first")[["ticker", "date", "mom_b", "venue", "first_seen"]]
    t = pd.read_parquet(TAU, columns=["ticker", "event_date_canonical", "tau_ns", "tau_available", "tau_reason"]).rename(columns={"event_date_canonical": "date"})
    t = t[t.tau_available.astype(bool) & t.tau_ns.notna()]
    c = pd.read_parquet(CATALOG, columns=["ticker", "event_date_canonical", "flag_eth_dominant_t0"]).rename(columns={"event_date_canonical": "date"}).drop_duplicates(["ticker", "date"])
    return s, t[["ticker", "date", "tau_ns"]], c, int(chk)


# ------------------------------------------------------------------------------------------------ worker
_G = {}


def _init():
    from Terminal.replay_terminal.day_store import DayStore
    from Terminal.replay_terminal.meta import Catalog
    s, t, c, _ = static_tables()
    _G["tau"] = {(r.ticker, r.date): int(r.tau_ns) for r in t.itertuples()}
    _G["ds"] = DayStore(max_days=1, use_disk_cache=False)
    _G["cat"] = Catalog().df


def _load_day(ticker, date):
    ds = _G["ds"]
    day = ds._try_cache(ticker, date)           # read-only use of the Terminal's day cache; never written (use_disk_cache is False)
    return day if day is not None else ds._load_source(ticker, date)


def _atomic_parquet(df, path):
    tmp = Path(str(path) + f".{os.getpid()}.tmp")
    df.to_parquet(tmp)
    os.replace(tmp, path)


def work(job):
    ticker, date, flags = job
    t0 = time.time()
    out = {"ticker": ticker, "date": date, "ok": True}
    try:
        if date > LAST_DATE:
            raise PermissionError("2024 / 2025 are not read in the regime swarm")
        ro_f, lc_f, cx_f = CACHE / f"ro_{ticker}_{date}.parquet", CACHE / f"lc_{ticker}_{date}.parquet", CACHE / f"ctx_{ticker}_{date}.npz"
        need_ro = flags["ro"] and not ro_f.exists()
        need_lc = flags["lc"] and not lc_f.exists()
        if not (need_ro or need_lc or not cx_f.exists()):
            out["skipped"] = True
            out["s"] = 0.0
            return out
        # source artifacts first (a missing one is recorded, not fatal)
        ro_src = RO_NPZ / f"{ticker}_{date}.v{RO_VERSION}.npz"
        lc_src = LC_ROWS / f"{ticker}_{date}_v{LC_VERSION}.parquet"
        if need_ro and not ro_src.exists():
            out["ro_missing"] = True
            need_ro = False
        if need_lc and not lc_src.exists():
            out["lc_missing"] = True
            need_lc = False
        if not (need_ro or need_lc) and cx_f.exists():
            out["s"] = round(time.time() - t0, 1)
            return out
        from Terminal.replay_terminal import halts as HLT
        from Terminal.replay_terminal.indicators import _market as MK
        from Terminal.replay_terminal.meta import rth_bounds
        day = _load_day(ticker, date)
        q = day.quotes.cols if day.quotes.n else {"ts": np.zeros(0, np.int64), "bid": np.zeros(0), "ask": np.zeros(0)}
        tr = day.trades.cols if day.trades.n else {"ts": np.zeros(0, np.int64), "price": np.zeros(0), "size": np.zeros(0)}
        hs = HLT.detect(day.trades.cols, day.quotes.cols if day.quotes.n else None, rth_bounds(date), end_ns=day.t2000) if day.trades.n >= 2 else []
        ex = np.array([[h.start_ns, h.end_ns, h.known_ns] for h in hs if h.excluded], dtype=np.int64).reshape(-1, 3)
        mem = MK.members(date, _G["cat"])
        mem = [m for m in mem if np.isfinite(m["join_ms"])]
        ctx = LB.DayCtx(ticker, date, day.t0400, q["ts"], q["bid"], q["ask"], tr["ts"], tr["price"], tr["size"], ex, _G["tau"].get((ticker, date)),
                        [m["join_ms"] for m in mem], [m["ticker"] for m in mem])
        out.update(n_quotes=int(day.quotes.n), n_trades=int(day.trades.n), n_halts_excl=int(len(ex)), n_halts_all=len(hs), has_quotes=ctx.has_quotes, n_members=len(mem))
        if need_ro:
            z = np.load(ro_src, allow_pickle=False)
            from research.databento_mbo.resting_orders import replay as RP
            S = pd.DataFrame(z["S"], columns=RP.S_COLS)
            assert abs(float(z["meta"][0]) - day.t0400) <= 1024, "t04 mismatch between the study cache and the day store"
            u = S["u"].to_numpy()
            t_ns = day.t0400 + np.round(u * 1e9).astype(np.int64)
            L = ctx.labels(t_ns, S["mid"].to_numpy(), clock_ns=t_ns)
            sg, ss = L["sigma_bp"].to_numpy(), S["sigma_bp"].to_numpy()
            both = np.isfinite(sg) & np.isfinite(ss)
            out["sigma_match"] = {"n_both": int(both.sum()), "n_study_only": int((~np.isfinite(sg) & np.isfinite(ss)).sum()), "n_mine_only": int((np.isfinite(sg) & ~np.isfinite(ss)).sum()),
                                  "max_abs_diff": float(np.abs(sg[both] - ss[both]).max()) if both.any() else 0.0}
            snap_i = z["R"][:, RP.R_COLS.index("snap")].astype(np.int64)
            L.insert(0, "snap", np.arange(len(S), dtype=np.int64))
            L.insert(0, "date", date)
            L.insert(0, "ticker", ticker)
            L["u"] = u
            L["mid_u"] = S["mid"].to_numpy()
            L["n_R_rows"] = np.bincount(snap_i[(snap_i >= 0) & (snap_i < len(S))], minlength=len(S)).astype(np.int64)
            L["src_sha1"] = sha1_file(ro_src)
            _atomic_parquet(L, ro_f)
            out["ro_rows"] = int(len(L))
        if need_lc:
            try:
                d = pd.read_parquet(lc_src, columns=["ticker", "date", "g", "side", "P", "lat_s", "m_g", "m_c", "contact", "t_c"])
            except Exception:                                          # an event with no designations is stored as an empty frame without columns
                d = pd.DataFrame()
            sha = sha1_file(lc_src)
            if len(d):
                d = d.reset_index(drop=True)
                lat = d["lat_s"].to_numpy() * 1000.0
                tg = day.t0400 + np.round((d["g"].to_numpy() - lat) * 1e6).astype(np.int64)
                Lg = ctx.labels(tg, d["m_g"].to_numpy(), clock_ns=day.t0400 + np.round(d["g"].to_numpy() * 1e6).astype(np.int64))
                con = d["contact"].to_numpy().astype(bool)
                Lc = pd.DataFrame(index=range(len(d)), columns=Lg.columns, dtype=object)
                if con.any():
                    tcn = day.t0400 + np.round((d["t_c"].to_numpy()[con] - lat[con]) * 1e6).astype(np.int64)
                    clk = day.t0400 + np.round(d["t_c"].to_numpy()[con] * 1e6).astype(np.int64)
                    sub = ctx.labels(tcn, d["m_c"].to_numpy()[con], clock_ns=clk)
                    for c in sub.columns:
                        Lc.loc[con, c] = sub[c].to_numpy()
                for c in [c for c in Lc.columns if c.startswith("why_")]:
                    Lc.loc[~con, c] = "no_contact"
                for c in ("attn_n", "sigma_bp", "tw_spread_bp"):
                    Lc[c] = pd.to_numeric(Lc[c], errors="coerce")
                F = pd.concat([d[["ticker", "date", "g", "side", "P"]], Lg.add_suffix("_g"), Lc.add_suffix("_c")], axis=1)
                F.insert(2, "row", np.arange(len(d), dtype=np.int64))
                F["contact"] = con
                F["src_sha1"] = sha
            else:
                F = pd.DataFrame({"ticker": [], "date": [], "row": [], "g": [], "side": [], "P": []})
            _atomic_parquet(F, lc_f)
            out["lc_rows"] = int(len(F))
        # event-level context: the minute grid of other-name counts (R6 cut points), halts, tau
        mm = ctx.n_names(day.t0400 + np.arange(0, 720, dtype=np.int64) * 60 * LB.NS)
        tmp = CACHE / f"ctx_{ticker}_{date}.{os.getpid()}.tmp.npz"
        np.savez_compressed(tmp, attn_min=mm, halts_excl=ex, halt_tiers=np.array([h.tier for h in hs], dtype="U10"),
                            halt_dur_s=np.array([h.duration_s for h in hs]), tau_ns=np.int64(ctx.tau_ns if ctx.tau_ns is not None else -1), n_members=len(mem))
        os.replace(tmp, cx_f)
    except Exception as ex_:  # noqa: BLE001
        out.update(ok=False, err=repr(ex_), tb=traceback.format_exc()[-800:])
    out["s"] = round(time.time() - t0, 1)
    return out


def run_jobs(nw=2):
    CACHE.mkdir(parents=True, exist_ok=True)
    ev = event_lists()
    jobs = [(t, d, f) for (t, d), f in sorted(ev.items(), key=lambda kv: (kv[0][1], kv[0][0]))]
    print(f"{len(jobs)} event-days (ro {sum(f['ro'] for _, _, f in jobs)}, lc {sum(f['lc'] for _, _, f in jobs)}), {min(nw, 2)} workers", flush=True)
    ctx = mp.get_context("spawn")
    log = ART / "label_build_log.jsonl"
    with ctx.Pool(min(nw, 2), initializer=_init) as pool, open(log, "a") as lf:
        for r in pool.imap_unordered(work, jobs):
            lf.write(json.dumps({"label_version": LB.LABEL_VERSION, **r}) + "\n")
            lf.flush()
            print(r["ticker"], r["date"], "ok" if r["ok"] else r.get("err"), r["s"], "s", flush=True)


# ------------------------------------------------------------------------------------------------ assemble
def attention_cuts(ev):
    """Tercile cut points of the other-name count, pooled over the develop event-days (2020-22 of the union of both studies' lists) on a 1-minute grid 04:00-16:00."""
    vals = []
    for (t, d) in ev:
        if int(d[:4]) in DEVELOP_YEARS and (CACHE / f"ctx_{t}_{d}.npz").exists():
            vals.append(np.load(CACHE / f"ctx_{t}_{d}.npz")["attn_min"])
    v = np.concatenate(vals)
    v = v[np.isfinite(v)]
    c1, c2 = (float(np.quantile(v, q, method="inverted_cdf")) for q in (1 / 3, 2 / 3))
    return (c1, c2), {"n_points": int(v.size), "n_event_days": len(vals), "share_low": float((v <= c1).mean()), "share_mid": float(((v > c1) & (v <= c2)).mean()), "share_high": float((v > c2).mean()),
                      "min": float(v.min()), "median": float(np.median(v)), "max": float(v.max())}


def _static(df, S, C):
    """Event-level axes (R4, R5, R7, R10a, R10b), joined on (ticker, date)."""
    m = df[["ticker", "date"]].drop_duplicates().merge(S, on=["ticker", "date"], how="left").merge(C, on=["ticker", "date"], how="left")
    m["year"] = m["date"].str[:4].astype(int)
    m["slice"] = np.where(m["year"].isin(DEVELOP_YEARS), "develop", "check")
    m["r4_momentum"] = LB.r4_momentum(m["mom_b"])
    m["r5_year"] = LB.r5_year(m["date"])
    m["r7_venue"] = LB.r7_venue(m["venue"])
    m["r10a_first_seen"] = LB.r10a_first_seen(m["first_seen"])
    m["r10b_eth_dominant"] = LB.r10b_eth(m["flag_eth_dominant_t0"])
    return m[["ticker", "date", "year", "slice", "first_seen", "r4_momentum", "r5_year", "r7_venue", "r10a_first_seen", "r10b_eth_dominant"]]


def coverage(df, study, axis_cols, why_of):
    """Rows per (axis, slice, level): n rows, events, tickers, first-seen tickers; unlabeled / not-applicable rows listed with their reason."""
    recs = []
    for col in axis_cols:
        w = why_of.get(col)
        lab = df[col].astype(object)
        if w is not None and w in df:
            fill = df[w].astype(object).replace("", "unknown")
            lvl = lab.where(lab.notna(), "UNLABELED:" + fill.astype(str))
        else:
            lvl = lab.where(lab.notna(), "UNLABELED:missing_attribute")
        lvl = lvl.where(~lvl.astype(str).str.endswith(":no_contact"), "NOT_APPLICABLE:no_contact")
        for sl in ("develop", "check", "all"):
            m = np.ones(len(df), bool) if sl == "all" else (df["slice"] == sl).to_numpy()
            g = df[m].assign(_lvl=lvl[m].to_numpy())
            for lv, h in g.groupby("_lvl", sort=False):
                fs = h[h["first_seen"].astype(bool)]
                recs.append(dict(study=study, axis=col, slice=sl, level=lv, n_rows=int(len(h)), n_R_rows=int(h["n_R_rows"].sum()) if "n_R_rows" in h else None,
                                 n_events=int(h.groupby(["ticker", "date"]).ngroups), n_tickers=int(h["ticker"].nunique()), n_tickers_first_seen=int(fs["ticker"].nunique()),
                                 n_rows_first_seen=int(len(fs))))
    c = pd.DataFrame(recs)
    labeled = ~c["level"].str.startswith(("UNLABELED", "NOT_APPLICABLE"))
    dev = c[(c["slice"] == "develop")].set_index(["axis", "level"])
    thin = {}
    for (a, lv), r in dev.iterrows():
        thin[(a, lv)] = (bool(r["n_tickers"] < 20), bool(r["n_tickers_first_seen"] < 20))
    def _thin(a, lv, lab, k):
        if not lab or (a.startswith("r5_year") and lv == "2023"):        # 2023 is the check year by construction: it has no develop rows, not a thin level
            return None
        return thin.get((a, lv), (True, True))[k]
    c["thin_develop"] = pd.array([_thin(a, lv, lab, 0) for a, lv, lab in zip(c["axis"], c["level"], labeled)], dtype="boolean")
    c["thin_develop_first_seen"] = pd.array([_thin(a, lv, lab, 1) for a, lv, lab in zip(c["axis"], c["level"], labeled)], dtype="boolean")
    return c


def assemble():
    ev = event_lists()
    S, T, C, dupchk = static_tables()
    cuts, cutinfo = attention_cuts(ev)
    print("R6 cuts", cuts, cutinfo, flush=True)
    meta = {"label_version": LB.LABEL_VERSION, "attention_cuts": list(cuts), "attention_cut_info": cutinfo, "min_hist": LB.MIN_HIST, "hist_step_s": LB.HIST_STEP_S,
            "regimes_json_sha256": hashlib.sha256(open(ROOT / "config/regimes.json", "rb").read()).hexdigest(), "ranked_dup_attr_disagreements": dupchk,
            "event_list_sha256_resting_orders": json.load(open(RO_LIST)).get("sha256")}
    logs = [json.loads(x) for x in open(ART / "label_build_log.jsonl")] if (ART / "label_build_log.jsonl").exists() else []
    bad = {(r["ticker"], r["date"]): r for r in logs if not r.get("ok", True)}
    ok_after = {(r["ticker"], r["date"]) for r in logs if r.get("ok", True) and not r.get("skipped")}
    bad = {k: v for k, v in bad.items() if k not in ok_after or not (CACHE / f"ctx_{k[0]}_{k[1]}.npz").exists()}
    meta["failed_event_days"] = [{"ticker": k[0], "date": k[1], "err": v.get("err")} for k, v in bad.items()]
    meta["sigma_match_vs_study_S"] = {}
    sm = [r["sigma_match"] for r in logs if "sigma_match" in r]
    if sm:
        meta["sigma_match_vs_study_S"] = {"n_event_days": len(sm), "n_both": sum(x["n_both"] for x in sm), "n_study_only": sum(x["n_study_only"] for x in sm),
                                          "n_mine_only": sum(x["n_mine_only"] for x in sm), "max_abs_diff_bp": max(x["max_abs_diff"] for x in sm)}
    meta["source_missing"] = {"resting_orders": sorted({f"{r['ticker']}_{r['date']}" for r in logs if r.get("ro_missing")}),
                              "level_crossings": sorted({f"{r['ticker']}_{r['date']}" for r in logs if r.get("lc_missing")})}
    out_cov = []
    # ---------------- resting orders: snapshot unit
    parts = [pd.read_parquet(CACHE / f"ro_{t}_{d}.parquet") for (t, d), f in ev.items() if f["ro"] and (CACHE / f"ro_{t}_{d}.parquet").exists()]
    R = pd.concat(parts, ignore_index=True)
    R = R.merge(_static(R, S, C), on=["ticker", "date"], how="left")
    R["r6_attention"] = LB.r6_attention(R["attn_n"], cuts)
    why = {"r1_phase": "why_r1", "r2_since_tau": "why_r2", "r3_price": "why_r3", "r8a_spread": "why_r8a", "r8b_vol": "why_r8b"}
    ax_ro = ["r1_phase", "r2_since_tau", "r3_price", "r4_momentum", "r5_year", "r6_attention", "r7_venue", "r8a_spread", "r8b_vol", "r9_halt", "r9_halt_dayflag", "r10a_first_seen", "r10b_eth_dominant"]
    R["why_r6"] = np.where(R["attn_n"].notna(), "", "no_panel")
    why["r6_attention"] = "why_r6"
    out_cov.append(coverage(R, "resting_orders_snapshot", ax_ro, why))
    keep = ["ticker", "date", "snap", "u", "slice", "year", "first_seen", "n_R_rows"] + ax_ro + ["attn_n", "sigma_bp", "tw_spread_bp", "mid_u", "src_sha1"]
    R["first_seen"] = R["first_seen"].astype(bool)
    R[keep].to_parquet(ART / "labels_resting_orders_snapshot.parquet")
    meta["resting_orders_snapshot"] = {"rows": int(len(R)), "events": int(R.groupby(["ticker", "date"]).ngroups), "keys": ["ticker", "date", "snap"]}
    # ---------------- level crossings: row unit (designation labels _g, contact labels _c)
    parts = [pd.read_parquet(CACHE / f"lc_{t}_{d}.parquet") for (t, d), f in ev.items() if f["lc"] and (CACHE / f"lc_{t}_{d}.parquet").exists()]
    parts = [p for p in parts if len(p)]
    L = pd.concat(parts, ignore_index=True)
    st = _static(L, S, C)
    L = L.merge(st, on=["ticker", "date"], how="left")
    for sfx in ("_g", "_c"):
        L["r6_attention" + sfx] = LB.r6_attention(pd.to_numeric(L["attn_n" + sfx], errors="coerce"), cuts)
        L["why_r6" + sfx] = np.where(pd.to_numeric(L["attn_n" + sfx], errors="coerce").notna(), "", np.where(L["contact"] | (sfx == "_g"), "no_panel", "no_contact"))
    tvar = ["r1_phase", "r2_since_tau", "r3_price", "r6_attention", "r8a_spread", "r8b_vol", "r9_halt", "r9_halt_dayflag"]
    axes_lc = {}
    why_lc = {}
    for sfx in ("_g", "_c"):
        for a in tvar:
            axes_lc[a + sfx] = a + sfx
        why_lc.update({"r1_phase" + sfx: "why_r1" + sfx, "r2_since_tau" + sfx: "why_r2" + sfx, "r3_price" + sfx: "why_r3" + sfx, "r6_attention" + sfx: "why_r6" + sfx,
                       "r8a_spread" + sfx: "why_r8a" + sfx, "r8b_vol" + sfx: "why_r8b" + sfx})
    for a in ("r9_halt", "r9_halt_dayflag"):                              # no why column: the halt code is defined everywhere it applies; contact-less rows get NaN
        for sfx in ("_c",):
            why_lc[a + sfx] = "why_r1" + sfx
    stat = ["r4_momentum", "r5_year", "r7_venue", "r10a_first_seen", "r10b_eth_dominant"]
    L["first_seen"] = L["first_seen"].astype(bool)
    out_cov.append(coverage(L, "level_crossings_row", list(axes_lc) + stat, why_lc))
    keep = ["ticker", "date", "row", "g", "side", "P", "slice", "year", "first_seen", "contact"] + stat + [c + s for s in ("_g", "_c") for c in tvar] + \
           [c + s for s in ("_g", "_c") for c in ("attn_n", "sigma_bp", "tw_spread_bp")] + ["src_sha1"]
    L[keep].to_parquet(ART / "labels_level_crossings_row.parquet")
    meta["level_crossings_row"] = {"rows": int(len(L)), "events": int(L.groupby(["ticker", "date"]).ngroups), "contact_rows": int(L["contact"].sum()), "keys": ["ticker", "date", "g", "side", "P"]}
    cov = pd.concat(out_cov, ignore_index=True)
    cov.to_csv(ART / "coverage_by_axis_level.csv", index=False)
    # halts and tau bookkeeping per event-day
    hr = []
    for (t, d) in ev:
        f = CACHE / f"ctx_{t}_{d}.npz"
        if f.exists():
            z = np.load(f, allow_pickle=False)
            hr.append(dict(ticker=t, date=d, n_halts_all=int(len(z["halt_tiers"])), n_halts_excl=int(len(z["halts_excl"])), has_tau=bool(int(z["tau_ns"]) >= 0), n_members=int(z["n_members"])))
    pd.DataFrame(hr).to_csv(ART / "event_day_context.csv", index=False)
    meta["n_event_days"] = {"union": len(ev), "with_ctx": len(hr), "halt_days": int(sum(h["n_halts_excl"] > 0 for h in hr)), "no_tau": int(sum(not h["has_tau"] for h in hr))}
    thin = cov[(cov["slice"] == "all") & cov["thin_develop"].fillna(False)][["study", "axis", "level"]]
    thin_fs = cov[(cov["slice"] == "all") & cov["thin_develop_first_seen"].fillna(False)][["study", "axis", "level"]]
    meta["thin_levels_develop_lt20_tickers"] = thin.values.tolist()
    meta["thin_levels_develop_first_seen_lt20_tickers"] = thin_fs.values.tolist()
    json.dump(meta, open(ART / "labels_meta.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in meta.items() if k not in ("thin_levels_develop_lt20_tickers", "thin_levels_develop_first_seen_lt20_tickers")}, indent=1))


if __name__ == "__main__":
    ART.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "jobs":
        run_jobs(int(sys.argv[2]) if len(sys.argv) > 2 else 2)
    elif sys.argv[1] == "assemble":
        assemble()
