"""Replay equivalence of the strategies on REAL dev-sample events. The load-time self-test runs on a synthetic tape, where some ports never trade; this runs the same check where they do.

    python Terminal/replay_terminal/scripts/backtest_ports_check.py [strategy_id ...]        (exit 1 on any difference)

For each strategy: take dev events where the full run traded and cut the tape at clocks around the first trade (just after the entry, mid-hold, just before and just after the exit, and ten minutes later);
the cut run's trades must equal the full run's up to the clock (selftest.equivalence)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from Terminal.replay_terminal import backtest as B                                # noqa: E402
from Terminal.replay_terminal.backtest import selftest as ST                      # noqa: E402
from Terminal.replay_terminal.backtest.engine import Settings                    # noqa: E402
from Terminal.replay_terminal.backtest.events import dev_sample                   # noqa: E402
from Terminal.replay_terminal.backtest.runner import run_event                    # noqa: E402
from Terminal.replay_terminal.plotting.load import Loader                         # noqa: E402

IDS = sys.argv[1:] or ["epg_momentum", "epg_rapid", "scanner_vwap", "alpha_momentum_v5", "bivariate_momentum", "phase4_baseline", "participation_exit", "absolute_floor_gate", "hawkes_gate3"]
N_EVENTS, LAGS = 4, (500.0,)


def main():
    B.all_strategies()
    L = Loader()
    ev = dev_sample()
    print("dev events:", len(ev), flush=True)
    bad_total = 0
    for sid in IDS:
        s = B.get(sid)
        t0 = time.time()
        done = checked = bad = 0
        for e in ev:
            if done >= N_EVENTS:
                break
            try:
                src, ctx = L.source(e["ticker"], e["date"], s.sessions_back)
                st = Settings.from_dict({"step_s": 5.0, **s.settings, "signal_lag_ms": LAGS[0]})
                full = run_event(src, s, None, st, context=ctx)
            except Exception as ex:                                                  # noqa: BLE001
                print(f"  {sid} {e['ticker']} {e['date']}: CRASH {type(ex).__name__}: {ex}", flush=True)
                bad += 1
                continue
            tr = [t for t in full["trades"] if t.get("entry_t") is not None]
            if not tr:
                continue
            done += 1
            t = tr[0]
            ex_t = t.get("exit_t") or (t["entry_t"] + 120_000.0)
            clocks = sorted({t["entry_t"] + 1_000.0, (t["entry_t"] + ex_t) / 2.0, ex_t - 1_000.0, ex_t + 1_000.0, ex_t + 600_000.0})
            for ck in clocks:
                cut = run_event(src, s, None, st, context=ctx, clock_ms=ck)
                d = ST.equivalence(cut, full, ck)
                checked += 1
                if d:
                    bad += 1
                    print(f"  {sid} {e['ticker']} {e['date']} clock {ck:.0f}: {d[0]}", flush=True)
        print(f"{'PASS' if not bad else 'FAIL'} {sid}: {done} events with trades, {checked} cuts, {bad} differences, {time.time() - t0:.0f}s", flush=True)
        bad_total += bad
    print("ALL DONE, differences:", bad_total, flush=True)
    return 1 if bad_total else 0


if __name__ == "__main__":
    sys.exit(main())
