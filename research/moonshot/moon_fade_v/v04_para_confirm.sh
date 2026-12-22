#!/bin/bash
# moon_fade_v: one 2024 read of each of the two moon_fade_para 2023 cells, frozen as run in 2023 (never confirmed by the originating agent). Both reported.
cd "C:/MomDB/Trading Research/.claude/worktrees/moonshot-signals"
while ps -ef | grep -v grep | grep -q "v02_lag.sh"; do sleep 15; done
H=research/moonshot/moon_fade/rt.sh; E='{"kind":"filter","date_from":"2024-01-01","date_to":"2024-12-31"}'
for P in '{"r_min":0.15,"hold_s":1800}' '{"r_min":0,"vwap_min":30,"hold_s":1800}'; do
  R=$($H start_batch "{\"strategy\":\"moon_fade_para\",\"params\":$P,\"settings\":{\"fees\":\"retail\",\"locate_cents\":2},\"events\":$E,\"control_reps\":200,\"workers\":3,\"ack_frozen\":true,\"label\":\"moon_fade_v para CONFIRM 2024 $P\"}" 2>/dev/null | tail -1)
  echo "$P :: $(echo "$R" | .venv/Scripts/python.exe -c "import json,sys;d=json.load(sys.stdin)['result'];print(d['run_hash'])" 2>&1)" >> research/moonshot/moon_fade_v/para.log
done
echo DONE >> research/moonshot/moon_fade_v/para.log
