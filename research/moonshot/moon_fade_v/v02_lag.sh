#!/bin/bash
# moon_fade_v: latency sensitivity of the two frozen 2024 confirmations, on the events each traded (start_sweep from the CLI does not wait, so one batch per point)
cd "C:/MomDB/Trading Research/.claude/worktrees/moonshot-signals"
H=research/moonshot/moon_fade/rt.sh
for S in moon_fade_open moon_fade_crack; do
  if [ $S == moon_fade_open ]; then P='{"hi_min":100,"hold_s":23400}'; else P='{"hold_s":23400}'; fi
  EV=$(.venv/Scripts/python.exe -c "import json;print(json.dumps(json.load(open('research/moonshot/moon_fade_v/sw_${S}_signal_lag_ms.json'))['events']))")
  for ST in '"signal_lag_ms":1000' '"signal_lag_ms":2000' '"signal_lag_ms":5000' '"order_latency_ms":1500' '"signal_lag_ms":500'; do
    SET="{\"fees\":\"retail\",\"locate_cents\":2,$ST}"
    $H start_batch "{\"strategy\":\"$S\",\"params\":$P,\"settings\":$SET,\"events\":{\"kind\":\"dev\"},\"control_reps\":0,\"workers\":3}" > /dev/null 2>&1
    .venv/Scripts/python.exe - "$S" "$P" "$SET" <<PY > research/moonshot/moon_fade_v/_a.json
import json,sys
ev=json.load(open('research/moonshot/moon_fade_v/sw_'+sys.argv[1]+'_signal_lag_ms.json'))['events']
print(json.dumps({"strategy":sys.argv[1],"params":json.loads(sys.argv[2]),"settings":json.loads(sys.argv[3]),"events":ev,"control_reps":0,"workers":3,"ack_frozen":True,"label":"moon_fade_v "+sys.argv[1]+" 2024 traded events "+sys.argv[3]}))
PY
    R=$($H start_batch - < research/moonshot/moon_fade_v/_a.json 2>/dev/null | tail -1)
    echo "$S $ST :: $(echo "$R" | .venv/Scripts/python.exe -c "import json,sys;d=json.load(sys.stdin)['result'];print(json.dumps(d)[:600])" 2>&1)" >> research/moonshot/moon_fade_v/lag.log
  done
done
echo DONE >> research/moonshot/moon_fade_v/lag.log
