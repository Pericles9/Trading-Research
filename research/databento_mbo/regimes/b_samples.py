"""b_samples.py: the three statistics' samples (S4, S5, S6), axis specifications, eligibility, label codes (agent B)."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

import b_data as D
import b_engine as E

# axis: (id, kind, label column base, time-varying (suffix _c / _g), ordered levels)
AXES = [
    ("R1_session_phase", "ordinal", "r1_phase", True, ["pre", "open", "mid", "late"]),
    ("R2_time_since_tau", "ordinal", "r2_since_tau", True, ["<5m", "5-30m", "30-120m", ">=120m"]),
    ("R3_price_bucket", "ordinal", "r3_price", True, ["<2", "2-5", "5-10", "10-20", ">=20"]),
    ("R4_momentum_bucket", "ordinal", "r4_momentum", False, ["30-50", "50-100", "100+"]),
    ("R5_year", "nominal", "r5_year", False, ["2020", "2021", "2022", "2023"]),
    ("R6_market_attention", "ordinal", "r6_attention", True, ["low", "mid", "high"]),
    ("R7_venue", "nominal", "r7_venue", False, ["XNAS primary", "other primary"]),
    ("R8a_spread_regime", "ordinal", "r8a_spread", True, ["low", "mid", "high"]),
    ("R8b_volatility_regime", "ordinal", "r8b_vol", True, ["low", "mid", "high"]),
    ("R9_halt_context", "nominal", "r9_halt", True, ["no halt known today", "earlier halt (incl. inside a halt)", "within 5 min after a reopen"]),
    ("R10a_first_seen", "nominal", "r10a_first_seen", False, ["first-seen ticker", "repeat ticker"]),
    ("R10b_eth_dominant", "nominal", "r10b_eth_dominant", False, ["not ETH-dominant", "ETH-dominant t0"]),
]
AXIS = {a[0]: a for a in AXES}
STATS = ("S4", "S5", "S6")
THIN_ALL = {("r4_momentum", "100+"), ("r10b_eth_dominant", "ETH-dominant t0")}   # labels_meta.json thin_levels_develop_lt20_tickers (level_crossings_row); r9 'inside a halt' is folded
META = json.loads((D.ART / "labels_meta.json").read_text())
THIN_FIRST = {(a, b) for s, a, b in META["thin_levels_develop_first_seen_lt20_tickers"] if s == "level_crossings_row"}
CUTS_F = D.ART / "b_cuts.json"


def label_col(axis_id: str, stat: str) -> str:
    _, kind, base, tv, _ = AXIS[axis_id]
    if not tv:
        return base
    return base + ("_g" if stat == "S5" else "_c")


def thin_all(axis_id: str, level: str) -> bool:
    base = AXIS[axis_id][2]
    return (base, level) in THIN_ALL


def thin_first(axis_id: str, level: str, stat: str) -> bool:
    return (label_col(axis_id, stat), level) in THIN_FIRST


def level_codes(df: pd.DataFrame, axis_id: str, stat: str) -> np.ndarray:
    levels = AXIS[axis_id][4]
    m = {l: i for i, l in enumerate(levels)}
    return df[label_col(axis_id, stat)].map(m).fillna(-1).astype(int).values


def get_cuts(df: pd.DataFrame) -> dict:
    """S5 fixed cut points from the pooled DEVELOP (S1) 1-2u finite-path ask sample: terciles of path_x_g and path_g, deciles of flow_g, and the tail-share quantiles of the sweep."""
    if CUTS_F.exists():
        return json.loads(CUTS_F.read_text())
    a = df[(df.side == 1) & (df.dbin == "1-2u") & np.isfinite(df.path_x_g) & (df.slice == "S1")]
    q = lambda s, p: float(np.quantile(s.values, p))
    out = {"n_cut_sample": int(len(a)), "x_t": [q(a.path_x_g, 1 / 3), q(a.path_x_g, 2 / 3)], "abs_t": [q(a.path_g, 1 / 3), q(a.path_g, 2 / 3)],
           "flow_dec": [q(a.flow_g, k / 10) for k in range(1, 10)],
           "tails": {str(t): {"x": [q(a.path_x_g, t), q(a.path_x_g, 1 - t)], "abs": [q(a.path_g, t), q(a.path_g, 1 - t)]} for t in (0.2, 0.25, 1 / 3, 0.4, 0.5)}}
    CUTS_F.write_text(json.dumps(out, indent=1))
    return out


def s5_arms(px, pa, flow, variant, cuts, tail=None):
    """High / low arms of the S5 contrast. (i) path_x terciles, unmatched; (ii) same arms matched within flow_g deciles; (iii) path_g (absolute dollars) terciles, unmatched.
    Cut points are the fixed pooled-develop quantiles in `cuts`; `tail` swaps the terciles for a tail share (sweep)."""
    if tail is None:
        lo_x, hi_x = cuts["x_t"]
        lo_a, hi_a = cuts["abs_t"]
    else:
        lo_x, hi_x = cuts["tails"][str(tail)]["x"]
        lo_a, hi_a = cuts["tails"][str(tail)]["abs"]
    if variant in ("i", "ii"):
        hv, em = px > hi_x, px <= lo_x
    else:
        hv, em = pa > hi_a, pa <= lo_a
    if variant == "ii":
        cell = np.searchsorted(np.array(cuts["flow_dec"]), flow).astype(np.int64)
        C = 10
    else:
        cell, C = np.zeros(len(px), np.int64), 1
    return hv, em, cell, C


class Samp:
    """One statistic's sample in one slice."""

    def __init__(self, df_all: pd.DataFrame, stat: str, sl: str, variant: str = "i", cuts: dict | None = None, tau: float = 1.0, tail: float | None = None, first_seen_only: bool = False,
                 reps: int = E.REPS, seed: int = E.SEED):
        self.stat, self.sl, self.variant = stat, sl, variant
        ask = df_all[(df_all.side == 1) & (df_all.slice == sl)]
        if stat in ("S4", "S6"):
            P = ask[ask.prim].reset_index(drop=True)
            univ = P
            if stat == "S6":
                d = P[P.cls == 0].reset_index(drop=True)
            else:
                d = P
            self.universe_tickers = P.ticker.values
        else:
            d = ask[(ask.dbin == "1-2u") & np.isfinite(ask.path_x_g)].reset_index(drop=True)
            self.universe_tickers = d.ticker.values
        if first_seen_only:
            self.universe_tickers = self.universe_tickers[_fs_mask(univ if stat in ("S4", "S6") else d)]
            d = d[d.first_seen.values].reset_index(drop=True)
        self.d = d
        tk_u = np.unique(self.universe_tickers.astype(str))
        self.T = len(tk_u)
        self.tc = np.searchsorted(tk_u, d.ticker.astype(str).values)
        self.W = E.make_W(self.T, reps, seed + (1 if first_seen_only else 0))
        self.W1 = np.ones((1, self.T))
        if stat in ("S4", "S6"):
            S = d.S_c_05.values
            H1 = d.H1.values
            self.hv = (S > 0) & (H1 >= tau)
            self.em = S <= 0
            if stat == "S4":
                self.v = (d.cls.values == 3).astype(float)
                self.matched = True
                st = (d.phase_c.astype(str) + "|" + d.bucket.astype(str) + "|" + d.dbin.astype(str)).values
                self.cell, self.C = _strata(st)
            else:
                self.v = d.retest.values.astype(float)
                self.matched = False
                self.cell, self.C = np.zeros(len(d), np.int64), 1
            self.hv_placebo900 = (d.S_c_placebo.values > 0) & (d.H1_placebo.values >= tau)
            self.em_placebo900 = d.S_c_placebo.values <= 0
        else:
            cuts = cuts or get_cuts(df_all)
            self.cuts, self.tail = cuts, tail
            self.v = d.contact.astype(float).values
            self.hv, self.em, self.cell, self.C = s5_arms(d.path_x_g.values, d.path_g.values, d.flow_g.values, variant, cuts, tail)
            self.matched = variant == "ii"

    def lvl(self, axis_id: str) -> np.ndarray:
        return level_codes(self.d, axis_id, self.stat)

    def est(self, lvl, L, W=None, hv=None, em=None, v=None, cell=None, C=None):
        W = self.W if W is None else W
        return E.diff_levels(self.tc, self.T, lvl, L, self.hv if hv is None else hv, self.em if em is None else em, self.v if v is None else v,
                             self.cell if cell is None else cell, self.C if C is None else C, W, 5, self.matched)

    def pooled(self, W=None):
        return self.est(np.zeros(len(self.d), int), 1, W)


def _fs_mask(frame):
    return frame.first_seen.values


def _strata(st):
    u, inv = np.unique(st, return_inverse=True)
    return inv.astype(np.int64), len(u)
