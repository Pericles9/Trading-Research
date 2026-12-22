#!/bin/bash
# moon_fade CLI helper: Replay Terminal agent call from the worktree. Startup re-check of already-installed files is skipped
# (as batch workers do); write_indicator / write_strategy still self-test the file they install.
cd "C:/MomDB/Trading Research/.claude/worktrees/moonshot-signals"
export RT_AGENT_FULL_TIER=1 RT_INDICATOR_SELFTEST=0 RT_STRATEGY_SELFTEST=0
if [ "$2" == "-" ]; then .venv/Scripts/python.exe -m Terminal.replay_terminal.agent call "$1" - ; else .venv/Scripts/python.exe -m Terminal.replay_terminal.agent call "$1" "${2:-{\}}"; fi
