import os,sys,pickle,numpy as np,pandas as pd
os.environ['NFL_CACHE']='/tmp/nfl/cache'; sys.path.insert(0,'/home/claude/sportlab-universal')
from collections import defaultdict,deque
from sportlab.models import nfl_ml as m
N='/tmp/probe/nv/'
data=m.load(2026); data=data.reset_index(drop=True)
Y=range(2013,2027)
ros=pd.concat([pd.read_csv(N+f'ros_{y}.csv',low_memory=False,usecols=['season','week','team','position','status','gsis_id','pfr_id']) for y in Y]).replace({'team':m.MOVED})
p2g=ros.dropna(subset=['pfr_id','gsis_id']).drop_duplicates('pfr_id',keep='last').set_index('pfr_id').gsis_id.to_dict()
snap=pd.concat([pd.read_csv(N+f'snap_{y}.csv') for y in Y]).replace({'team':m.MOVED}); snap=snap[snap.game_type.isin(['REG','WC','DIV','CON','SB'])]
snap['id']=snap.pfr_player_id.map(p2g); print('sin id',snap.id.isna().mean().round(3)); snap=snap.dropna(subset=['id']); snap['pct']=snap[['offense_pct','defense_pct']].max(axis=1); snap['g']=snap.position.map(m.GROUPS)
inj=pd.concat([m.read('injuries',y,2026) for y in Y]).replace({'team':m.MOVED})
rep=defaultdict(dict)
for r in inj.itertuples(): 
    if (w:=m.MISSING.get(r.report_status)): rep[r.season,r.week,r.team][r.gsis_id]=w
for r in ros[ros.status=='RES'].itertuples(): rep[r.season,r.week,r.team][r.gsis_id]=1.
S={k:list(zip(v.id,v.pct,v.g)) for k,v in snap.groupby(['season','week','team'])}
last=defaultdict(lambda:deque(maxlen=4)); usual=defaultdict(lambda:deque(maxlen=10)); pos={}; seen={}
games=pd.read_csv(N+'games.csv',low_memory=False); games=games[games.season.between(2013,2026)].replace({'home_team':m.MOVED,'away_team':m.MOVED}).sort_values(['gameday','gametime','game_id'])
G=['QB','OL','SK','DL','LB','DB']; F={}
for g in games.itertuples():
    f={}
    for sd,t in(('h',g.home_team),('a',g.away_team)):
        miss=rep.get((g.season,g.week,t),{}); R=dict.fromkeys(G,0.);U=dict.fromkeys(G,0.)
        L=last[t]; 
        for p,w in miss.items():
            if p not in pos or seen.get(p,(0,))[0]<g.season-1 : continue
            if seen[p][1]!=t: continue
            k=pos[p]
            if k not in R: continue
            R[k]+=w*sum(d.get(p,0) for d in L)/max(1,len(L)); U[k]+=w*np.mean(usual[p])
        for k in G: f[f'{sd}R{k}']=R[k]; f[f'{sd}U{k}']=U[k]
    F[g.game_id]=f
    for t in(g.home_team,g.away_team):
        s=S.get((g.season,g.week,t))
        if s:
            last[t].append({p:x for p,x,_ in s})
            for p,x,k in s: usual[p].append(x); pos[p]=k; seen[p]=(g.season,t)
X=pd.DataFrame.from_dict(F,orient='index'); D=data.merge(X,left_on='game_id',right_index=True,how='left')
new={}
for k in G:
    for q in 'RU': D[f'z_{q}{k}']=D[f'h{q}{k}']-D[f'a{q}{k}']; D[f's_{q}{k}']=D[f'h{q}{k}']+D[f'a{q}{k}']
base=[c for c in data if c.startswith('x_')]; noout=[c for c in base if not c.startswith('x_out_')]
Z=lambda q:[f'z_{q}{k}' for k in G]; SS=lambda q:[f's_{q}{k}' for k in G]
sets={'hoy':base,'hoy+usual':base+Z('U'),'hoy+reciente':base+Z('R'),'cambia por usual':noout+Z('U'),'cambia por ambos':noout+Z('U')+Z('R'),'ambos+sumas':noout+Z('U')+Z('R')+SS('U')+SS('R')}
done=D[D.margin.notna()]; out={}
def fp(tr,tg,te,cols):
    a=tr[cols].add_prefix('x_'); b=te[cols].add_prefix('x_'); a[tg]=tr[tg]; return m.fit_predict(a,tg,b)
for n,c in sets.items():
    for tg in('margin','total'):
        out[n,tg]=pd.concat([pd.Series(fp(done[(done.season<y)&(done.season>2009)],tg,done[done.season==y],c),index=done.index[done.season==y]) for y in range(2016,2027)])
pickle.dump((done,out),open('/tmp/probe/nflsnap.pkl','wb')); rng=np.random.default_rng(1); ix=out['hoy','margin'].index; T=done.loc[ix]
for tg in('margin','total'):
    b=out['hoy',tg]
    for n in sets:
        q=out[n,tg]; d=((b-T[tg])**2-(q-T[tg])**2).values; dm=((b-T[tg]).abs()-(q-T[tg]).abs()); c=np.mean([rng.choice(d,len(d)).sum()>0 for _ in range(2000)]); cm=np.mean([rng.choice(dm.values,len(d)).sum()>0 for _ in range(2000)])
        print(tg,f'{n:18s}',len(d),'MAE %.3f RMSE %.3f conf2 %.1f%% confabs %.1f%%'%((q-T[tg]).abs().mean(),((q-T[tg])**2).mean()**.5,100*c,100*cm),'acierta %.1f%%'%(100*((q>0)==(T.margin>0))[T.margin!=0].mean()) if tg=='margin' else '', 'mejores', (dm.groupby(T.season).mean()>0).sum(),'/11', round(dm[T.season==2026].mean(),3))
L=games.set_index('game_id').reindex(T.game_id); print('casa margen',np.abs(L.spread_line.values-T.margin.values)[~np.isnan(L.spread_line.values)].mean(),'total',np.nanmean(np.abs(L.total_line.values-T.total.values)))
