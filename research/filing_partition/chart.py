"""Chart contract. Question: does any group's distribution of net returns sit above break-even? Encoding: x = what $1 becomes after costs (log), y = group, one panel per trade, box over every trade as a point, diamond = mean return.
n: in each row label. If the idea is wrong: every box and diamond sits at or left of $1. usage: python chart.py FEATURES.parquet TRADES.parquet RESULT.csv OUT.html"""
import sys,os,hashlib;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np,pandas as pd,plotly.graph_objects as go,analyse as A
from plotly.subplots import make_subplots
a=A.load(sys.argv[1],sys.argv[2]);T=pd.read_csv(sys.argv[3]).set_index(['trade','group'])
G=['ALL']+A.NAMES;L=dict(ALL='All events',news='Company filing (8-K/6-K)',earnings='Earnings 8-K',clean='No offering in a year',news_clean='Filing, no offering',small_count='Under 10M shares',turnover_high='High turnover',turnover_low='Low turnover',short_interest='Short interest 10%+')
t=dict(same_day='Same day: buy at +30%, sell near the close',drift='Drift: buy near the T0 close, sell near the T+3 close',next_day='Next day: buy 10:00 on T+1, sell near the T+3 close')
f=make_subplots(3,1,subplot_titles=list(t.values()),vertical_spacing=.07);r=np.random.default_rng(0);v=1+a.net_bp/1e4;zero=int((v<=0).sum());a['v']=v.clip(lower=.005)
for i,tr in enumerate(t,1):
    for g in G[::-1]:
        x=a[(a.trade==tr)&((a['g_'+g]==1) if g!='ALL' else True)];k=T.loc[(tr,g)];nm=f"{L[g]}  n={len(x):,}"
        f.add_trace(go.Box(x=x.v,name=nm,orientation='h',boxpoints='all',jitter=.7,pointpos=0,marker=dict(size=2,opacity=.25,color='#2a78d6'),line=dict(color='#1b3f73',width=1.3),fillcolor='rgba(42,120,214,.12)',showlegend=False,text=x.ticker+' '+x.date,hovertemplate='%{text}<br>$1 becomes %{x:.3f}<extra></extra>'),i,1)
        f.add_trace(go.Scatter(x=[1+k['mean']/1e4],y=[nm],mode='markers',marker=dict(symbol='diamond',size=10,color='#e34948',line=dict(color='white',width=1)),showlegend=(i==1 and g=='ALL'),name='mean',hovertemplate=f"mean {k['mean']:+.0f} bp<br>95% by week {k.wk_lo:+.0f} to {k.wk_hi:+.0f}<extra></extra>"),i,1)
    f.add_vline(x=1,line=dict(color='#555',width=1,dash='dash'),row=i,col=1);f.update_xaxes(type='log',range=[np.log10(.4),np.log10(2.2)],tickvals=[.1,.25,.5,.75,1,1.5,2,4,8],row=i,col=1,title='What $1 becomes after spread and fees (log scale)' if i==3 else None)
out=int(((a.v<.4)|(a.v>2.2)).sum());h=hashlib.md5(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','config','filing_partition.json'),'rb').read()).hexdigest()[:12]
f.update_layout(height=1350,width=1150,template='plotly_white',title='Net result per trade by filing group, 2020-2022',margin=dict(l=230,b=120),legend=dict(orientation='h',y=1.03,x=.9))
f.add_annotation(text=f"In-scope events 2020-2022, at least $1M traded by the decision, ask in and bid out, retail fees.<br>{out:,} points lie outside the opening view (double-click shows all); {zero} are at or below zero and drawn at 0.005.<br>Groups overlap. Config {h}.",xref='paper',yref='paper',x=0,y=-.075,showarrow=False,align='left',font=dict(size=11))
f.write_html(sys.argv[4],include_plotlyjs='directory');f.write_image(sys.argv[4][:-5]+'.png')
