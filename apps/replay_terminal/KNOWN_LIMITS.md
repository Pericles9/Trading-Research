# Known limits (plain words)

Updated 2026-11-07, after Stage 1. Anything not listed here either works or has not been built yet (see README).

- **Not built yet:** replay clock and tape (Stage 2); timeline histogram, dockable layouts, fundamentals card,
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
