"""moon_md_v: which moon_md G1 trades sit on a split day (split dates gathered from every event's fundamentals row: spl_last_split_ns / ratio, as-of each event, union per ticker), and SSR carry-over detail."""
import json, numpy as np, pandas as pd
F = pd.read_parquet(r'E:/Trading Research/data/fundamentals/event_fundamentals.parquet', columns=['ticker', 'spl_last_split_ns', 'spl_last_split_ratio'])
F = F.dropna(subset=['spl_last_split_ns'])
F['sd'] = pd.to_datetime(F.spl_last_split_ns, unit='ns', utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d')
SP = F.drop_duplicates(['ticker', 'sd'])
print('known split dates:', len(SP), 'ratios sample', SP.spl_last_split_ratio.describe().round(3).to_dict())
for h in ('1e47a02a37e0', '47222619cf8d'):
    T = pd.read_parquet(f'scratch/trades_{h}.parquet')
    td = []
    # trade date = T+1 session; get from the run? use XNYS calendar via exchange_calendars
    import exchange_calendars as xc
    cal = xc.get_calendar('XNYS')
    T['trade_date'] = [cal.next_session(pd.Timestamp(d)).strftime('%Y-%m-%d') for d in T.date]
    m = T.merge(SP[['ticker', 'sd', 'spl_last_split_ratio']], left_on=['ticker', 'trade_date'], right_on=['ticker', 'sd'], how='left')
    T['split_day'] = m.sd.notna().values; T['split_ratio'] = m.spl_last_split_ratio.values
    big = np.abs(np.log(T.entry_px / T['0_close'])) >= np.log(1.8)
    print('\n==', h, 'n', len(T), '| split on trade day (known):', int(T.split_day.sum()), 'pnl', round(T.pnl_usd[T.split_day].sum()), 'mean bp', round(T.net_bp[T.split_day].mean(), 1))
    print('   big-gap (>=1.8x) n', int(big.sum()), 'of which known split', int((big & T.split_day).sum()))
    for lab, msk in (('drop known split days', ~T.split_day), ('drop >=1.8x gaps', ~big), ('drop both', ~T.split_day & ~big)):
        print(f'   {lab}: n {int(msk.sum())} mean {T.net_bp[msk].mean():.1f} bp, pnl {T.pnl_usd[msk].sum():.0f}, win {(T.net_bp[msk] > 0).mean():.2f}')
    # ticker-clustered bootstrap of the mean for the non-split, non-big subset
    sub = T[~T.split_day & ~big]
    rng = np.random.default_rng(3); tk = sub.ticker.unique(); grp = {t: sub.net_bp[sub.ticker == t].values for t in tk}
    bs = [np.concatenate([grp[t] for t in rng.choice(tk, len(tk))]).mean() for _ in range(2000)]
    print('   drop both: ticker-clustered 95% CI', np.percentile(bs, [2.5, 97.5]).round(1), 'tickers', len(tk))
    print(T.loc[T.split_day, ['ticker', 'trade_date', 'split_ratio', 'entry_px', '0_close', 'net_bp', 'pnl_usd']].to_string())
    ssr = T['0_lo'] < 0.9 * T['m1_close']
    print('  SSR-carry trades:'); print(T.loc[ssr, ['ticker', 'date', 'm1_close', '0_lo', '0_close', 'entry_px', 'split_day', 'net_bp', 'pnl_usd']].to_string())
    T.to_parquet(f'scratch/trades2_{h}.parquet')
