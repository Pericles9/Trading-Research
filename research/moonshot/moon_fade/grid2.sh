#!/bin/bash
# moon_fade grid 2 (pre-registered in the strategies' logs): open short and parabolic short, 2023
cd "C:/MomDB/Trading Research/.claude/worktrees/moonshot-signals"
E='{"kind":"filter","date_from":"2023-01-01","date_to":"2023-12-31"}'
R=research/moonshot/moon_fade/run_cell.sh
while [ ! -f research/moonshot/moon_fade/confirm.done ]; do sleep 15; done
for hi in 50 100; do for h in 1800 23400; do $R moon_fade_open "{\"hi_min\":$hi,\"hold_s\":$h}" "$E" "moon_fade open 2023 hi$hi h$h"; done; done
$R moon_fade_para '{"r_min":0.15,"hold_s":1800}' "$E" "moon_fade para 2023 r15 h1800"
$R moon_fade_para '{"r_min":0.25,"hold_s":1800}' "$E" "moon_fade para 2023 r25 h1800"
$R moon_fade_para '{"r_min":0,"vwap_min":30,"hold_s":1800}' "$E" "moon_fade para 2023 vwap30 h1800"
$R moon_fade_para '{"r_min":0.15,"hold_s":3600}' "$E" "moon_fade para 2023 r15 h3600"
