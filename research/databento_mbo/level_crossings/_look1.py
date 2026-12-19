import sys, time
sys.path.insert(0, "E:/Trading Research/research/databento_mbo/level_crossings")
import numpy as np, pandas as pd
import lc_lib as L, lc_analysis as A
t = time.time()
df = A.prep(A.load(["S1"], subset="dev"))
print("prep s", round(time.time() - t, 1))
print(A.excl_counts(df))
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
d = df[df.side == 1]
print(A.excl_counts(d))
t, md = A.table_by_bin(d, "H1_bin", A.H1_LABELS)
print(md)
