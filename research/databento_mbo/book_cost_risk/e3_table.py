"""E3: assemble the feature table (no outcome) from e3_cache and print the validity funnel."""
import sys, json, glob
import numpy as np, pandas as pd
sys.path.insert(0, "E:/Trading Research")
from research.databento_mbo.book_cost_risk import e3_common as C

ORDER = ["no_valid_quote_before_0925", "no_mid_or_sigma", "no_nasdaq_touch_on_a_side", "nasdaq_mid_gap_gt_100bp", "near_band_empty_or_undefined", "no_previous_session_tape", "no_spread"]


def build_table():
    ev = C.event_lists()
    rows = []
    for r in ev.itertuples():
        o = C.load_json(C.CACHE_F / f"{r.ticker}_{r.date}.json")
        d = dict(ticker=r.ticker, date=r.date, year=r.year, first_seen=r.first_seen, slice=r.slice, sample=r.sample, status=o["status"],
                 reasons="|".join(o.get("reasons", [])))
        err = [x for x in o.get("reasons", []) if x.startswith("error:")]
        d["first_reason"] = err[0][:60] if err else next((x for x in ORDER if x in o.get("reasons", [])), "")
        for k in ("mid", "sigma_bp", "flow60", "spread_bp", "pm_usd", "prev_usd", "prev_n_trades", "prev_rowcap", "near_usd", "near_aged_usd", "near_n", "gap_bp", "depth2_usd", "nasdaq_mid", "last_quote_age_s", "n_quotes_pre", "n_trades_pre", "n_msgs"):
            d[k] = o.get(k, np.nan)
        S = o.get("S", {})
        for k in ("n_alive", "bid1", "ask1", "bq1", "aq1", "bo1", "ao1"):
            d[k] = S.get(k, np.nan)
        for sd in ("bid", "ask"):
            for b in range(6):
                for st in ("usd", "aged_usd", "n"):
                    d[f"{sd}_b{b}_{st}"] = S.get(f"{sd}_b{b}_{st}", np.nan)
        rows.append(d)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = build_table()
    C.ART.mkdir(parents=True, exist_ok=True)
    df.to_parquet(C.ART / "e3_features.parquet")
    for samp in ("primary", "enlarged"):
        for sl in ("dev", "chk"):
            g = df[(df["slice"] == sl) & ((df["sample"] == "primary") if samp == "primary" else True)]
            print(samp, sl, "listed", len(g), "tickers", g.ticker.nunique(), "valid", int((g.status == "ok").sum()), "valid tickers", g[g.status == "ok"].ticker.nunique(),
                  "first-seen listed", int(g.first_seen.sum()), "valid first-seen", int(((g.status == "ok") & g.first_seen).sum()))
            print(g.first_reason.replace("", "ok").value_counts().to_dict())
