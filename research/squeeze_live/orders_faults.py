"""PLAN_order_code.md, test 2: `orders_faults.py SEED0 COUNT` = COUNT simulated afternoons (15:40 to 16:02, half a second a step) with faults, judged on the pretend broker's books. Prints the tally by fault and every failure with
its seed; `orders_faults.py show SEED` replays one with its log."""
import collections
import json
import os
import sys
import time

sys.path.insert(0, os.getcwd())
import numpy as np

from Terminal.replay_terminal.live.orders import CLOSE, FLAT, Orders
from Terminal.replay_terminal.live.pretend_broker import Pretend
from Terminal.replay_terminal.live.squeeze_signal import Signal

MIN, STEP, T0 = 60_000.0, 500.0, 700 * 60_000.0
KINDS = ("reject_buy", "reject_sell", "reject_stop", "pieces", "lose", "double", "no_answer", "down", "no_data", "halt", "halt_close", "restart", "restart_unsaved")
NUMBER = {"reject_buy": (1, 3), "reject_sell": (1, 7), "reject_stop": (1, 7), "pieces": (2, 6)}      # how many; the others last this many seconds
SECONDS = {"lose": (5, 120), "double": (60, 900), "no_answer": (5, 60), "down": (5, 180), "no_data": (10, 300), "halt": (300, 306), "restart": (1, 40), "restart_unsaved": (1, 40)}


def afternoon(seed, log=None):
    """(faults, failures, seconds uncovered while the connection was down, trades)"""
    r = np.random.default_rng(seed)
    n = int(22 * MIN / STEP)
    vol = r.choice([0.002, 0.006, 0.012])
    mid = 5.0 * np.exp(np.cumsum(r.normal(0, vol, n) + (r.random(n) < 0.0005) * r.choice([-0.35, 0.3], n)))
    spr = np.maximum(0.01, np.round(mid * r.choice([0.002, 0.01]), 2))
    bid = np.maximum(np.round(mid - spr / 2, 2), 0.02)
    ask = np.round(bid + spr, 2)
    sig_t = T0 + float(r.integers(10, 400)) * 1000.0
    k = int(r.choice([0, 1, 2], p=[0.05, 0.45, 0.5]))
    faults = []
    for f in r.choice(KINDS, k, replace=False):
        near = r.random() < 0.5                                # half of them at the moments that matter
        at = float(r.choice([sig_t, sig_t + 500, sig_t + 1000, FLAT - 1000, FLAT, FLAT + 500])) if near else float(r.uniform(sig_t - 5_000, FLAT + 60_000))
        at = T0 + np.floor((at - T0) / STEP) * STEP
        if f in NUMBER:
            faults.append((str(f), at, int(r.integers(*NUMBER[f]))))
        elif f == "halt_close":
            faults.append((str(f), min(at, FLAT + 60_000), None))
        else:
            faults.append((str(f), at, float(r.integers(*SECONDS[f])) * 1000.0))
    pauses = [(a, CLOSE + 1e9 if f == "halt_close" else a + d) for f, a, d in faults if f.startswith("halt")]
    halted = lambda _, now: any(a <= now < b for a, b in pauses)
    ix = lambda now: min(n - 1, max(0, int((now - T0) // STEP)))
    b = Pretend(lambda _, now: (float(bid[ix(now)]), float(ask[ix(now)])), halted)
    write = (lambda **k: log.append(k)) if log is not None else None
    om, dead_until, saved, was_halted = Orders(b, write), -1.0, None, False
    om.recover(T0)
    signals, naked, worst, exempt, bad, lowest, sent = [sig_t, sig_t + 240_000.0], 0.0, 0.0, 0.0, [], 0, 0
    for i in range(n):
        now = T0 + i * STEP
        on = lambda name: any(f == name and a <= now < a + d for f, a, d in faults if f in SECONDS)
        for f, a, d in faults:
            if f in NUMBER and a == now:
                b.faults[f] = d
            if f.startswith("restart") and a == now and om is not None:
                saved = json.loads(json.dumps(om.state())) if f == "restart" else None
                om, dead_until = None, now + d
        for f in ("lose", "double", "no_answer", "down"):
            b.faults[f] = on(f)
        b.advance(now)
        if om is None and now >= dead_until:
            fresh = Orders(b, write, prefix=f"r{i}-")
            if fresh.recover(now, saved):
                om, was_halted = fresh, False
        msgs = b.messages()                                    # what comes while we are off is gone
        h = halted("A", now)
        if om is not None:
            if h != was_halted:
                (om.halt if h else om.resume)("A", now)
                was_halted = h
            for s in msgs:
                om.update(s, now)
            if not on("no_data"):
                om.heard(now)
                if not h:
                    om.quote("A", now, float(bid[i]), float(ask[i]))
            if signals and now >= signals[0]:
                signals.pop(0)
                sent += om.signal(Signal("A", 0, 0, 0, 0, 0, 0), now)
            om.tick(now)
            for s in b.messages():
                om.update(s, now)
        held = b.held.get("A", 0)
        lowest = min(lowest, held)
        if b.uncovered("A") > 0 and now < CLOSE:
            if b.faults["down"]:
                exempt += STEP
            else:
                naked += STEP
                worst = max(worst, naked)
        else:
            naked = 0.0
    if worst > 60_000:
        bad.append(f"{worst / 1000:.0f} s without a stop or a sale")
    if lowest < 0:
        bad.append(f"sold {-lowest} shares not held")
    buys = [s for s in b.book.values() if s.side == "buy"]
    if len(buys) > sent or any(s.filled > s.qty for s in buys):
        bad.append("bought more than ordered")
    if b.held.get("A", 0) > 0 and not halted("A", CLOSE - STEP):      # still halted in the last half second: it ran into the close
        bad.append(f"{b.held['A']} shares after the close")
    return faults, bad, exempt, worst, len([1 for s in buys if s.filled])


if __name__ == "__main__":
    if sys.argv[1] == "show":
        out = []
        print(afternoon(int(sys.argv[2]), out))
        for x in out:
            print({k: (round((v - T0) / 1000, 1) if k == "now" else v) for k, v in x.items()})
        sys.exit()
    s0, n, t0 = int(sys.argv[1]), int(sys.argv[2]), time.time()
    tally, trades, exempt, worst, fails = collections.Counter(), 0, [], [], []
    for seed in range(s0, s0 + n):
        f, bad, ex, w, tr = afternoon(seed)
        for x in f or [("none", 0, 0)]:
            tally[x[0]] += 1
        trades += tr
        exempt.append(ex)
        worst.append(w)
        if bad:
            fails.append((seed, [x[0] for x in f], bad))
    print(f"afternoons {n} (seeds {s0} to {s0 + n - 1}) | buys filled {trades} | failures {len(fails)} | longest uncovered {max(worst) / 1000:.1f} s, over 10 s in {sum(w > 10_000 for w in worst)}"
          f" | uncovered while the connection was down: {sum(e > 0 for e in exempt)} afternoons, longest {max(exempt) / 1000:.0f} s | {dict(tally)} | {time.time() - t0:.0f} s")
    for x in fails[:12]:
        print("  FAILED", x)
