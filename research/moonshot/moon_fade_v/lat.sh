#!/bin/bash
# moon_fade_v: latency robustness of the frozen fade shorts on 2024 (the confirmation year): one dev batch then one full batch per setting (start_sweep's dev runs
# did not satisfy the full-tier check). control_reps 0. Sequential, 3 workers.
cd "C:/MomDB/Trading Research/.claude/worktrees/moonshot-signals"
H=research/moonshot/moon_fade_v/rt.sh; E='{"kind":"filter","date_from":"2024-01-01","date_to":"2024-12-31"}'
run() {  # strategy params settings label
  $H start_batch "{\"strategy\":\"$1\",\"params\":$2,\"settings\":$3,\"events\":{\"kind\":\"dev\"},\"control_reps\":0,\"workers\":3,\"label\":\"moon_fade_v $4 dev\"}" > /dev/null
  $H start_batch "{\"strategy\":\"$1\",\"params\":$2,\"settings\":$3,\"events\":$E,\"control_reps\":0,\"workers\":3,\"ack_frozen\":true,\"label\":\"moon_fade_v $4\"}" | tail -1 | \
    .venv/Scripts/python.exe -c "import json,sys; d=json.load(sys.stdin); r=d.get('result',d); c=r.get('config',{}); s=r.get('summary',{}); ci=s.get('net_bp_ci_by_ticker',{});
print('$4', c.get('run_hash'), 'n',s.get('n'),'tk',s.get('n_tickers'),'mean',round(s.get('net_bp',{}).get('mean',float('nan'))),'CI',[round(ci.get('lo',0)),round(ci.get('hi',0))],'pnl',round(s.get('total_pnl_usd',0)),'win',round(s.get('win_rate',{}).get('share',0),3)) if c else print('$4 ERR', str(d)[:300])"
}
O='{"hi_min":100,"hold_s":23400}'; C='{"hold_s":23400}'
run moon_fade_open "$O" '{"fees":"retail","locate_cents":2,"signal_lag_ms":2000}' "open lag2000"
run moon_fade_crack "$C" '{"fees":"retail","locate_cents":2,"signal_lag_ms":2000}' "crack lag2000"
run moon_fade_open "$O" '{"fees":"retail","locate_cents":2,"signal_lag_ms":5000}' "open lag5000"
run moon_fade_open "$O" '{"fees":"retail","locate_cents":2,"order_latency_ms":1500}' "open lat1500"
run moon_fade_crack "$C" '{"fees":"retail","locate_cents":2,"signal_lag_ms":5000}' "crack lag5000"
run moon_fade_crack "$C" '{"fees":"retail","locate_cents":2,"order_latency_ms":1500}' "crack lat1500"
run moon_fade_open "$O" '{"fees":"retail","locate_cents":2,"signal_lag_ms":1000}' "open lag1000"
echo DONE
