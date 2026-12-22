#!/bin/bash
# moon_fade: 2024 confirmation (once) of the frozen moon_fade_open, then locate 0/5 sensitivities
cd "C:/MomDB/Trading Research/.claude/worktrees/moonshot-signals"
while ps -ef | grep -v grep | grep -q "grid2r.sh"; do sleep 15; done
H=research/moonshot/moon_fade/rt.sh; P='{"hi_min":100,"hold_s":23400}'; E='{"kind":"filter","date_from":"2024-01-01","date_to":"2024-12-31"}'
$H start_batch "{\"strategy\":\"moon_fade_open\",\"params\":$P,\"settings\":{\"fees\":\"retail\",\"locate_cents\":2},\"events\":$E,\"control_reps\":200,\"workers\":3,\"ack_frozen\":true,\"label\":\"moon_fade open CONFIRM 2024 frozen\"}" | tail -1 | .venv/Scripts/python.exe research/moonshot/moon_fade/summ.py "FULL CONFIRM2024 moon_fade open hi100 h23400"
for L in 0 5; do
$H start_batch "{\"strategy\":\"moon_fade_open\",\"params\":$P,\"settings\":{\"fees\":\"retail\",\"locate_cents\":$L},\"events\":{\"kind\":\"dev\"},\"control_reps\":0,\"workers\":3}" > /dev/null
$H start_batch "{\"strategy\":\"moon_fade_open\",\"params\":$P,\"settings\":{\"fees\":\"retail\",\"locate_cents\":$L},\"events\":$E,\"control_reps\":0,\"workers\":3,\"ack_frozen\":true,\"label\":\"moon_fade open 2024 locate $L\"}" | tail -1 | .venv/Scripts/python.exe research/moonshot/moon_fade/summ.py "FULL OPENSENS2024 locate$L moon_fade open hi100 h23400"
done
