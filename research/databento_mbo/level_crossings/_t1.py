import sys, time
sys.path.insert(0, "E:/Trading Research"); sys.path.insert(0, "E:/Trading Research/research/databento_mbo/level_crossings")
import numpy as np, pandas as pd
import lc_lib as L
from Terminal.replay_terminal.day_store import DayStore, session_window
from Terminal.replay_terminal import indicators as I
from Terminal.replay_terminal.mbo_store import MboStore
ds, ms = DayStore(), MboStore()
t1=time.time(); D=L.Day('POLA','2021-01-25',ds,ms,I,session_window); print('load',round(time.time()-t1,1))
t1=time.time(); df=L.run_event(D); print('run',round(time.time()-t1,1),'s', df.shape)
print(df.attrs)
print(df.groupby(['side','kind']).agg(n=('P','size'), contact=('contact','mean')))
c=df[df.contact]
print(c.cls.value_counts(dropna=False))
pd.set_option('display.width',250); pd.set_option('display.max_columns',60)
print(c[['g','side','P','kind','u','d_u','S_g','S_c_05','N_c','flow60','cls','t_res_ms','yx60_bp','qdev_bp','dec_w','nvol_c10']].head(12))
