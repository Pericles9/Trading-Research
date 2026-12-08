@echo off
rem Launch the Replay Terminal (backend + browser). Uses the repo venv.
cd /d "%~dp0..\.."
rem Agents calling this server over HTTP may start full-tier runs when they judge it necessary (Cooper, 2026-12-07; AGENTS.md section 3). Remove the line to switch it off.
set RT_AGENT_FULL_TIER=1
".venv\Scripts\python.exe" -m Terminal.replay_terminal %*
