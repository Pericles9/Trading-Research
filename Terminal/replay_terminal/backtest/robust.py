"""Robustness tools on saved backtest runs: pure functions on trade tables (no engine, no tape), deterministic for a seed.

MONTE CARLO (`monte_carlo`) asks how much of a result is the luck of this sample and this order. Five resamplings of a run's closed trades, each a distribution of the final P&L, the maximum drawdown and the mean
net bp: IID bootstrap of trades; TICKER-CLUSTER bootstrap (whole tickers drawn with replacement, D38: trades on one name are not independent; the honest one); a SHUFFLE of the actual trades (same final P&L,
different path: the drawdown that order luck alone can produce); random SKIPS (a share of trades never fill); random extra SLIPPAGE (an exponential extra cost per trade). Equity is a sequence of fixed-size independent
bets (no capital model); "ruin" here means the drawdown reaching a dollar limit you name.

LEAVE-OUT (`leave_out`) asks who carries the result: drop the best k events / tickers / trades, and leave one ticker out at a time.

PARAMETER GRIDS (`grid_table`, `neighbourhood`): one saved run per cell of up to two axes; every cell is drawn with its n, and each cell is compared with its neighbours (a plateau or a spike?).

WALK-FORWARD (`walk_forward`) works on the saved cells of a grid, so it needs no re-run: in each fold the cell with the best train-window criterion is chosen and scored on the test window after it. Choosing a cell IS selection, so
CLAUDE.md's rule applies: splits are in time, and TICKER-BLOCKED: a test event whose ticker also appears in the train window is dropped (and counted). The chosen cells are compared with every fixed cell over the same test
events and with a random choice of cell per fold (the selection null). All of these are SENSITIVITIES on the events kept: nothing is re-selected from data that was not kept."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import metrics

MODES = ("cluster", "iid", "shuffle", "skip", "slippage")
MODE_LABEL = {"cluster": "ticker-cluster bootstrap", "iid": "trade bootstrap (iid)", "shuffle": "shuffled order", "skip": "random skips", "slippage": "random extra slippage"}
CHUNK = 6_000_000                                                  # matrix elements per block (memory bound)


def _prep(closed: pd.DataFrame) -> pd.DataFrame:
    keys = [k for k in ("date", "exit_t") if k in closed]
    return closed.sort_values(keys, kind="stable").reset_index(drop=True)


def _maxdd(cum: np.ndarray) -> np.ndarray:
    """Per row: the deepest fall of the cumulative P&L below its running peak (the peak starts at 0, as in metrics.equity). <= 0."""
    peak = np.maximum.accumulate(np.maximum(cum, 0.0), axis=1)
    return (cum - peak).min(axis=1)


def _blocks(n: int, reps: int):
    step = max(1, CHUNK // max(n, 1))
    for a in range(0, reps, step):
        yield a, min(reps, a + step)


def monte_carlo(closed: pd.DataFrame, reps: int = 1000, seed: int = 0, skip_frac: float = 0.2, slip_bp: float = 10.0, limit_usd: float | None = None) -> dict:
    """{actual, limit_usd, modes: {mode: {final, maxdd, mean_bp, ...}}, fan: percentile paths of the iid bootstrap, n, n_tickers}. Arrays are plain lists (JSON)."""
    t = _prep(closed)
    n = len(t)
    if n < 2:
        return {}
    reps = int(min(max(reps, 50), 5000))
    pnl = t["pnl_usd"].to_numpy(float)
    bp = t["net_bp"].to_numpy(float)
    notional = (t["shares"] * t["entry_px"]).to_numpy(float) if {"shares", "entry_px"} <= set(t.columns) else np.full(n, np.nan)
    limit = float(limit_usd) if limit_usd else float(10 * np.nanmedian(notional)) if np.isfinite(np.nanmedian(notional)) else float(10 * np.median(np.abs(pnl)) or 1000.0)
    cum0 = np.cumsum(pnl)
    actual = {"final": float(cum0[-1]), "maxdd": float(_maxdd(cum0[None, :])[0]), "mean_bp": float(bp.mean()), "path": cum0.tolist()}
    rng = np.random.default_rng(seed)
    out: dict = {}

    def ent(final, dd, mean_bp):
        final, dd, mean_bp = (np.asarray(x, float) for x in (final, dd, mean_bp))
        return {"final": final.tolist(), "maxdd": dd.tolist(), "mean_bp": mean_bp.tolist(), "p_final_lt0": float((final < 0).mean()), "p_mean_gt0": float((mean_bp > 0).mean()),
                "p_dd_limit": float((dd <= -limit).mean()), "q_final": np.quantile(final, [0.05, 0.5, 0.95]).tolist(), "q_dd": np.quantile(dd, [0.5, 0.9, 0.95, 0.99]).tolist(), "reps": int(final.size)}

    # iid bootstrap (also the fan)
    fin, dd, mb = [], [], []
    fan_q = np.zeros((5, n))
    keep_paths = []
    for a, b in _blocks(n, reps):
        idx = rng.integers(0, n, (b - a, n))
        cum = np.cumsum(pnl[idx], axis=1)
        fin.append(cum[:, -1]); dd.append(_maxdd(cum)); mb.append(bp[idx].mean(axis=1))
        keep_paths.append(cum[:, :: max(1, n // 400)] if n > 400 else cum)                      # a thinned copy for the fan (the percentile is taken per kept trade index)
    P = np.concatenate(keep_paths)
    cols = np.arange(0, n, max(1, n // 400)) if n > 400 else np.arange(n)
    fan_q = np.quantile(P, [0.05, 0.25, 0.5, 0.75, 0.95], axis=0)
    out["iid"] = ent(np.concatenate(fin), np.concatenate(dd), np.concatenate(mb))
    # ticker-cluster bootstrap: whole tickers with replacement, the trades of the draw in a random order
    if "ticker" in t:
        groups = [g["pnl_usd"].to_numpy(float) for _, g in t.groupby("ticker")]
        gbp = [g["net_bp"].to_numpy(float) for _, g in t.groupby("ticker")]
        fin, dd, mb = [], [], []
        for _ in range(reps):
            ii = rng.integers(0, len(groups), len(groups))
            p = np.concatenate([groups[i] for i in ii])
            p = p[rng.permutation(p.size)]
            c = np.cumsum(p)
            fin.append(c[-1]); dd.append(_maxdd(c[None, :])[0]); mb.append(np.concatenate([gbp[i] for i in ii]).mean())
        out["cluster"] = ent(fin, dd, mb)
        out["cluster"]["n_tickers"] = len(groups)
    # shuffled order: the same trades, another path
    fin, dd = [], []
    for a, b in _blocks(n, reps):
        cum = np.cumsum(rng.permuted(np.tile(pnl, (b - a, 1)), axis=1), axis=1)
        fin.append(cum[:, -1]); dd.append(_maxdd(cum))
    out["shuffle"] = ent(np.concatenate(fin), np.concatenate(dd), np.full(reps, bp.mean()))
    # random skips: a share of trades never fills
    fin, dd, mb = [], [], []
    for a, b in _blocks(n, reps):
        m = rng.random((b - a, n)) >= float(skip_frac)
        cum = np.cumsum(pnl[None, :] * m, axis=1)
        fin.append(cum[:, -1]); dd.append(_maxdd(cum)); k = np.maximum(m.sum(axis=1), 1); mb.append((bp[None, :] * m).sum(axis=1) / k)
    out["skip"] = ent(np.concatenate(fin), np.concatenate(dd), np.concatenate(mb))
    # extra slippage: an exponential extra cost per trade (bp of the trade's notional)
    if np.isfinite(notional).all():
        fin, dd, mb = [], [], []
        for a, b in _blocks(n, reps):
            x = rng.exponential(float(slip_bp), (b - a, n))
            cum = np.cumsum(pnl[None, :] - notional[None, :] * x / 1e4, axis=1)
            fin.append(cum[:, -1]); dd.append(_maxdd(cum)); mb.append((bp[None, :] - x).mean(axis=1))
        out["slippage"] = ent(np.concatenate(fin), np.concatenate(dd), np.concatenate(mb))
    return {"n": n, "n_tickers": int(t["ticker"].nunique()) if "ticker" in t else None, "reps": reps, "seed": int(seed), "skip_frac": float(skip_frac), "slip_bp": float(slip_bp), "limit_usd": limit,
            "actual": actual, "modes": out, "fan": {"x": (cols + 1).tolist(), "q": fan_q.tolist()}}


def leave_out(closed: pd.DataFrame, kmax: int = 10) -> dict:
    """Who carries the result. drop_events / drop_tickers: mean net bp (and total P&L, trades left) after removing the k best by P&L, k = 0..kmax. drop_trades: after removing the best 1, 2, 5, 10% of trades.
    loto: mean net bp with each ticker left out in turn (the spread and the most influential names)."""
    t = closed.copy()
    n = len(t)
    if n < 3:
        return {}
    t["_ev"] = t["ticker"] + " " + t["date"]

    def drop(col):
        s = t.groupby(col)["pnl_usd"].sum().sort_values(ascending=False)
        rows = []
        for k in range(0, min(kmax, max(len(s) - 1, 0)) + 1):
            rest = t[~t[col].isin(s.index[:k])]
            rows.append({"k": k, "dropped": list(map(str, s.index[:k][-1:])), "n_trades": int(len(rest)), "n_units": int(rest[col].nunique()), "mean_net_bp": float(rest["net_bp"].mean()) if len(rest) else None,
                         "total_pnl_usd": float(rest["pnl_usd"].sum())})
        return rows
    srt = t.sort_values("net_bp", ascending=False)
    trades_rows = []
    for pct in (0, 1, 2, 5, 10):
        k = int(round(n * pct / 100.0))
        rest = srt.iloc[k:]
        trades_rows.append({"pct": pct, "k": k, "n_trades": int(len(rest)), "mean_net_bp": float(rest["net_bp"].mean()) if len(rest) else None, "total_pnl_usd": float(rest["pnl_usd"].sum())})
    loto = []
    tot, cnt = float(t["net_bp"].sum()), len(t)
    for tk, g in t.groupby("ticker"):
        if cnt - len(g) > 0:
            loto.append({"ticker": str(tk), "n": int(len(g)), "mean_net_bp": float((tot - g["net_bp"].sum()) / (cnt - len(g))), "pnl_usd": float(g["pnl_usd"].sum())})
    return {"n": int(n), "mean_net_bp": float(t["net_bp"].mean()), "drop_events": drop("_ev"), "drop_tickers": drop("ticker"), "drop_trades": trades_rows, "loto": loto}


# ---------------------------------------------------------------------------------------------------------- parameter grids
def _cell_stats(closed: pd.DataFrame) -> dict:
    if not len(closed):
        return {"n": 0}
    ci = metrics.cluster_bootstrap(closed, "net_bp", "ticker", 500, 0) if closed["ticker"].nunique() >= 2 else None
    return {"n": int(len(closed)), "n_tickers": int(closed["ticker"].nunique()), "n_events": int(closed.drop_duplicates(["ticker", "date"]).shape[0]), "mean_net_bp": float(closed["net_bp"].mean()),
            "median_net_bp": float(closed["net_bp"].median()), "mean_stack_bp": float(closed["net_stack_bp"].mean()), "win_rate": float((closed["net_bp"] > 0).mean()), "pnl_usd": float(closed["pnl_usd"].sum()),
            "lo": ci["lo"] if ci else None, "hi": ci["hi"] if ci else None}


def grid_table(cells: list[dict], axes: list[dict]) -> dict:
    """cells: [{coords: [v, ...], hash, trades}] -> axis value orders, a stats row per cell, and the matrix of mean net bp (None where a cell has no closed trade or is missing)."""
    def order(vals):
        num = [v for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
        return sorted(vals) if len(num) == len(vals) else list(vals)
    ax = [{**a, "values": order(a["values"])} for a in axes]
    rows = []
    for c in cells:
        t = c["trades"]
        cl = t[t["status"] == "closed"] if len(t) else t
        rows.append({"coords": c["coords"], "hash": c["hash"], **_cell_stats(cl)})
    shape = tuple(len(a["values"]) for a in ax)
    mat = np.full(shape, np.nan)
    nmat = np.zeros(shape, int)
    for r in rows:
        ix = tuple(ax[i]["values"].index(r["coords"][i]) for i in range(len(ax)))
        if r["n"]:
            mat[ix] = r["mean_net_bp"]
        nmat[ix] = r["n"]
    return {"axes": ax, "rows": rows, "mean": mat.tolist(), "n": nmat.tolist()}


def neighbourhood(gt: dict) -> list[dict]:
    """For each cell with trades: its mean, the mean of its (up to 8) neighbours that also have trades, and how many neighbours share its sign. A cell far above its neighbours is a spike, not a plateau."""
    mat = np.array(gt["mean"], dtype=float)
    if mat.ndim == 1:
        mat = mat[None, :]
    out = []
    for (i, j), v in np.ndenumerate(mat):
        if not np.isfinite(v):
            continue
        nb = [mat[a, b] for a in range(max(0, i - 1), min(mat.shape[0], i + 2)) for b in range(max(0, j - 1), min(mat.shape[1], j + 2)) if (a, b) != (i, j) and np.isfinite(mat[a, b])]
        out.append({"i": i, "j": j, "mean": float(v), "n_neighbours": len(nb), "neighbour_mean": float(np.mean(nb)) if nb else None, "same_sign": int(sum(np.sign(x) == np.sign(v) for x in nb)) if nb else 0})
    return out


# ---------------------------------------------------------------------------------------------------------- walk-forward
CRITERIA = ("mean_net_bp", "median_net_bp", "total_pnl_usd", "t_stat")


def _criterion(tr: pd.DataFrame, name: str) -> float | None:
    if not len(tr):
        return None
    x = tr["net_bp"].to_numpy(float)
    if name == "mean_net_bp":
        return float(x.mean())
    if name == "median_net_bp":
        return float(np.median(x))
    if name == "total_pnl_usd":
        return float(tr["pnl_usd"].sum())
    if name == "t_stat":
        return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else None
    raise ValueError(f"criterion must be one of {CRITERIA}")


def folds(dates: pd.Series, train_months: int, test_months: int, step_months: int, mode: str) -> list[dict]:
    d0, d1 = pd.Timestamp(dates.min()).replace(day=1), pd.Timestamp(dates.max())
    out = []
    cut = d0 + pd.DateOffset(months=int(train_months))
    while cut <= d1:
        tr0 = d0 if mode == "anchored" else cut - pd.DateOffset(months=int(train_months))
        out.append({"train_from": tr0, "train_to": cut, "test_from": cut, "test_to": cut + pd.DateOffset(months=int(test_months))})
        cut = cut + pd.DateOffset(months=int(step_months))
    return out


def walk_forward(cells: list[dict], events: pd.DataFrame, train_months: int = 24, test_months: int = 12, step_months: int = 12, mode: str = "anchored", criterion: str = "mean_net_bp",
                 min_trades: int = 20, reps: int = 1000, seed: int = 0) -> dict:
    """cells: [{label, coords, hash, trades}] saved runs of one grid (same events). events: ticker, date of EVERY event of the set (with or without trades), which defines the windows and the ticker blocking.

    Per fold: train = events in [train_from, train_to); test = events in [test_from, test_to) whose ticker is NOT in train (ticker-blocked; counted). The eligible cells have >= min_trades closed trades in train; the one
    with the best train criterion is chosen and scored on the blocked test events. Returns the folds, the pooled out-of-sample result of the chosen cells (with a ticker-clustered interval), every fixed cell over the same
    test events, and the selection null (a random eligible cell per fold, `reps` draws)."""
    if criterion not in CRITERIA:
        raise ValueError(f"criterion must be one of {CRITERIA}")
    if mode not in ("anchored", "rolling"):
        raise ValueError("mode must be anchored or rolling")
    ev = events[["ticker", "date"]].drop_duplicates().copy()
    ev["d"] = pd.to_datetime(ev["date"])
    cl = []
    for c in cells:
        t = c["trades"]
        t = t[t["status"] == "closed"] if len(t) else t
        t = t.assign(d=pd.to_datetime(t["date"])) if len(t) else t
        cl.append(t)
    fl = folds(ev["d"], train_months, test_months, step_months, mode)
    res, picks = [], []
    for f in fl:
        trn = ev[(ev.d >= f["train_from"]) & (ev.d < f["train_to"])]
        tst = ev[(ev.d >= f["test_from"]) & (ev.d < f["test_to"])]
        blocked = tst[tst.ticker.isin(set(trn.ticker))]
        tst_ok = tst[~tst.ticker.isin(set(trn.ticker))]
        row = {"train_from": str(f["train_from"].date()), "train_to": str(f["train_to"].date()), "test_from": str(f["test_from"].date()), "test_to": str(f["test_to"].date()), "n_train_events": int(len(trn)),
               "n_train_tickers": int(trn.ticker.nunique()), "n_test_events_raw": int(len(tst)), "n_test_blocked": int(len(blocked)), "n_test_events": int(len(tst_ok)), "chosen": None, "reason": None}
        if len(trn) < 3 or not len(tst_ok):
            row["reason"] = "too few train events" if len(trn) < 3 else "no test event left after ticker blocking"
            res.append(row); picks.append(None); continue
        trn_keys, tst_keys = set(zip(trn.ticker, trn.date)), set(zip(tst_ok.ticker, tst_ok.date))
        per = []
        for k, t in enumerate(cl):
            a = t[[(tk, dt) in trn_keys for tk, dt in zip(t["ticker"], t["date"])]] if len(t) else t
            b = t[[(tk, dt) in tst_keys for tk, dt in zip(t["ticker"], t["date"])]] if len(t) else t
            per.append({"train": a, "test": b, "crit": _criterion(a, criterion) if len(a) >= min_trades else None})
        elig = [k for k, p in enumerate(per) if p["crit"] is not None]
        row["n_eligible"] = len(elig)
        row["cells_test"] = [{"label": cells[k]["label"], "n": int(len(p["test"])), "mean_net_bp": float(p["test"]["net_bp"].mean()) if len(p["test"]) else None} for k, p in enumerate(per)]
        if not elig:
            row["reason"] = f"no cell has {min_trades}+ trades in train"
            res.append(row); picks.append(None); continue
        best = max(elig, key=lambda k: per[k]["crit"])
        p = per[best]
        row.update({"chosen": cells[best]["label"], "chosen_index": best, "train_metric": p["crit"], "train_n": int(len(p["train"])), "train_mean_net_bp": float(p["train"]["net_bp"].mean()),
                    "test_n": int(len(p["test"])), "test_mean_net_bp": float(p["test"]["net_bp"].mean()) if len(p["test"]) else None, "test_pnl_usd": float(p["test"]["pnl_usd"].sum()),
                    "test_tickers": int(p["test"]["ticker"].nunique()) if len(p["test"]) else 0})
        res.append(row)
        picks.append({"per": per, "elig": elig, "best": best})
    used = [(r, p) for r, p in zip(res, picks) if p is not None]
    out = {"folds": res, "criterion": criterion, "mode": mode, "min_trades": int(min_trades), "train_months": int(train_months), "test_months": int(test_months), "step_months": int(step_months),
           "labels": [c["label"] for c in cells], "n_cells": len(cells), "n_folds_used": len(used)}
    if not used:
        return out
    oos = pd.concat([p["per"][p["best"]]["test"] for _, p in used])
    ins = pd.concat([p["per"][p["best"]]["train"] for _, p in used])
    out["oos"] = {**_cell_stats(oos), "n_folds": len(used)}
    out["is"] = {**_cell_stats(ins)}
    # every fixed cell over the same blocked test events (pooled over the used folds)
    fixed = []
    for k in range(len(cells)):
        ts = pd.concat([p["per"][k]["test"] for _, p in used])
        fixed.append({"label": cells[k]["label"], **_cell_stats(ts)})
    out["fixed"] = fixed
    # the selection null: one random eligible cell per fold, pooled trade-weighted
    rng = np.random.default_rng(seed)
    S = np.zeros(int(reps))
    N = np.zeros(int(reps))
    for _, p in used:
        e = np.array(p["elig"])
        s = np.array([p["per"][k]["test"]["net_bp"].sum() for k in e])
        n = np.array([len(p["per"][k]["test"]) for k in e], float)
        j = rng.integers(0, len(e), int(reps))
        S += s[j]; N += n[j]
    ok = N > 0
    nm = S[ok] / N[ok]
    sel = out["oos"].get("mean_net_bp")
    out["null"] = {"reps": int(reps), "mean_net_bp": nm.tolist(), "p_ge": float((1 + (nm >= sel).sum()) / (1 + nm.size)) if sel is not None and nm.size else None,
                   "mean": float(nm.mean()) if nm.size else None, "q05": float(np.quantile(nm, 0.05)) if nm.size else None, "q95": float(np.quantile(nm, 0.95)) if nm.size else None}
    return out
