"""What lews-app stored during the live run of 30/12 (pg_dump text) against the CSV of server.js and the reference of run15."""
import sys, re, numpy as np, pandas as pd
def dump(path):
    out,name={},None
    for ln in open(path,encoding='utf-8-sig'):
        ln=ln.rstrip('\r\n'); m=re.match(r'COPY public\.(\w+) \((.*)\) FROM stdin;',ln)
        if m: name,cols,rows=m[1],m[2].split(', '),[]; continue
        if name and ln==r'\.': out[name]=pd.DataFrame(rows,columns=cols).replace({r'\N':None}); name=None; continue
        if name: rows.append(ln.split('\t'))
    return out
T=dump(sys.argv[1]); csv=pd.read_csv(sys.argv[2],encoding='utf-8-sig',index_col=False); ref=pd.read_pickle(sys.argv[3])
s=T['lab_session']; s=s[s.source=='radio']; p=T['lab_packet']; p=p[p.session_id.isin(s.session_id)].copy()
for c in ('received_at','ingested_at'): p[c]=pd.to_datetime(p[c],utc=True,format='ISO8601')
K=['packet_seq','window_end_ms']; p[K]=p[K].astype('int64'); p['tilt_deg']=p.tilt_deg.astype(float)
want=csv[['packetSeq','windowEndMillis','tilt_reference_mean_deg']].set_axis([*K,'tilt'],axis=1); want['rx']=pd.to_datetime(csv.receivedAt,utc=True)
j=want.merge(p,on=K); j=j[(j.tilt-j.tilt_deg).abs()<1e-9]
print('stored',len(j),'of',len(want),'| missing seq',sorted(set(want.packet_seq)-set(j.packet_seq)),'| twice',int(j.duplicated(K).sum()),'| sessions',j.session_id.value_counts().to_dict())
d=(j.ingested_at-j.rx).dt.total_seconds(); print('server -> stored s: median %.2f p95 %.2f max %.2f'%(d.median(),d.quantile(.95),d.max()))
f=T['lab_forecast'].copy(); f[K]=f[K].astype('int64'); q=j[[*K,'session_id']].merge(f,on=[*K,'session_id'],how='left')
print('source',q.source.value_counts(dropna=False).to_dict(),'reason',q.reason.value_counts().to_dict())
q=q.merge(ref.rename(columns={'packetSeq':'packet_seq'})[['packet_seq','v','p','p_crit','level']],on='packet_seq',suffixes=('','_ref'))
for a,b in (('p','p_ref'),('p_critical','p_crit')):
    x,y=q[a].astype(float),q[b].astype(float); print(a,'both',int((x.notna()&y.notna()).sum()),'only one side at',q.packet_seq[x.notna()!=y.notna()].tolist(),'max diff',(x-y).abs().max())
a=T['lab_alert']; print(a[a.session_id.isin(j.session_id.unique())].T.to_string())
e=pd.concat([p[~p.session_id.isin(j.session_id)]]); print('other radio packets not of this run',len(e))
