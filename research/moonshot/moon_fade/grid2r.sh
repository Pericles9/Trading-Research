#!/bin/bash
# moon_fade grid 2, reduced for time (a subset of the pre-registered grid 2; the other 4 cells were not run): 2023 discovery
cd "C:/MomDB/Trading Research/.claude/worktrees/moonshot-signals"
E='{"kind":"filter","date_from":"2023-01-01","date_to":"2023-12-31"}'
R=research/moonshot/moon_fade/run_cell.sh
while ps -ef | grep -v grep | grep -q "SENS2024"; do sleep 15; done
$R moon_fade_open '{"hi_min":50,"hold_s":23400}' "$E" "moon_fade open 2023 hi50 h23400"
$R moon_fade_para '{"r_min":0.15,"hold_s":1800}' "$E" "moon_fade para 2023 r15 h1800"
$R moon_fade_open '{"hi_min":100,"hold_s":23400}' "$E" "moon_fade open 2023 hi100 h23400"
$R moon_fade_para '{"r_min":0,"vwap_min":30,"hold_s":1800}' "$E" "moon_fade para 2023 vwap30 h1800"
