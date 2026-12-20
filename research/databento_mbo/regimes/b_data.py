"""b_data.py: agent B (level crossings) data layer for the regime re-read.

Loads the level-crossings rows of the frozen event lists S1 (2020-22, develop) and S2 (2023, check) ONLY (S3 = 2024 is never opened; 2025 sealed),
runs the study's own `lc_analysis.prep` (unchanged, h3 skipped: H3 is not used by S4-S6), joins the stage-1 regime labels, applies the stage-2 rulings
(R9 'inside a halt' folded into 'earlier halt'), and caches a compact frame.

    import b_data as D
    df = D.get()           # all rows, both sides, S1+S2, labels joined
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path("E:/Trading Research")
LCDIR = REPO / "research/databento_mbo/level_crossings"
for p in (str(REPO), str(LCDIR)):
    if p not in sys.path:
        sys.path.insert(0, p)
import lc_analysis as A   # noqa: E402  (study code, unchanged)
import lc_lib as L        # noqa: E402

RES = REPO / "results/databento_mbo/regimes"
ART = RES / "artifacts"
CACHE = ART / "b_cache"
LAB = ART / "labels_level_crossings_row.parquet"
SLICES = ("S1", "S2")          # 2020-22, 2023. S3 (2024) is deliberately not in this tuple.
FOLD_HALT = {"inside a halt": "earlier halt (incl. inside a halt)", "earlier halt, not within 5 min of a reopen": "earlier halt (incl. inside a halt)"}


def _sha12(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()[:12]


def load_rows() -> pd.DataFrame:
    parts = []
    for sl in SLICES:
        ev = json.loads((A.ART / f"events_{sl}.json").read_text())
        for e in ev:
            assert int(e["date"][:4]) <= 2023, e
            f = L.OUT / f"{e['ticker']}_{e['date']}_v{L.VERSION}.parquet"
            if not f.exists():
                continue
            d = pd.read_parquet(f)
            if d.empty:
                continue
            d["slice"] = sl
            d["first_seen"] = e["first_seen"]
            d["src"] = e["src"]
            d["src_sha1_now"] = _sha12(f)
            d["row"] = np.arange(len(d))
            parts.append(d)
    raw = pd.concat(parts, ignore_index=True)
    assert raw.year.max() <= 2023
    return raw


def get(force: bool = False) -> pd.DataFrame:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / "b_frame_v1.parquet"
    if f.exists() and not force:
        return pd.read_parquet(f)
    raw = load_rows()
    df = A.prep(raw, h3=False)
    df["g_key"] = df["g"]
    lab = pd.read_parquet(LAB)
    n0 = len(df)
    lab = lab.rename(columns={"first_seen": "first_seen_lab", "slice": "slice_lab", "contact": "contact_lab", "year": "year_lab"})
    df = df.merge(lab, on=["ticker", "date", "g", "side", "P"], how="left", validate="1:1", suffixes=("", "_lab"))
    assert len(df) == n0
    # join checks
    assert df["r5_year"].notna().all(), "unlabelled rows after join"
    assert (df["row"] == df["row_lab"]).all(), "row position mismatch"
    assert (df["contact"] == df["contact_lab"]).all(), "contact flag mismatch"
    assert (df["src_sha1"] == df["src_sha1_now"]).all(), "stale labels: source artifact changed"
    assert (df["first_seen"] == df["first_seen_lab"]).all()
    # ruling 1: fold 'inside a halt' into the second level of the causal R9 label
    for suf in ("g", "c"):
        c = f"r9_halt_{suf}"
        df[c] = df[c].replace(FOLD_HALT)
    keep = [c for c in df.columns if c not in ("row_lab", "g_key")]
    df = df[keep]
    df.to_parquet(f, index=False)
    return df


if __name__ == "__main__":
    d = get(force=True)
    print(d.shape, d.groupby("slice").size().to_dict())
    print(d.groupby("slice").ticker.nunique().to_dict())
