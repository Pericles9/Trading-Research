"""Freeze the event list of the resting-order study (config/resting_orders.json 'slices'). Run once; writes artifacts/event_list.json with its sha256.
Rule: sample_ranked_351c968555.parquet rows, year <= 2024, raw file present at freeze time, over_ticker_cap False, heavy_tail False, ordered by key
(the 50 dev-v3 events carry key -1 and come first); stage2 = first 300 of 2020-22, stage3 = first 120 of 2023, stage4 = first 120 of 2024.
stage1 = dev-v3 events of 2020-22 only (a subset of stage2). 2025 never enters."""
import glob, hashlib, json, os
import pandas as pd

ROOT = "E:/Trading Research"
OUT = f"{ROOT}/results/databento_mbo/resting_orders/artifacts/event_list.json"


def main():
    s = pd.read_parquet(f"{ROOT}/results/databento_mbo/artifacts/sample_ranked_351c968555.parquet")
    s["date"] = s["date"].astype(str).str[:10]
    files = {os.path.basename(f).replace(".mbo.csv.zst", "") for f in glob.glob(f"{ROOT}/data/databento_mbo/raw_csv_zst/*.zst")}
    s["has"] = (s.ticker + "_" + s.date).isin(files)
    pool = s[(s.year <= 2024) & s.has & ~s.over_ticker_cap.astype(bool) & ~s.heavy_tail.astype(bool)].sort_values(["key", "rank"])
    out = {"frozen": "2026-12-15", "n_files_on_disk_at_freeze": len(files), "pool_rows": int(len(pool))}
    def pick(years, k):
        d = pool[pool.year.isin(years)].head(k)
        return [{"ticker": r.ticker, "date": r.date, "year": int(r.year), "first_seen": bool(r.first_seen), "dev_v3": bool(r.dev_v3), "key": float(r.key)} for r in d.itertuples()]
    out["stage2"] = pick([2020, 2021, 2022], 300)
    out["stage1"] = [e for e in out["stage2"] if e["dev_v3"]]
    out["stage3"] = pick([2023], 120)
    out["stage4"] = pick([2024], 120)
    body = json.dumps(out, sort_keys=True)
    out["sha256"] = hashlib.sha256(body.encode()).hexdigest()
    json.dump(out, open(OUT, "w"), indent=1)
    for st in ("stage1", "stage2", "stage3", "stage4"):
        L = out[st]
        print(st, "events", len(L), "tickers", len({e["ticker"] for e in L}), "first_seen", sum(e["first_seen"] for e in L), "by year", pd.Series([e["year"] for e in L]).value_counts().sort_index().to_dict())
    print("sha256", out["sha256"], "pool", len(pool), "files", len(files))

if __name__ == "__main__":
    main()
