#!/bin/bash
# moon_fade grid 1b (amendment logged on moon_fade_crack): hold to close, both stops; then grid 2
cd "C:/MomDB/Trading Research/.claude/worktrees/moonshot-signals"
E='{"kind":"filter","date_from":"2023-01-01","date_to":"2023-12-31"}'
while ps -ef | grep -v grep | grep -q "grid1.sh"; do sleep 15; done
research/moonshot/moon_fade/run_cell.sh moon_fade_crack '{"hold_s":23400,"stop_bp":0}' "$E" "moon_fade crack 2023 h23400 s0"
research/moonshot/moon_fade/run_cell.sh moon_fade_crack '{"hold_s":23400,"stop_bp":2000}' "$E" "moon_fade crack 2023 h23400 s2000"
research/moonshot/moon_fade/grid2.sh
