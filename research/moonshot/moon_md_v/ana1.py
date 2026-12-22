"""moon_md_v: verifier read of moon_md G1 trades (2024 confirmation 1e47a02a37e0, post-hoc px>=5 47222619cf8d): short gross sign check, T+1 gap from minute-bar screen table, SSR carry-over state, reverse-split-size gaps, top contributors."""
import json, numpy as np, pandas as pd, sys
S = pd.read_parquet('../moon_md/screen_events.parquet'); S['date'] = pd.to_datetime(S.d).dt.strftime('%Y-%m-%d')
for f, h in (('o1_7', '1e47a02a37e0'), ('o1_10', '47222619cf8d')):
    T = pd.DataFrame(json.load(open(f'scratch/{f}_get_trades.json'))['result']['trades'])
    T = T.merge(S, left_on=['ticker', 'date'], right_on=['ticker', 'date'], how='left')
    chk = (T.entry_px - T.exit_px) / T.entry_px * 1e4
    print('\n==', h, 'n', len(T), 'pnl', round(T.pnl_usd.sum()), 'mean net bp', round(T.net_bp.mean(), 1), 'missing screen rows', T['0_close'].isna().sum())
    print('  px-based short gross vs gross_bp: corr', round(np.corrcoef(chk, T.gross_bp)[0, 1], 3), 'mean px-based', round(chk.mean(), 1), 'mean gross_bp', round(T.gross_bp.mean(), 1), 'fees bp', round((chk - T.net_bp).mean(), 1))
    gap = T['1_open'] / T['0_close'] - 1
    egap = T.entry_px / T['0_close'] - 1
    T['gap'] = gap; T['egap'] = egap
    rs = (np.abs(np.log(T.entry_px / T['0_close'])) >= np.log(1.8))
    print('  entry/T0close >= 1.8x (reverse-split-size):', int(rs.sum()), 'pnl', round(T.pnl_usd[rs].sum()), 'mean bp', round(T.net_bp[rs].mean(), 1) if rs.any() else None)
    print('    without them: n', int((~rs).sum()), 'mean bp', round(T.net_bp[~rs].mean(), 1), 'pnl', round(T.pnl_usd[~rs].sum()))
    print(T.loc[rs, ['ticker', 'date', 'entry_px', '0_close', 'egap', 'net_bp', 'pnl_usd']].sort_values('egap').to_string())
    ssr = T['0_lo'] < 0.9 * T['m1_close']            # Rule 201 triggered on T0 (RTH low >= 10% under T-1 close) carries into T+1, the trade day
    print('  SSR carried from T0 (T0 RTH low < 0.9 x T-1 close):', int(ssr.sum()), 'pnl', round(T.pnl_usd[ssr].sum()), 'share of total pnl', round(T.pnl_usd[ssr].sum() / T.pnl_usd.sum(), 2))
    ssr_e = T.entry_px < 0.9 * T['0_close']
    print('  SSR at entry (entry < 0.9 x T0 close):', int(ssr_e.sum()))
    print('  egap buckets:'); print(T.groupby(pd.cut(T.egap, [0, .15, .25, .4, .8, 100]), observed=True).agg(n=('net_bp', 'size'), mean_bp=('net_bp', 'mean'), pnl=('pnl_usd', 'sum')).round(1).to_string())
    print('  price buckets:'); print(T.groupby(pd.cut(T.entry_px, [0, 2, 5, 10, 20, 1e4]), observed=True).agg(n=('net_bp', 'size'), mean_bp=('net_bp', 'mean'), pnl=('pnl_usd', 'sum'), win=('net_bp', lambda x: (x > 0).mean())).round(2).to_string())
    g = T.groupby('ticker').pnl_usd.sum().sort_values()
    print('  top 6 tickers', g.tail(6).round().to_dict(), 'bottom 4', g.head(4).round().to_dict())
    print('  halts spanned:', int(T.spans_halt.sum()), 'pnl', round(T.pnl_usd[T.spans_halt].sum()))
    T.to_parquet(f'scratch/trades_{h}.parquet')
