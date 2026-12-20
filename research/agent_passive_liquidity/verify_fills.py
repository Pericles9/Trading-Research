"""Independent brute-force check of TT entry fills and the xp_1t_60_0 passive exit, written without reusing pl_sim's fill code."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, r"E:/Trading Research"); sys.path.insert(0, r"E:/Trading Research/research/agent_passive_liquidity")
import pl_an as A
from Terminal.replay_terminal.plotting.load import Loader
from Terminal.replay_terminal import halts as HLT
from Terminal.replay_terminal.day_store import session_window
L = Loader()
rows, fills = A.load(sys.argv[1] if len(sys.argv) > 1 else "dev50_t2")
f = fills[(fills.fill=="TT")].sample(250, random_state=7)
bad = 0; cache = {}
for _, x in f.iterrows():
    key = (x.ticker, x.date)
    if key not in cache:
        day = L.app.store.get(*key); hs = [h for h in L.app.halts_for(*key) if h.excluded]
        cache = {key: (day, hs)}
    day, hs = cache[key]
    t = day.trades.cols; q = day.quotes.cols
    _, _, t4, _ = session_window(x.date); rth = (t4 + int(5.5*3600e9), t4 + 12*3600*10**9)
    timely = HLT.timely_trades(t, rth)
    rr = rows[(rows.ticker==x.ticker)&(rows.date==x.date)&(rows.r==x.r)].iloc[0]
    tl = t4 + int(round(rr.t_ms*1e6)) + 500_000_000
    tend = tl + 300*10**9
    for h in hs:
        if tl < h.start_ns <= tend: tend = h.start_ns
    def qual(i, after):
        c = int(t["cond"][i]); codes = {k for k in range(64) if (c>>k)&1}
        if not codes <= {14, 37, 41}: return False
        if 41 in codes and 14 not in codes: return False
        if i in day.trades.spill: return False
        if not timely[i] or t["size"][i] <= 0 or t["exch"][i] == 4: return False
        if t["pts"][i] > 0 and t["pts"][i] < after: return False
        for h in hs:
            if h.start_ns <= t["ts"][i] <= h.end_ns: return False
        return True
    t1 = None; v60 = 0.0
    i = np.searchsorted(t["ts"], tl, "right")
    while i < t["ts"].size and t["ts"][i] <= tend:
        if t["price"][i] <= x.P - x.tick/2 and qual(i, tl):
            if t1 is None: t1 = t["ts"][i]
            if t["ts"][i] <= min(tl + 60*10**9, tend): v60 += t["size"][i]
        i += 1
    ok1 = t1 is not None and abs((t1 - tl)/1e9 - x.delay_s) < 1e-6 and abs(v60 - x.v_60) < 1e-6
    # passive exit xp_1t_60_0: post at t1+0.5s at P+tick, window to t1+60s+0.5s (no stop)
    Ax = round(x.P + x.tick, 6); ta = t1 + 500_000_000; te = t1 + 60*10**9 + 500_000_000
    jq = np.searchsorted(q["ts"], ta, "right") - 1
    while jq >= 0 and not (q["bid"][jq] > 0 and q["ask"][jq] >= q["bid"][jq]): jq -= 1
    mkt = jq >= 0 and q["bid"][jq] >= Ax - x.tick/2
    va = 0.0; ta1 = None
    if not mkt:
        i = np.searchsorted(t["ts"], ta, "right")
        while i < t["ts"].size and t["ts"][i] <= te:
            if t["price"][i] >= Ax + x.tick/2 and qual(i, ta):
                va += t["size"][i]; ta1 = ta1 or t["ts"][i]
            i += 1
    ok2 = (mkt == bool(x.xp_1t_60_0_mkt)) and (mkt or abs(va - x.xp_1t_60_0_va) < 1e-6)
    if not (ok1 and ok2):
        bad += 1
        if bad <= 8: print("MISMATCH", x.ticker, x.date, x.entry, "sim", x.delay_s, x.v_60, x.xp_1t_60_0_va, x.xp_1t_60_0_mkt, "| brute", None if t1 is None else (t1-tl)/1e9, v60, va, mkt)
print(f"checked {len(f)}, mismatches {bad}")
