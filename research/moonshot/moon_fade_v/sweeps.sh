#!/bin/bash
# moon_fade_v: latency sweeps on the frozen fade candidates, 2024 (the confirmation year), sequential, 3 workers.
cd "C:/MomDB/Trading Research/.claude/worktrees/moonshot-signals"
H=research/moonshot/moon_fade_v/rt.sh; E='{"kind":"filter","date_from":"2024-01-01","date_to":"2024-12-31"}'; ST='{"fees":"retail","locate_cents":2}'
O='{"hi_min":100,"hold_s":23400}'; C='{"hold_s":23400}'
for S in "moon_fade_open|$O" "moon_fade_crack|$C"; do
  N=${S%%|*}; P=${S#*|}
  for V in '{"kind":"setting","key":"signal_lag_ms","values":[1000,2000,5000]}' '{"kind":"setting","key":"order_latency_ms","values":[1500,3000]}'; do
    $H start_sweep "{\"strategy\":\"$N\",\"vary\":$V,\"params\":$P,\"settings\":$ST,\"events\":{\"kind\":\"dev\"},\"workers\":3,\"label\":\"moon_fade_v latency sweep dev\"}" > /dev/null
    echo "=== $N $V"; $H start_sweep "{\"strategy\":\"$N\",\"vary\":$V,\"params\":$P,\"settings\":$ST,\"events\":$E,\"workers\":3,\"ack_frozen\":true,\"label\":\"moon_fade_v latency sweep 2024\"}" | tail -c 3000; echo
  done
done
echo DONE
