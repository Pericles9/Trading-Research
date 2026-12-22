import os, sys, time
sys.path.insert(0, os.getcwd())
os.environ["RT_INDICATOR_SELFTEST"] = "0"; os.environ["RT_STRATEGY_SELFTEST"] = "0"
def main():
    from Terminal.replay_terminal.backtest.jobs import _loader, _init_worker
    import pandas as pd
    df = pd.read_parquet("Terminal/replay_terminal/user/datasets/moon_ml_flow_2022/data.parquet", columns=["ticker","date"]).drop_duplicates()
    ev = df.iloc[5]
    print(ev.ticker, ev.date)
    _init_worker()
    src, ctx = _loader(None).source(ev.ticker, ev.date, 0)
    f = src.feed(None, 0.0, None, ctx)
    print("trades", f.trades.n, "quotes", f.quotes.n, ctx)
if __name__ == "__main__":
    main()
