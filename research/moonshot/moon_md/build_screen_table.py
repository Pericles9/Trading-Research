"""moon_md screen table: one row per in-scope event (2020-2024, never 2025), per-session prices T-1..T+3 from the tick-derived minute bars (event_minute_bars_v2, trade prints) and the T0 close
spread from event_quote_metrics_v1. A HYPOTHESIS SCREEN ONLY: trade prices, not quotes; costs are approximated. Every candidate is re-run through the Replay Terminal engine.
Output: research/moonshot/moon_md/screen_events.parquet"""
import duckdb, pathlib
OUT = pathlib.Path(__file__).resolve().parent / "screen_events.parquet"
c = duckdb.connect(r"E:\Trading Research\data\duckdb\main.duckdb", read_only=True)
c.sql("SET threads=4")
q = """
WITH ev AS (
  SELECT ticker, CAST(event_date_canonical AS DATE) AS d, momentum_pct, coverage_class, flag_eth_dominant_t0
  FROM momentum_events_canonical
  WHERE in_scope AND trades_ingested AND quotes_ingested AND CAST(event_date_canonical AS DATE) < DATE '2025-01-01'
  QUALIFY row_number() OVER (PARTITION BY ticker, CAST(event_date_canonical AS DATE) ORDER BY momentum_pct DESC) = 1
), b AS (
  SELECT m.* FROM event_minute_bars_v2 m JOIN ev ON m.ticker = ev.ticker AND m.event_date_canonical = ev.d
  WHERE m.session_offset BETWEEN -1 AND 3 AND m.event_date_canonical < DATE '2025-01-01'
), agg AS (
  SELECT ticker, event_date_canonical AS d, session_offset AS o,
    arg_min(first_price, minute_index) FILTER (WHERE segment='rth') AS open_px,
    min(minute_index) FILTER (WHERE segment='rth') AS open_min,
    arg_max(last_price, minute_index) FILTER (WHERE segment='rth') AS close_px,
    max(minute_index) FILTER (WHERE segment='rth') AS close_min,
    arg_max(last_price, minute_index) FILTER (WHERE segment='rth' AND minute_index <= 714) AS p1555,
    arg_max(last_price, minute_index) FILTER (WHERE segment='rth' AND minute_index <= 359) AS p1000,
    arg_max(last_price, minute_index) FILTER (WHERE segment='rth' AND minute_index <= 389) AS p1030,
    arg_max(last_price, minute_index) FILTER (WHERE segment='rth' AND minute_index <= 449) AS p1130,
    max(high) FILTER (WHERE segment='rth') AS hi_rth, min(low) FILTER (WHERE segment='rth') AS lo_rth,
    max(high) FILTER (WHERE segment='rth' AND minute_index <= 359) AS hi_first30, min(low) FILTER (WHERE segment='rth' AND minute_index <= 359) AS lo_first30,
    max(high) AS hi_all, min(low) AS lo_all,
    arg_max(last_price, minute_index) FILTER (WHERE segment='premarket') AS pre_last,
    max(high) FILTER (WHERE segment='premarket') AS pre_hi,
    sum(volume) FILTER (WHERE segment='premarket')::DOUBLE AS pre_vol,
    arg_max(last_price, minute_index) FILTER (WHERE segment='post') AS post_last,
    max(high) FILTER (WHERE segment='post') AS post_hi,
    sum(volume) FILTER (WHERE segment='rth')::DOUBLE AS rth_vol,
    sum(vwap*volume) FILTER (WHERE segment='rth')::DOUBLE AS rth_dollar,
    sum(volume)::DOUBLE AS all_vol,
    arg_max(minute_index, high) AS hi_min
  FROM b GROUP BY 1,2,3
), sp AS (
  SELECT q.ticker, q.event_date AS d, median(tw_spread_bp) AS spread_close_bp, median(tw_spread_dollars) AS spread_close_usd
  FROM event_quote_metrics_v1 q JOIN ev ON q.ticker = ev.ticker AND q.event_date = ev.d
  WHERE q.segment='rth' AND q.minute_index BETWEEN 690 AND 719 GROUP BY 1,2
), wide AS (
  PIVOT agg ON o USING first(open_px) AS open, first(open_min) AS openmin, first(close_px) AS close, first(close_min) AS closemin, first(p1555) AS p1555, first(p1000) AS p1000,
    first(p1030) AS p1030, first(p1130) AS p1130,
    first(hi_rth) AS hi, first(lo_rth) AS lo, first(hi_first30) AS hi30, first(lo_first30) AS lo30, first(hi_all) AS hiall, first(lo_all) AS loall, first(pre_last) AS prelast,
    first(pre_hi) AS prehi, first(pre_vol) AS prevol, first(post_last) AS postlast, first(post_hi) AS posthi, first(rth_vol) AS vol, first(rth_dollar) AS dollar, first(all_vol) AS allvol, first(hi_min) AS himin
  GROUP BY ticker, d
)
SELECT ev.*, sp.spread_close_bp, sp.spread_close_usd, wide.* EXCLUDE (ticker, d)
FROM ev LEFT JOIN wide USING (ticker, d) LEFT JOIN sp USING (ticker, d)
"""
df = c.sql(q).df()
df.columns = [x.replace("-1_", "m1_") for x in df.columns]
df.to_parquet(OUT)
print(df.shape, df.d.min(), df.d.max())
print(df.filter(like="0_").columns.tolist()[:40])
