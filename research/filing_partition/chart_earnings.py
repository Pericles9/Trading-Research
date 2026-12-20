"""Chart contract. Question: is the earnings drift trade's distribution above break-even in each year, including the two held out and 2026 (minute bars less 95 bp)? Encoding: x = what $1 becomes after costs (log), y = year, box over every trade, diamond = mean. n in each row label.
If the idea is wrong: the 2023 and 2024 boxes and diamonds sit at or left of $1. usage: python chart_earnings.py"""
import os,numpy as np,pandas as pd,plotly.graph_objects as go
H=os.path.dirname(os.path.abspath(__file__));d=pd.read_csv(os.path.join(H,'earnings_drift_trades.csv'));d=pd.concat([d,pd.read_csv(os.path.join(H,'earnings_2026_trades.csv'))],ignore_index=True);d['y']=d.date.str[:4];d['v']=1+d.net_bp/1e4;f=go.Figure()
for y in sorted(d.y.unique(),reverse=True):
    x=d[d.y==y];new=y>='2023';c='#1baf7a' if new else '#2a78d6';nm=f"{y} {'minute bars' if y=='2026' else 'held out' if new else 'search'}  n={len(x)}";m=x.net_bp.mean()
    f.add_trace(go.Box(x=x.v,name=nm,orientation='h',boxpoints='all',jitter=.6,pointpos=0,marker=dict(size=4,opacity=.4,color=c),line=dict(color='#333',width=1.4),fillcolor='rgba(120,120,120,.10)',showlegend=False,text=x.ticker+' '+x.date,hovertemplate='%{text}<br>$1 becomes %{x:.3f}<extra></extra>'))
    f.add_trace(go.Scatter(x=[1+m/1e4],y=[nm],mode='markers+text',text=[f'mean {m:+.0f} bp'],textposition='top right',marker=dict(symbol='diamond',size=12,color='#e34948',line=dict(color='white',width=1)),showlegend=False))
f.add_vline(x=1,line=dict(color='#555',dash='dash',width=1));f.update_xaxes(type='log',tickvals=[.5,.6,.7,.8,.9,1,1.2,1.5,2,2.5],title='What $1 becomes after spread and fees (log scale)')
f.update_layout(template='plotly_white',width=1100,height=720,margin=dict(l=190,b=120),title='Earnings 8-K on a +30% day: buy 10 min before the close, sell 10 min before the T+3 close')
f.add_annotation(text='Events with an 8-K item 2.02 at least 5 min before entry and $1M traded. Ask in, bid out, retail fees. All points shown.<br>The rule was picked from 24 tests on 2020-2022, then read once on 2023 and 2024, then once on 2026 from minute bars less a flat 95 bp (PREREG Amendment 2). Config e72a026c5fa6.',xref='paper',yref='paper',x=0,y=-.2,showarrow=False,align='left',font=dict(size=11))
o=os.path.join(H,'charts','02_earnings_drift_by_year.html');f.write_html(o,include_plotlyjs='directory');f.write_image(o[:-5]+'.png')
