#!/bin/bash
# moon_fade: one configuration = dev batch (control 200) then a full-tier batch on the given filter. Args: strategy params_json events_json label [settings_json] [control_reps_full]
S=$1; P=$2; E=$3; L=$4; ST=${5:-'{"fees":"retail","locate_cents":2}'}; CR=${6:-200}
H=research/moonshot/moon_fade/rt.sh
$H start_batch "{\"strategy\":\"$S\",\"params\":$P,\"settings\":$ST,\"events\":{\"kind\":\"dev\"},\"control_reps\":200,\"workers\":3,\"label\":\"$L dev\"}" | tail -1 | .venv/Scripts/python.exe research/moonshot/moon_fade/summ.py "DEV $L"
$H start_batch "{\"strategy\":\"$S\",\"params\":$P,\"settings\":$ST,\"events\":$E,\"control_reps\":$CR,\"workers\":3,\"ack_frozen\":true,\"label\":\"$L\"}" | tail -1 | .venv/Scripts/python.exe research/moonshot/moon_fade/summ.py "FULL $L"
