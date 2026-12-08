import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import pytest
from Terminal.replay_terminal.day_store import DayStore
from Terminal.replay_terminal import models as _MD

# The tests never see the fitted models of this machine (user/models/): a real fit becomes a model_<id> indicator, self-tested again on every registry reload, which is slow and ties the
# results to whatever was last fitted. Set at import, because some tests list the indicators while they are collected. Tests that fit a model point it at their own folder.
_MD.ART = Path(__file__).resolve().parent / "_no_fitted_models"          # never created


@pytest.fixture(scope="session")
def store():
    return DayStore(max_days=8, use_disk_cache=False)


@pytest.fixture(scope="session")
def duck():
    from src.data.db import get_connection
    return get_connection(read_only=True)   # read-only oracle: DuckDB includes the repair rows
