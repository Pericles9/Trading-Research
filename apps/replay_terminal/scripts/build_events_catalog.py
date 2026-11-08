"""Materialize momentum_events_canonical ONCE into the app's own cache (read-only on the DB).

The canonical view contains SELECT DISTINCT over filtered_trades/filtered_quotes (~8.7B rows), so
it must never be queried live. Rebuilding this takes several minutes; the cache can be deleted
and rebuilt at any time.
"""
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.data.db import get_connection

out = Path(__file__).resolve().parents[1] / "cache" / "events_catalog.parquet"
tmp = out.with_suffix(".tmp.parquet")
con = get_connection(read_only=True)
t = time.time()
con.execute(f"COPY (SELECT * FROM momentum_events_canonical) TO '{tmp.as_posix()}' (FORMAT PARQUET)")
tmp.replace(out)
print("built", out, round(time.time() - t, 1), "s")
