"""The declared 8 groups x 3 trades, with the pass line of PREREG.md. usage: python analyse.py FEATURES.parquet TRADES.parquet OUT.csv"""
import sys,os,json;HERE=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,HERE)
import numpy as np,pandas as pd,tape
CFG=json.load(open(os.path.join(HERE,'..','..','config','filing_partition.json')));G=CFG['groups'];P=CFG['pass'];B=CFG['bootstrap']
NAMES=['news','earnings','clean','news_clean','small_count','turnover_high','turnover_low','short_interest']
DK={'same_day':'d1','drift':'d2','next_day':'d3'}
def members(x,d):
    """True / False / NaN (unknown) per group at decision d."""
    known=x.cik.notna()&(x['nf_'+d].fillna(0)>0);b=lambda c:x[c+'_'+d].where(known).astype(float);num=lambda s,c:c.astype(float).where(s.notna())
    sh,tu,si=x['shs_'+d],x['turn_'+d],x.si_share.where(x.si_share<=1);n,e,l=b('news'),b('earn'),b('dil')
    return pd.DataFrame(dict(news=n,earnings=e,clean=1-l,news_clean=n*(1-l),small_count=num(sh,sh<G['small_share_count_max']),turnover_high=num(tu,tu>=G['turnover_high_min'][d]),
        turnover_low=num(tu,tu<=G['turnover_low_max'][d]),short_interest=num(si,si>=G['short_interest_min'])))
def load(f,t):
    f=pd.read_parquet(f);t=pd.read_parquet(t);t=t[t.net_bp.notna()] if 'net_bp' in t else t;out=[]
    for nm,d in DK.items():
        x=t[t.trade==nm].merge(f.drop(columns=['folder']),on=['ticker','date']).reset_index(drop=True);m=members(x,d);m.columns=['g_'+c for c in m];out.append(pd.concat([x,m],axis=1))
    a=pd.concat(out,ignore_index=True);dt=pd.to_datetime(a.date);ic=dt.dt.isocalendar();a['week']=ic.year.astype(str)+'-'+ic.week.astype(str).str.zfill(2);a['year']=a.date.str[:4]
    a['pq']=a.groupby(['trade','year']).entry.transform(lambda s:pd.qcut(s,5,labels=False,duplicates='drop'));return a
def table(a,tests):
    W=np.sort(a.week.unique());ix={w:i for i,w in enumerate(W)};r=np.random.default_rng(B['seed']);cnt=np.stack([np.bincount(r.integers(0,len(W),len(W)),minlength=len(W)) for _ in range(B['reps'])]).astype(float);T=[];Z=[]
    for nm,g in tests:
        x=a[(a.trade==nm)&((a['g_'+g]==1) if g!='ALL' else True)];y=x.net_bp.to_numpy();w=x.week.map(ix).to_numpy()
        if len(x)<20:continue
        s=np.bincount(w,y,len(W));c=np.bincount(w,minlength=len(W)).astype(float);bm=(cnt@s)/(cnt@c);mu=y.mean();se=np.nanstd(bm);ti=tape.cci(y,x.ticker.to_numpy(),2000)
        z=a[(a.trade==nm)];oth=z[(z['g_'+g]==0)] if g!='ALL' else z;base=oth.groupby(['year','pq']).net_bp.mean();ex=(y-base.reindex(pd.MultiIndex.from_frame(x[['year','pq']])).to_numpy())
        nx=x.net_bp[np.abs(np.log(np.maximum(1e-9,1+x.net_bp/1e4)))<CFG['extreme_log']];by=x.groupby('ticker').net_bp.sum().nlargest(5).index;yr=x.groupby('year').net_bp.agg(['size','mean'])
        T.append(dict(trade=nm,group=g,n=len(x),tickers=x.ticker.nunique(),weeks=x.week.nunique(),mean=mu,wk_lo=np.nanpercentile(bm,2.5),wk_hi=np.nanpercentile(bm,97.5),tk_lo=ti[1],tk_hi=ti[2],median=np.median(y),win=(y>0).mean(),t=mu/se,
            n_other=len(oth),mean_other=oth.net_bp.mean(),excess_vs_price_year=np.nanmean(ex),ex_top1pct=np.sort(y)[:len(y)-max(1,len(y)//100)].mean(),ex_top5_tickers=x[~x.ticker.isin(by)].net_bp.mean(),no_extreme=nx.mean(),n_extreme=len(x)-len(nx),
            spread=x.spread_bp.median(),**{f'n_{k}':int(v['size']) for k,v in yr.iterrows()},**{f'mean_{k}':v['mean'] for k,v in yr.iterrows()}));Z.append((bm-mu)/se if g!='ALL' else np.full(len(bm),-np.inf))
    T=pd.DataFrame(T);mx=np.nanmax(np.stack(Z),0);T['adj_p']=[(1+(mx>=t).sum())/(1+len(mx)) for t in T.t];Y=[c for c in T if c.startswith('mean_2')]
    T['passes']=(T.group!='ALL')&(T['mean']>=P['mean_bp'])&(T.n>=P['min_n'])&(T.tickers>=P['min_tickers'])&(T.adj_p<P['adj_p'])&(T.wk_lo>0)&(T.tk_lo>0)&((T[Y]>0).sum(axis=1)>=P['years_positive'])&(T.ex_top1pct>0)&(T.ex_top5_tickers>0)&(T.excess_vs_price_year>0);return T
if __name__=='__main__':
    a=load(sys.argv[1],sys.argv[2]);T=table(a,[(t,g) for t in DK for g in ['ALL']+NAMES]);T.to_csv(sys.argv[3],index=False);pd.set_option('display.width',260,'display.max_columns',50)
    print(T.round(dict(win=3,adj_p=4,t=2)).round(1).to_string(index=False))
