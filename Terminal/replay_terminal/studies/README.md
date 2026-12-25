# Study collections (the Backtest page's Studies tab)

A folder here is one line of work, shown at `/backtest#studies/<folder>`. **Adding a study is adding one JSON file.** No code changes, and the page picks it up on reload.

## Add a study
1. Save its results where they are tracked by git: a csv under `results/`, or a copy of a Terminal run:
   `.venv/Scripts/python.exe -m Terminal.replay_terminal.backtest.studies export-run squeeze <run hash>` writes `squeeze/data/run_<hash>.csv` (runs under `user/` are not in git).
2. Add `squeeze/NN-short-name.json`. Files show in number order.
3. Run `.venv/Scripts/python.exe -m Terminal.replay_terminal.backtest.studies check squeeze`. It builds every chart and lists anything missing.
4. If the overall answer changed, update `summary` in `collection.json`.
5. If a different version is now the best one, change `best` there (title, study, run, strategy, rules, why, sure). That one entry puts the gold **best so far** mark on the Studies tab, the runs list and the strategy library;
   `check` fails if its study, run and strategy do not belong together. Chart legends say "(best so far)" in their series names, so rename those too.

```json
{"title": "Sell failed breakouts, then buy back", "date": "2026-12-25", "status": "inconclusive",
 "messages": [26],
 "answer": "One or two plain sentences.",
 "done": ["..."], "numbers": ["result [interval] on n trades"], "corrections": ["mistakes, and what replaced them"], "limits": ["..."],
 "findings": ["<finding id>"], "runs": {"<run hash>": "what it is"}, "files": ["research/...", "results/..."],
 "sources": {"mine": {"period": "2023-24", "basis": "ticks", "file": "Terminal/replay_terminal/studies/squeeze/data/run_<hash>.csv", "date": "date", "order": "entry_t", "ret": "net_bp", "unit": "bp", "years": 2}},
 "charts": [{"id": "equity", "kind": "equity", "bet": 0.1, "title": "...", "question": "...", "failure": "what it looks like if the idea is wrong", "filters": "what is in the sample",
             "series": [{"name": "Today's exit", "source": "strategy_ticks"}, {"name": "Buy-back exit", "source": "mine"}]}]}
```

- `status`: supported, not_supported_here, inconclusive, observation, superseded or running.
- `messages`: numbers of Cooper's messages in `conversation.json`. The page quotes them, so a question is never retyped. Without a conversation, give `question` as text.
- `sources`: per-trade files. Shared ones are in `collection.json`. `unit` is `bp`, `percent` or `fraction`; `order` sorts trades within a day; `where` keeps rows by column value; `in` / `not_in` keeps or drops the
  trades of another file, matched on the columns in `match` (ticker and date by default); `warning` is printed under every chart that uses it. A file with 2025 trades is refused.

## Kinds of chart
| kind | shows | needs |
|---|---|---|
| `equity` | the account and its drawdown, one panel per period, with a bet slider | `series`; `bets` takes each series' bet from a csv instead (`file`, `key`, `value`, `where`) |
| `distribution` | every trade | `series` |
| `without_best` | the average after dropping the best trades | `series` |
| `growth` | long-run growth against bet size, and with half the edge | `series`, with `years` in the source |
| `size` | dollars made against position size | `file` with dollars, n, net_all, median_net |
| `intervals` | averages with 95% intervals from a result table (bp) | `parts` |
| `pairs` | one number per item in two periods | two `parts` |

A series can name a `column` to use instead of the source's `ret`. At most five series. Sources with a different period or pricing always get their own panel, starting again at 100. Numbers in a chart come from
its files, never from the JSON.

## The conversation
`scripts/export_conversation.py TRANSCRIPT.jsonl studies/squeeze/conversation.json` copies the messages and closing replies, removes private details and lists gaps. Message numbers stay the same when it is run again on
the same, longer transcript. Corrections to an old message go in `message_notes` in `collection.json`, never into its text. This folder is pushed to GitHub: `tests/test_studies.py` fails if an email address, home folder or token gets in.
