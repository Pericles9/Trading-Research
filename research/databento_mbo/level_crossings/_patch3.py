p = "research/databento_mbo/level_crossings/lc_lib.py"
s = open(p, encoding="utf-8").read()
s = s.replace("VERSION = 1\nOUT", "VERSION = 2\nOUT")
old = '''        return np.where(ok, 0.5 * (b + a), np.nan), np.where(j >= 0, a, np.nan)'''
new = '''        return np.where(ok, 0.5 * (b + a), np.nan), np.where(j >= 0, a, np.nan), np.where(j >= 0, b, np.nan)'''
assert old in s
s = s.replace(old, new)
old = '''        nm_mid, nask = D.nasdaq_mid_at(ts_c)
        df.loc[df.index[cidx], "qdev_bp"] = (nm_mid / mc - 1.0) * 1e4
        df.loc[df.index[cidx], "nasdaq_ask"] = nask'''
new = '''        nm_mid, nask, nbid = D.nasdaq_mid_at(ts_c)
        df.loc[df.index[cidx], "qdev_bp"] = (nm_mid / mc - 1.0) * 1e4
        df.loc[df.index[cidx], "nasdaq_ask"] = nask
        df.loc[df.index[cidx], "nasdaq_bid"] = nbid'''
assert old in s
s = s.replace(old, new)
old = '''        df.loc[df.index[cidx], "round"] = is_round(sub.P.values)\n'''
assert old in s
s = s.replace(old, "")
old = '''    df["lat_s"] = lat_s'''
new = '''    df["round"] = is_round(df.P.values)
    df["lat_s"] = lat_s'''
assert old in s
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("patched3")
