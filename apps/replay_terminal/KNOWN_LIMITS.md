# Known limits (plain words)

Updated 2026-11-07, after Stage 2 and the quote age indicator. Anything not listed here either works or has not been built yet (see README).

- **Not built yet:** timeline histogram, dockable layouts, fundamentals card,
  linking (Stage 3); multi-ticker grid, overlay, leaderboard, activity strip (Stage 4); indicators, print filters,
  annotations, bookmarks, theme editor (Stage 5). The 2025 switch is built and enforced.
- **Row-capped days.** Some of the busiest sessions are missing their start (AMC 2021-06-02 has no trades before
  12:16 ET). The app flags this with a banner, but it cannot recover the missing prints. A stored "+30% crossing"
  on such a day can equal the first available print; the marker says so.
- **No market index or ETF exists in the dataset** (no SPY/QQQ), so there is no market-wide panel to build.
- **Exchange ids are numbers.** The repo has no id-to-venue table, so the tooltip shows the id only.
- **Condition names** come from `docs/massive_trade_conditions.json`, which is partial (15 codes). Other codes show as
  a bare number; their meaning is not inferred.
- **Side colouring** uses the last quote at or before the print's timestamp; ties at the same nanosecond are not
  resolvable, so a few prints may be coloured by the wrong quote.
- **Prior close** is stored for 2020-2024 in-scope events; elsewhere it is computed from the prior session's ticks and
  labelled "live:". A flanking day (not an event day) is computed live too; if the prior session is not on disk the
  % mode is unavailable.
- **First open of a huge day takes about 3 seconds** (reading and sorting millions of rows); a processed-day disk
  cache is planned, not built. Later opens of the same day in the same run are instant.
- **Measured only in headless Chrome without a GPU.** Real-browser frame rate on the AMC day has not been measured on
  your display; the software-rendered numbers are a floor.
- **The server has no login** and binds to 127.0.0.1 only.
- **Quote age is freshness, not accuracy.** It is the time since the prevailing quote record was stamped. Thin names show
  long ages all day (tens of seconds is normal on small caps); that says the quote feed was sparse, not that the book was
  stale. Prints with no quote before them have no age. In a zoomed-out (aggregated) view the cursor's quote comes from the
  server and lags the mouse by about 100 ms.
- **Replay fetches continuously while playing** (about 8-15 requests per second per series, spaced adaptively) because the
  data is clipped at the exact clock on the server and not prefetched past it. Fine on localhost; it would not suit a
  remote server.
- **Switching Replay / Hindsight clears the chart's buffers and refetches** (about a quarter of a second of re-loading on
  the largest days), because data fetched in one mode must never be drawn in the other.
- **Replay and the +30% crossing marker:** the stored crossing time is a hindsight fact; in replay the marker appears only
  once the clock passes it.
- **Playback speed is wall-clock times the multiplier**, capped at 250 ms per frame so a hidden tab does not leap ahead.
  Print-by-print stepping jumps the clock to the next print time; it does not pace prints.
