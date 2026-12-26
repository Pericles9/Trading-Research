"""Cache the frozen watchlist score of every eligible minute (2020-22 out of fold, 2023-24 frozen model), reusing research/squeeze_stars/watchlist.py unchanged.  prep.py SRC_DIR OUT_DIR dev|read"""
import sys, io, contextlib, numpy as np, pandas as pd
D, O, MODE = sys.argv[1:4]; src = open("research/squeeze_stars/watchlist.py", encoding="utf8").read(); ns = {}; sys.argv = ["watchlist.py", D, MODE]
exec(compile(src[:src.index("@nb.njit")], "head", "exec"), ns)
X = ns["X"].copy(); X["score"] = ns["s"]; X["arm"] = ns["arm"]; X.to_parquet(f"{O}/x_{MODE}.parquet"); print(MODE, X.shape, "events", X.i.nunique())
