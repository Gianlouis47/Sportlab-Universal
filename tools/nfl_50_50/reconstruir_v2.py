import numpy as np,pandas as pd,sys,random,warnings
from collections import defaultdict
from math import log
warnings.filterwarnings('ignore'); sys.path.insert(0,'/home/claude/sportlab-universal')
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression,Ridge
from sklearn.ensemble import HistGradientBoostingClassifier,HistGradientBoostingRegressor
from sportlab.projection import TeamForm,project
Y=range(2009,2027)
g=pd.read_csv('/home/claude/nflverse/nfldata/data/games.csv',low_memory=False); g=g[(g.season>=2009)&g.home_score.notna()].sort_values(['gameday','gametime','game_id'])
T=pd.concat([pd.read_csv(f'/tmp/nfl/team{y}.csv') for y in Y]); P=pd.concat([pd.read_csv(f'/tmp/nfl/player{y}.csv',low_memory=False) for y in Y]); P=P[P.attempts>0]
FIX={'OAK':'LV','SD':'LAC','STL':'LA','LAR':'LA','JAC':'JAX','WSH':'WAS'}; fx=lambda s:s.replace(FIX)
for c in('home_team','away_team'): g[c]=fx(g[c])
T['team']=fx(T.team); P['team']=fx(P.team)
import os
GR=('QB','OL','SK','DL','LB','DB'); gm={'QB':'QB','T':'OL','G':'OL','C':'OL','OT':'OL','OG':'OL','OL':'OL','RB':'SK','WR':'SK','TE':'SK','FB':'SK','DE':'DL','DT':'DL','NT':'DL','DL':'DL','LB':'LB','ILB':'LB','OLB':'LB','MLB':'LB','CB':'DB','S':'DB','SS':'DB','FS':'DB','DB':'DB'}
INJ={}
for y in Y:
    try: J=pd.read_csv(f'/tmp/nfl/inj{y}.csv')
    except Exception: continue
    J['team']=fx(J.team)
    for a,b,c,p,st_ in zip(J.season,J.week,J.team,J.position,J.report_status):
        z=INJ.setdefault((a,b,c),{}); v={'Out':1,'Doubtful':.9,'Questionable':.3}.get(st_,0)
        if gm.get(p): z[gm[p]]=z.get(gm[p],0)+v
print('equipos-semana con parte',len(INJ),sorted({k[0] for k in INJ})[-3:])
T=T.set_index(['season','week','team']); P=P.set_index(['season','week','player_id'])
assert T.index.is_unique
def vec(r,pts):
    a=max(r.attempts,1); drop=max(a+r.sacks_suffered,1); ru=max(r.carries,1)
    return np.nan_to_num(np.array([pts,r.passing_epa/drop,r.rushing_epa/ru,r.passing_yards/a,r.rushing_yards/ru,r.completions/a,r.sacks_suffered/drop,r.passing_interceptions/a,drop+ru,r.passing_first_downs/a,r.rushing_first_downs/ru,r.fumbles_lost_total if 'fumbles_lost_total' in r else r.sack_fumbles_lost+r.rushing_fumbles_lost,r.passing_cpoe,(r.penalty_yards if 'penalty_yards' in r else 0)],float))
N=14; D=.86; mean=None
fa,wf=defaultdict(lambda:np.zeros(14)),defaultdict(float)
off,de,wt=defaultdict(lambda:np.zeros(N)),defaultdict(lambda:np.zeros(N)),defaultdict(float)
lg=np.array([22,.0,-.05,7.,4.3,.63,.065,.025,63,.34,.23,.6,0,50.]); LW=1.
qb=defaultdict(lambda:np.zeros(4)); elo=defaultdict(lambda:1500.); sea=defaultdict(lambda:[0,0,0]); rows=[]; cur=None; miss=0; Ls=[0,0]
TL=T.to_dict('index'); PL=P.to_dict('index')
class R(dict): __getattr__=dict.__getitem__
def st(t): return (off[t]+3*lg)/(wt[t]+3),(de[t]+3*lg)/(wt[t]+3)
def qs(q):
    e,y,c,a=qb[q]; k=a+150      # hacia un suplente promedio
    return [(e-.08*150)/k,(y+6.4*150)/k,(c-2.*150)/k,a]
for r in g.itertuples():
    if r.season!=cur:
        for t in list(wt): wf[t]*=.5; fa[t]=fa[t]*.5; wt[t]*=.5; off[t]=off[t]*.5; de[t]=de[t]*.5
        for t in list(elo): elo[t]=1500+.67*(elo[t]-1500)
        sea=defaultdict(lambda:[0,0,0]); Ls=[0,0]; cur=r.season
    h,a=r.home_team,r.away_team; neu=r.location!='Home'; oh,dh=st(h); oa,da=st(a); qh,qa=qs(r.home_qb_id),qs(r.away_qb_id)
    ed=elo[h]-elo[a]+(0 if neu else 45); pe=1/(1+10**(-ed/400)); f={}
    for i in range(N):
        f[f'oh{i}'],f[f'oa{i}'],f[f'dh{i}'],f[f'da{i}']=oh[i],oa[i],dh[i],da[i]; f[f'mh{i}'],f[f'ma{i}']=oh[i]-da[i],oa[i]-dh[i]; f[f'x{i}']=(oh[i]-dh[i])-(oa[i]-da[i])
    qf=lambda t:(fa[t]+2*lg)/(wf[t]+2)
    fh,ff=qf(h),qf(a)
    for i in range(N): f[f'fd{i}']=fh[i]-ff[i]
    ih,ia=INJ.get((r.season,r.week,h)),INJ.get((r.season,r.week,a))
    for k in GR: f['inj'+k]=((ih or {}).get(k,0)-(ia or {}).get(k,0)) if ih is not None or ia is not None else np.nan
    for i,n in enumerate(('epa','ypa','cpoe','att')): f['hq'+n],f['aq'+n],f['dq'+n]=qh[i],qa[i],qh[i]-qa[i]
    f|=dict(hrk=float(qh[3]<100),ark=float(qa[3]<100),hr=r.home_rest,ar=r.away_rest,dr=r.home_rest-r.away_rest,neu=float(neu),div=r.div_game,elo=ed,eh=elo[h],ea=elo[a],week=r.week)
    SH,SA=sea[h],sea[a]; own=np.nan; ot=np.nan; om=np.nan
    if min(SH[0],SA[0])>=5:
        p=project('nfl',TeamForm(h,*SH),TeamForm(a,*SA),Ls[1]/Ls[0],absences={h:[],a:[]}); own=p.covers(h,0); om=p.margin; ot=p.total
    imp=lambda o:-o/(100-o) if o<0 else 100/(100+o)
    mk=imp(r.home_moneyline)/(imp(r.home_moneyline)+imp(r.away_moneyline)) if r.home_moneyline==r.home_moneyline and r.away_moneyline==r.away_moneyline else np.nan
    rows.append(dict(id=r.game_id,season=r.season,wk=r.week,h=h,a=a,hs=r.home_score,as_=r.away_score,mk=mk,sp=r.spread_line,tl=r.total_line,own=own,om=om,ot=ot,pe=pe,mlh=r.home_moneyline,mla=r.away_moneyline)|{'f_'+k:v for k,v in f.items()})
    rh,ra=TL.get((r.season,r.week,h)),TL.get((r.season,r.week,a))
    if rh and ra:
        vh,va=vec(R(rh),r.home_score),vec(R(ra),r.away_score)
        for t,o,d in((h,vh,va),(a,va,vh)): fa[t]=fa[t]*.7+o; wf[t]=wf[t]*.7+1; off[t]=off[t]*D+o; de[t]=de[t]*D+d; wt[t]=wt[t]*D+1
        lg=lg*.998+.001*(vh+va)
    else: miss+=1
    for q in(r.home_qb_id,r.away_qb_id):
        z=PL.get((r.season,r.week,q))
        if z:
            dr=z['attempts']+z['sacks_suffered']; c=z['passing_cpoe']; e=z['passing_epa']; qb[q]=qb[q]*.97+np.array([e if e==e else 0,z['passing_yards'],(c if c==c else 0)*z['attempts'],dr])
    m=r.home_score-r.away_score; s=1 if m>0 else .5 if m==0 else 0; k=20*log(abs(m)+1)*2.2/(2.2+.001*(ed if m>0 else -ed)) if m else 0
    elo[h]+=k*(s-pe); elo[a]-=k*(s-pe)
    for t,x,y in((h,r.home_score,r.away_score),(a,r.away_score,r.home_score)): z=sea[t]; sea[t]=[z[0]+1,z[1]+x,z[2]+y]
    Ls[0]+=2; Ls[1]+=r.home_score+r.away_score
d=pd.DataFrame(rows); d.to_pickle('/tmp/nfl/d2.pkl'); C=[c for c in d if c.startswith('f_')]; print('juegos',len(d),'sin estadistica',miss,'entradas',len(C),'con cuota',d.mk.notna().sum())
out=[]
for y in range(2015,2027):
    tr,te=d[(d.season<y)&(d.season>=2010)],d[d.season==y].copy(); n=tr.hs!=tr.as_; w=(tr.hs>tr.as_).astype(int)
    L=make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),LogisticRegression(C=.025,max_iter=1500)); B=HistGradientBoostingClassifier(max_iter=120,max_leaf_nodes=7,min_samples_leaf=65,learning_rate=.035,l2_regularization=15,early_stopping=False,random_state=2609)
    L.fit(tr[C][n],w[n]); B.fit(tr[C][n],w[n]); te['log']=L.predict_proba(te[C])[:,1]; te['arb']=B.predict_proba(te[C])[:,1]; te['ella']=(te.log+te.arb)/2
    for nm,tg in(('m',tr.hs-tr.as_),('t',tr.hs+tr.as_)):
        l=make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),Ridge(alpha=600)).fit(tr[C],tg); b=HistGradientBoostingRegressor(max_iter=120,max_leaf_nodes=7,min_samples_leaf=65,learning_rate=.035,l2_regularization=15,early_stopping=False,random_state=2609).fit(tr[C],tg); te['e'+nm]=(l.predict(te[C])+b.predict(te[C]))/2
    out.append(te)
o=pd.concat(out); o.to_pickle('/tmp/nfl/o2.pkl')
