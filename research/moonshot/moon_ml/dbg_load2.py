import os, sys
sys.path.insert(0, os.getcwd())
os.environ["RT_INDICATOR_SELFTEST"] = "0"; os.environ["RT_STRATEGY_SELFTEST"] = "0"
def main():
    from Terminal.replay_terminal.plotting.load import Loader
    from Terminal.replay_terminal.indicators._feed import DAY_MS
    app = Loader().app
    for tk, d in [("ABR", "2020-03-20"), ("KALA", "2022-12-30"), ("ABOS", "2023-05-05")]:
        try:
            lay = app.multi.layout(tk, d)
            src = app.indicator_source(lay, 0.0, DAY_MS, 0, ())
            f = src.feed(None, 0.0, None, app.event_context(tk, d))
            print(tk, d, "trades", f.trades.n, "quotes", f.quotes.n)
        except Exception as e:
            print(tk, d, "ERR", repr(e))
if __name__ == "__main__":
    main()
