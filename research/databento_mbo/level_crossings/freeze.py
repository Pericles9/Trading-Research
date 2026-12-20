"""freeze.py : record the hashes of the analysis code, the config and the frozen event lists BEFORE the single 2024 read (artifacts/freeze_manifest.json).
Refuses if any 2024 row file already exists (the final slice must be unread)."""
import datetime
import hashlib
import json
import sys
from pathlib import Path

REPO = Path("E:/Trading Research")
A = REPO / "results/databento_mbo/level_crossings/artifacts"
D = REPO / "research/databento_mbo/level_crossings"
files = [REPO / "config/level_crossings.json", A / "events_S1.json", A / "events_S2.json", A / "events_S3.json"] + [D / n for n in ("lc_lib.py", "lc_analysis.py", "run_tables.py", "run_stage.py", "select_events.py", "test_lc_lib.py")]
existing = [p.name for p in (A / "event_rows").glob("*_2024-*_v*.parquet")]
if existing:
    sys.exit(f"refusing: 2024 rows already exist ({len(existing)}): the final slice has been read")
if list((REPO / "results/databento_mbo/level_crossings/charts").glob("s3*")) or (A / "tables_s3.md").exists():
    sys.exit("refusing: S3 outputs already exist")
man = {"frozen_at": datetime.datetime.now().isoformat(timespec="seconds"), "files": {str(p.relative_to(REPO)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
       "s3_rows_existing_before_freeze": 0}
(A / "freeze_manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
print(json.dumps(man, indent=1))
