@echo off
rem Launch the Replay Terminal (backend + browser). Uses the repo venv.
cd /d "%~dp0..\.."
".venv\Scripts\python.exe" -m apps.replay_terminal %*
