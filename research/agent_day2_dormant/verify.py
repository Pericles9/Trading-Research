"""Independent re-implementation of C1 / C2 (PREREG.md), written from the rule text and not from run_candidate.py's code: pandas on the raw parquet, no shared helpers.
usage: python verify.py RUN_all.csv EVENTS.parquet N SEED     compares N random events plus every C1 / C2 trade."""
import sys, glob, os, numpy as np, pandas as pd, exchange_calendars as xc
sys.path.insert(0, r"E:\Trading Research")
from Terminal.replay_terminal.indicators._feed import FILL_ALLOWED_CODES as OKC
cal = xc.get_calendar("XNYS"); D = r"E:\Trading Research\data\filtered"
def load(folder, kind, cols):
    assert folder.rsplit("_", 2)[1] < "2025"
    L = []
    for f in sorted(glob.glob(rf"{D}\{folder}\{kind}*.parquet")):
        d = pd.read_parquet(f); L.append(d.reindex(columns=cols))
    d = pd.concat(L).sort_values("sip_timestamp", kind="stable"); d["et"] = pd.to_datetime(d.sip_timestamp, unit="ns", utc=True).dt.tz_convert("America/New_York"); return d
def check(tk, date, folder):
    s0 = cal.date_to_session(date); S = cal.sessions_window(s0, -4); n = cal.next_session(s0)
    t = load(folder, "trades", ["sip_timestamp", "participant_timestamp", "price", "size", "conditions"])
    p = t.participant_timestamp.fillna(0); t = t[(p <= 0) | ((t.sip_timestamp - p).abs() <= 1e10)]
    ok = t.conditions.map(lambda c: True if c is None or (np.isscalar(c) and pd.isna(c)) else set(map(int, c)) <= set(OKC) and (41 not in c or 14 in c)); t = t[ok.astype(bool)]
    def rth(s):
        a = pd.Timestamp(f"{s.date()} 09:30", tz="America/New_York"); b = cal.session_close(s).tz_convert("America/New_York"); return t[(t.et >= a) & (t.et < b)]
    dv = [float((x.price * x["size"]).sum()) for x in map(rth, S)]; r0 = rth(S[3]); rm = rth(S[2])
    if dv[3] < 30e6 or dv[3] / (np.mean(dv[:3]) + 1) < 10: return (False, False, np.nan)
    c0 = r0.price.iloc[-1]; gain = c0 / rm.price.iloc[-1] - 1 if len(rm) else np.nan
    q = load(folder, "quotes", ["sip_timestamp", "bid_price", "ask_price"]); q = q[(q.bid_price > 0) & (q.ask_price > q.bid_price) & (q.et.dt.date == n.date()) & (q.et.dt.hour >= 4) & (q.et.dt.hour < 20)]
    at = lambda ts: q[q.et <= ts].iloc[-1] if (q.et <= ts).any() else None
    ten = pd.Timestamp(f"{n.date()} 10:00", tz="America/New_York"); one = pd.Timedelta(seconds=1); e = at(ten + one); m = at(ten); x1 = rth(n); pre = x1[x1.et < ten]
    if e is None or m is None or pre.empty: return (False, False, np.nan)
    sp = [at(ten - pd.Timedelta(minutes=k)) for k in range(30)]; sp = np.median([(a.ask_price - a.bid_price) / (a.ask_price + a.bid_price) * 2e4 for a in sp if a is not None])
    r = (m.bid_price + m.ask_price) / 2 / c0 - 1; quiet = float((pre.price * pre["size"]).sum()) / dv[3]
    com = sp < 100 and gain <= 1 and r > -.2 and (ten + one - e.et) <= 60 * one and (ten - pre.et.iloc[-1]) <= 300 * one
    out = cal.session_close(n).tz_convert("America/New_York") - 119 * one; x = at(out)
    if (out - x.et) > 60 * one and (q.et > out).any(): x = q[q.et > out].iloc[0]
    fee = .013 + .0000278 * x.bid_price + .000166
    return (bool(com and dv[3] / (np.mean(dv[:3]) + 1) >= 30 and r <= 0), bool(com and quiet <= .025), (x.bid_price - e.ask_price - fee) / e.ask_price * 1e4)
if __name__ == "__main__":
    A = pd.read_csv(sys.argv[1]); E = pd.read_parquet(sys.argv[2]).set_index(["ticker", "date"]).folder
    pick = pd.concat([A[A.C1 | A.C2], A[~(A.C1 | A.C2)].sample(int(sys.argv[3]), random_state=int(sys.argv[4]))]); bad = err = 0; gap = []
    for _, a in pick.iterrows():
        try: c1, c2, net = check(a.ticker, a.event_date, E[(a.ticker, a.event_date)])
        except Exception as ex: err += 1; print("error", a.ticker, a.event_date, type(ex).__name__, str(ex)[:80], "| run status", a.status); continue
        if (c1, c2) != (a.C1, a.C2): bad += 1; print("flag mismatch", a.ticker, a.event_date, (c1, c2), (a.C1, a.C2))
        elif a.C1 or a.C2: gap.append(abs(net - a.net_bp))
    print(f"checked {len(pick)}: flag mismatches {bad}, errors {err}, trades priced {len(gap)}, largest net_bp gap {max(gap) if gap else float('nan'):.6f}")
