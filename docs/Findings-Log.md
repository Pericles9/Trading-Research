# Findings Log: moved into the Replay Terminal (2026-12-19)

The findings library lives in the Terminal, not here: one tracked file per finding in `Terminal/replay_terminal/findings/`, written with the agent tool `record_finding`, read with `findings`, and shown on the Backtest page under the **Findings** tab (`/backtest#findings`). Cooper, 2026-12-19: the findings library belongs in the Terminal, and it is kept current as work happens, not written up afterwards.

This file used to hold the first seven entries; they were moved into the library unchanged in substance. It stays only as a pointer. Nothing is closed: a finding's status says what happened on the data tested, and its "not tried" list is where new approaches start. The older numbered-decision register (`docs/Universe-Decisions.md`) is history.
