import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import pytest
from Terminal.replay_terminal.day_store import DayStore


@pytest.fixture(scope="session")
def store():
    return DayStore(max_days=8, use_disk_cache=False)


@pytest.fixture(scope="session")
def duck():
    from src.data.db import get_connection
    return get_connection(read_only=True)   # read-only oracle: DuckDB includes the repair rows
