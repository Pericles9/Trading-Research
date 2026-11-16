"""Numbers from trades: a per-trade table, aggregates (always with n), distributions rather than only centres, a Wilson interval for the win rate, a ticker-clustered bootstrap for means (D38: trades on the
same name are not independent, so uncertainty is clustered by ticker), and the trade-sequence equity curve with its drawdown.

Three cost views are carried side by side and never merged (D19: bp AND cents): REALISED (`net_*`: what the simulated fills paid, spread crossed both ways, a lower bound because depth is not modelled), GROSS
(`gross_*`: mid to mid, before any spread) and the STACK OF RECORD (`net_stack_*`: gross minus the committed round trip, 70.98 bp / 2.512 cents)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

COLS = ("net_bp", "net_cents", "gross_bp", "net_stack_bp", "net_stack_cents", "pnl_usd", "hold_s", "mfe_bp", "mae_bp")


def to_frame(trades: list[dict], extra: dict | None = None) -> pd.DataFrame:
    """A DataFrame of trades (one row each); `extra` columns (ticker, date...) are added as constants."""
    df = pd.DataFrame(trades)
    for k, v in (extra or {}).items():
        df[k] = v
    return df


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float] | None:
    """Wilson score interval for a share k / n (None without any n)."""
    if n <= 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def _dist(x: pd.Series) -> dict:
    x = x.dropna().astype(float)
    if not len(x):
        return {"n": 0}
    q = x.quantile([0.05, 0.25, 0.5, 0.75, 0.95])
    return {"n": int(len(x)), "mean": float(x.mean()), "median": float(q[0.5]), "p5": float(q[0.05]), "p25": float(q[0.25]), "p75": float(q[0.75]), "p95": float(q[0.95]),
            "min": float(x.min()), "max": float(x.max()), "std": float(x.std(ddof=1)) if len(x) > 1 else None}


def cluster_bootstrap(df: pd.DataFrame, col: str = "net_bp", by: str = "ticker", reps: int = 2000, seed: int = 0, level: float = 0.95) -> dict | None:
    """Percentile interval for the mean of `col`, resampling whole clusters (`by`) with replacement: the unit of independence is the name, not the trade. Deterministic for a seed."""
    d = df[[by, col]].dropna()
    if d.empty:
        return None
    groups = [g[col].to_numpy(dtype=float) for _, g in d.groupby(by)]
    sums, cnts = np.array([g.sum() for g in groups]), np.array([g.size for g in groups], dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(groups), size=(reps, len(groups)))
    means = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    a = (1 - level) / 2
    return {"mean": float(sums.sum() / cnts.sum()), "lo": float(np.quantile(means, a)), "hi": float(np.quantile(means, 1 - a)), "n_trades": int(cnts.sum()), "n_clusters": len(groups), "reps": reps, "by": by}


def equity(df: pd.DataFrame) -> pd.DataFrame:
    """The trade-sequence equity curve: closed trades in time order (date, then exit time), cumulative net $ P&L (fixed size per trade, no capital model) and the drawdown from its running peak."""
    c = df[df["status"] == "closed"].copy() if "status" in df else df.copy()
    keys = [k for k in ("date", "exit_t") if k in c]
    c = c.sort_values(keys, kind="stable").reset_index(drop=True)
    c["n"] = np.arange(1, len(c) + 1)
    c["equity_usd"] = c["pnl_usd"].cumsum()
    c["peak_usd"] = np.maximum.accumulate(np.maximum(c["equity_usd"].to_numpy(), 0.0)) if len(c) else c["equity_usd"]
    c["drawdown_usd"] = c["equity_usd"] - c["peak_usd"]
    return c


def summarize(df: pd.DataFrame, reps: int = 2000, seed: int = 0) -> dict:
    """The aggregates of a set of trades (open trades are counted, not scored). Every figure comes with its n."""
    if df is None or not len(df):
        return {"n": 0, "n_closed": 0, "n_open": 0}
    closed = df[df["status"] == "closed"] if "status" in df else df
    out = {"n": int(len(df)), "n_closed": int(len(closed)), "n_open": int(len(df) - len(closed))}
    if "ticker" in df:
        out["n_tickers"] = int(df["ticker"].nunique())
    if "ticker" in df and "date" in df:
        out["n_events"] = int(df.drop_duplicates(["ticker", "date"]).shape[0])
    for c in COLS:
        if c in closed:
            out[c] = _dist(closed[c])
    if len(closed):
        w = int((closed["net_bp"] > 0).sum())
        out["win_rate"] = {"k": w, "n": int(len(closed)), "share": w / len(closed), "ci95": wilson(w, int(len(closed)))}
        gains, losses = float(closed.loc[closed["pnl_usd"] > 0, "pnl_usd"].sum()), float(-closed.loc[closed["pnl_usd"] < 0, "pnl_usd"].sum())
        out["profit_factor"] = {"value": gains / losses if losses > 0 else None, "gross_wins_usd": gains, "gross_losses_usd": losses, "n": int(len(closed))}
        out["total_pnl_usd"] = float(closed["pnl_usd"].sum())
        out["by_exit_reason"] = {k: {"n": int(len(g)), "mean_net_bp": float(g["net_bp"].mean()), "win_rate": float((g["net_bp"] > 0).mean())} for k, g in closed.groupby("exit_reason")}
        out["flags"] = {k: int(closed[k].sum()) for k in ("spans_halt", "crosses_session") if k in closed}
        if "ticker" in closed:
            out["net_bp_ci_by_ticker"] = cluster_bootstrap(closed, "net_bp", "ticker", reps, seed)
            out["net_stack_bp_ci_by_ticker"] = cluster_bootstrap(closed, "net_stack_bp", "ticker", reps, seed)
        eq = equity(closed)
        out["max_drawdown_usd"] = float(eq["drawdown_usd"].min()) if len(eq) else 0.0
        out["final_equity_usd"] = float(eq["equity_usd"].iloc[-1]) if len(eq) else 0.0
    return out


def group_stats(closed: pd.DataFrame, by: str, reps: int = 1000, seed: int = 0) -> list[dict]:
    """One row per value of `by` (n trades, n tickers, n events, mean / median net bp with a ticker-clustered interval, the stack-of-record mean, the win rate): the same numbers for every slice,
    so slices compare. A slice with one ticker has no clustered interval (None), never a made-up one."""
    out = []
    for k, g in closed.groupby(by, sort=True, dropna=False):
        row = {"key": None if pd.isna(k) else (k.item() if hasattr(k, "item") else k), "n": int(len(g)), "n_tickers": int(g["ticker"].nunique()) if "ticker" in g else None,
               "n_events": int(g.drop_duplicates(["ticker", "date"]).shape[0]) if {"ticker", "date"} <= set(g.columns) else None,
               "mean_net_bp": float(g["net_bp"].mean()), "median_net_bp": float(g["net_bp"].median()), "mean_stack_bp": float(g["net_stack_bp"].mean()),
               "win_rate": float((g["net_bp"] > 0).mean()), "pnl_usd": float(g["pnl_usd"].sum())}
        row["ci_net_bp"] = cluster_bootstrap(g, "net_bp", "ticker", reps, seed) if "ticker" in g and g["ticker"].nunique() >= 2 else None
        out.append(row)
    return out


def event_table(closed: pd.DataFrame) -> pd.DataFrame:
    """One row per event: its trades, total P&L and mean net bp (the unit of independence for concentration is the event, and the name for inference)."""
    g = closed.groupby(["ticker", "date"], sort=True)
    return g.agg(n=("net_bp", "size"), pnl_usd=("pnl_usd", "sum"), mean_net_bp=("net_bp", "mean"), first_seen=("first_seen", "first") if "first_seen" in closed else ("net_bp", "size")).reset_index()
