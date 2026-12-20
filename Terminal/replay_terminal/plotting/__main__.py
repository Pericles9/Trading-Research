"""Command line for the relationship plots.

    python -m Terminal.replay_terminal.plotting views
    python -m Terminal.replay_terminal.plotting MLGO:2024-02-08 regplot x=hawkes_excitation "y=fwd(price,60)" session=rth fits=ols,theilsen fan=true
    python -m Terminal.replay_terminal.plotting MLGO:2024-02-08,HKIT:2024-02-08 binned x=kalman_intensity "y=ret(price,30)" bins=8 step=10 lag=500
Options are key=value; a list is written with commas (fits=ols,theilsen) or semicolons for expressions (vars="rsi_bars;hawkes_excitation"). Output: Terminal/replay_terminal/user/charts/."""
import sys

from . import VIEWS, plot


def _val(s: str):
    if s.lower() in ("true", "false"):
        return s.lower() == "true"
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        return s


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "views":
        for n, v in sorted(VIEWS.items()):
            print(f"{n:9s} {v['question']}\n          options: {', '.join(v['defaults'])}\n          {v['doc'].splitlines()[0] if v['doc'] else ''}")
        return 0
    if len(argv) < 2:
        print("usage: plotting <TICKER:DATE[,TICKER:DATE...]> <view> key=value ...")
        return 2
    events = [tuple(e.split(":")) for e in argv[0].split(",")]
    view, kw = argv[1], {}
    for a in argv[2:]:
        k, _, v = a.partition("=")
        kw[k] = _val(v)
    for k_, a_ in (("step", "step_s"), ("lag", "lag_ms")):
        if k_ in kw:
            kw[a_] = kw.pop(k_)
    if "range" in kw:                                                      # range=expr:lo:hi
        e, lo, hi = kw.pop("range").split(":")
        kw["ranges"] = {e: (float(lo) if lo else None, float(hi) if hi else None)}
    c = plot(view, events=events, **kw)
    print(f"{c.path}\n  n = {c.n:,}   config {c.config_hash}")
    for n in c.notes:
        print("  note:", n)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
