"""Why earlier costs money: buy every listed stock at its first tradable minute (up 50% or 30%, tight), split by whether today's breakout came later that day (hindsight, explanation only).  price_of_early.py SRC OUT mode"""
import sys; sys.path.insert(0, "research/squeeze_early"); from lib import *
D = Data(*sys.argv[1:4]); on = (D.spread < 50) & (D.arm >= CUT); B = trades(D, (D.X.rest.values == 0) & (D.gain >= .5) & on)
for g in (.5, .3):
    t = trades(D, on & (D.gain >= g), first=True); w = t.j.isin(B.j); f = lambda q: f"n {len(q)} mean {q.net.mean():.0f} median {q.net.median():.0f} win {100 * (q.net > 0).mean():.0f}%"
    print(D.mode, f"up {int(g*100)}%: all {f(t)} | breakout came later: {f(t[w])} (today's rule on those days {B.groupby('j').net.sum().reindex(t.j[w]).mean():.0f}) | never came: {f(t[~w])}")
