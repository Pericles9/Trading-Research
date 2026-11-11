"""Paths and constants for the Replay Terminal. Read-only on the dataset; writes only under cache/ and user/."""
from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
REPO = APP_DIR.parents[1]
if str(REPO) not in sys.path:          # so `python -m Terminal.replay_terminal` and tests can import src.data
    sys.path.insert(0, str(REPO))

from src.data.paths import resolve_data_root  # noqa: E402  (env precedence lives in src/data/paths.py)

DATA_ROOT = resolve_data_root()
FILTERED_DIR = DATA_ROOT / "filtered"
FUNDAMENTALS = DATA_ROOT / "fundamentals" / "event_fundamentals.parquet"

CACHE_DIR = APP_DIR / "cache"          # deletable, git-ignored in place
USER_DIR = APP_DIR / "user"            # layouts, annotations, bookmarks (Stage 3+)
EVENTS_CATALOG = CACHE_DIR / "events_catalog.parquet"
DAY_CACHE = CACHE_DIR / "days"

B1 = REPO / "results" / "attention_excursion" / "b1" / "artifacts"
PRIOR_CLOSE = B1 / "t1_prior_close.parquet"
TAU = B1 / "t2_tau.parquet"
CONDITIONS_JSON = REPO / "docs" / "massive_trade_conditions.json"

for _p in (DATA_ROOT, CACHE_DIR):
    if str(_p).upper().startswith("D:"):
        raise RuntimeError(f"refusing to use a path on D: ({_p}) -- CLAUDE.md hard data rule")

ET_NAME = "America/New_York"
ROW_CAP_STEP = 50_000                  # vendor page size: capped days have round row counts (DATA_NOTES s0.4)
