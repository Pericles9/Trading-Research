#!/bin/bash
# moon_fade_v CLI helper (verifier). Runs the Replay Terminal agent CLI from the worktree.
cd "C:/MomDB/Trading Research/.claude/worktrees/moonshot-signals"
export RT_AGENT_FULL_TIER=1 RT_INDICATOR_SELFTEST=0 RT_STRATEGY_SELFTEST=0   # skip only the startup re-check of already-installed files (batch workers skip it too); writes still self-test
if [ "$2" == "-" ]; then .venv/Scripts/python.exe -m Terminal.replay_terminal.agent call "$1" - ; else .venv/Scripts/python.exe -m Terminal.replay_terminal.agent call "$1" "${2:-{\}}"; fi
