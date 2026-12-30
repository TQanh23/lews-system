"""run15 (30/12): locked models against the flumeForecast column of server.js. Args: <lews-app> <csv>; writes <csv>.pkl for m17_7_run15_live_check.py."""
import sys, json, re, ast
from pathlib import Path
import numpy as np, pandas as pd
R=Path(__file__).resolve().parents[1]; sys.path[:0]=[str(R/'m17_7'),str(R/'m17_8')]
A=Path(sys.argv[1]); f=Path(sys.argv[2]); sys.path.insert(0,str(A/'backend'))
import m17_7_flume_model as base, m17_7_score_run as ref, m17_8_levels as L8
from lews.lab import ai2, core
J=lambda p: json.loads(p.read_text(encoding='utf-8'))
m,c,v0,v4b=J(ref.LOCKED),J(L8.CRITICAL),J(base.OUT),J(ref.V4B); sc=ai2.Model(None)
d=base.read(f)
def run(b):
    out=[]
    for _,s in d.groupby(b):
        r=ref.score_session(s,m,v0,v4b,sc,core); r['p_crit']=ref.score_session(s,m,v0,c,sc,core).p_v4b
        r['level']=L8.LETTERS[L8.levels(s,m,c,sc,core).level]; out.append(r)
    return pd.concat(out).sort_values('packetSeq').reset_index(drop=True)
b=ref.boots(d,core); print('session sizes',pd.Series(b).value_counts().to_dict(),'packets of session 1',d.packetSeq[[x==1 for x in b]].tolist())
r,one=run(b),run([0]*len(d))
s=d.sort_values('packetSeq').reset_index(drop=True)
sf=pd.DataFrame([ast.literal_eval(re.sub(r'datetime\.datetime\([^)]*\)','None',x)) for x in s.flumeForecast])
print(sf.reason.value_counts(dropna=False).to_dict(), sf.model_id.unique(), sf.source.value_counts().to_dict())
r['v']=((s.windowEndMillis/1000)+(pd.Timestamp('2026-12-30T09:07:38.67')-pd.Timestamp('2026-12-30T09:19:22')).total_seconds()).round(0)
r['tilt'],r['vib'],r['ai2']=s.tilt_reference_mean_deg.round(2),s.dynamic_rms_g.round(4),s.landslideClass
r['srv_p'],r['srv_pc'],r['srv_lv'],r['srv_rule'],r['srv_reason']=sf.p,sf.p_critical,sf.level,sf.rule_alarm,sf.reason
for n,x in (('as lews-app sessions',r),('one session',one)):
    k=np.isfinite(x.p.astype(float))&sf.p.notna()
    print(n,'| both scored',int(k.sum()),'scored here',int(np.isfinite(x.p.astype(float)).sum()),'server',int(sf.p.notna().sum()),'max|dp|',(x.p-sf.p)[k].abs().max(),'max|dp_crit|',(x.p_crit-sf.p_critical)[k].abs().max(),
      'level differs at',x.packetSeq[x.level.values!=sf.level.str[0].values].tolist())
r.to_pickle(f.with_suffix('.pkl'))
w=r[r.v>=0]; print('watering packets',len(w),'scored',int(np.isfinite(w.p.astype(float)).sum()))
for n,x in (('V4',r.p>=.5),('V0',r.p_small>=.5),('V4b',r.p_v4b>=.5),('Critical',r.p_crit>=.5),('rule',r.rule_on),('level>=W',r.level!='N')):
    q=r[x]; print(f'{n:9s} dry alarms {int((x&(r.v<=0)).sum())} on {int(x.sum())} first v={q.v.head(1).tolist()} seq {q.packetSeq.head(1).tolist()} last off v={r.v[(~x)&(r.v<330)].max()}')
pd.set_option('display.width',260); print(r[['packetSeq','v','tilt','vib','ai2','source','p','p_small','p_v4b','p_crit','rule_on','level','srv_p','srv_pc','srv_lv','srv_rule','srv_reason']].round(3).to_string())
