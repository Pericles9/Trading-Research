#!/bin/bash
# moon_fade grid 1 (pre-registered in the moon_fade_crack log): 2023 exit grid + two variants
cd "C:/MomDB/Trading Research/.claude/worktrees/moonshot-signals"
E='{"kind":"filter","date_from":"2023-01-01","date_to":"2023-12-31"}'
for st in 0 2000; do for h in 1800 900 3600 7200; do
 research/moonshot/moon_fade/run_cell.sh moon_fade_crack "{\"hold_s\":$h,\"stop_bp\":$st}" "$E" "moon_fade crack 2023 h$h s$st"
done; done
research/moonshot/moon_fade/run_cell.sh moon_fade_crack '{"hold_s":1800,"stop_bp":0,"hod_age_max":600}' "$E" "moon_fade crack 2023 h1800 s0 age600"
research/moonshot/moon_fade/run_cell.sh moon_fade_crack '{"hold_s":1800,"stop_bp":0,"price_min":3}' "$E" "moon_fade crack 2023 h1800 s0 p3"
