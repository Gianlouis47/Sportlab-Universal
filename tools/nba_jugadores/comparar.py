import warnings; warnings.filterwarnings('ignore')
import pandas as pd,numpy as np,json
from collections import defaultdict
from scipy.stats import norm
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
imp=lambda o:-o/(100-o) if o<0 else 100/(100+o)
U=['game_id','season','season_type','game_date','athlete_id','team_id','minutes','field_goals_made','field_goals_attempted','free_throws_made','free_throws_attempted','offensive_rebounds','defensive_rebounds','assists','steals','blocks','turnovers','fouls','points','plus_minus','home_away','team_score','opponent_team_score']
d=pd.concat([pd.read_csv(f'/tmp/nba/pl{y}.csv',usecols=U) for y in range(2022,2028)]); d=d[(d.season_type==2)&(d.minutes>0)].copy()
d['plus_minus']=pd.to_numeric(d.plus_minus,errors='coerce').fillna(0)
d['gs']=(d.points+.4*d.field_goals_made-.7*d.field_goals_attempted-.4*(d.free_throws_attempted-d.free_throws_made)+.7*d.offensive_rebounds+.3*d.defensive_rebounds+d.steals+.7*d.assists+.7*d.blocks-.4*d.fouls-d.turnovers).fillna(0)
b=pd.read_pickle('/tmp/nba/bajas.pkl').set_index('id')
PG={k:v[['athlete_id','minutes','points','gs','plus_minus']].values for k,v in d.groupby(['game_id','team_id'])}
g=d.groupby(['game_id','team_id']).first().reset_index(); G=g[g.home_away=='home'].merge(g[g.home_away=='away'],on='game_id',suffixes=('_h','_a')).sort_values(['game_date_h','game_id'])
S=defaultdict(lambda:np.zeros(6)); M=defaultdict(list); DA=defaultdict(lambda:[0.,0.]); L=[.48,.36,1.]; cur=None; elo=defaultdict(lambda:1500.); last={}; rows=[]
def team(p,lp,lg):
    ids=p[:,0]; mu=[]; 
    for i in ids:
        h=M[i][-12:]
        mu.append((sum(x*.85**k for k,x in enumerate(h[::-1]))+10*.6)/(sum(.85**k for k in range(len(h)))+.6))
    mu=np.clip(np.array(mu),.05,42); 
    for _ in range(4): mu=np.minimum(mu*240/mu.sum(),40)
    s=np.array([S[i] for i in ids]); m=s[:,0]
    return (mu*(s[:,1]+300*lp)/(m+300)).sum(),(mu*(s[:,2]+300*lg*.85)/(m+300)).sum(),(mu*s[:,3]/(m+800)).sum()
for r in G.itertuples():
    if r.season_h!=cur:
        cur=r.season_h
        for i in list(S): S[i]=S[i]*.5
        for t in list(elo): elo[t]=1500+.7*(elo[t]-1500)
        DA=defaultdict(lambda:[0.,0.])
    h,a=r.team_id_h,r.team_id_a; ph,pa=PG.get((r.game_id,h)),PG.get((r.game_id,a)); dt=pd.Timestamp(r.game_date_h); mg=r.team_score_h-r.team_score_a
    if ph is None or pa is None or len(ph)<5 or len(pa)<5: continue
    if r.game_id in b.index:
        x,y=team(ph,L[0],L[1]),team(pa,L[0],L[1]); al=lambda t:(DA[t][1]+10*L[2])/(DA[t][0]+10)/L[2]; q=b.loc[r.game_id]; rst=lambda t:min((dt-last.get(t,dt-pd.Timedelta(days=5))).days,5)
        rows.append(dict(id=r.game_id,y=cur,mod=q.m,modt=q.t,dv=q.dv,sv=q.sv,pp=x[0]*al(a)-y[0]*al(h),pt=x[0]*al(a)+y[0]*al(h),gs=x[1]-y[1],pm=x[2]-y[2],elo=elo[h]-elo[a],rh=rst(h),ra=rst(a),M=mg,T=r.team_score_h+r.team_score_a))
    for t,p,u in((h,ph,r.team_score_a),(a,pa,r.team_score_h)):
        for i,mm,pt,gs,pm in p: S[i]=S[i]*.985+np.array([mm,pt,gs,pm,0,0]); M[i].append(mm)
        DA[t][0]+=1; DA[t][1]+=u; last[t]=dt; L[2]=L[2]*.998+.002*u if L[2]>1 else 113.; L[0]=L[0]*.999+.001*p[:,2].sum()/p[:,1].sum(); L[1]=L[1]*.999+.001*p[:,3].sum()/p[:,1].sum()
    e=1/(1+10**(-(elo[h]-elo[a]+60)/400)); k=20*np.log(abs(mg)+1)*.8*((mg>0)-e); elo[h]+=k; elo[a]-=k
o=pd.DataFrame(rows); X=['mod','modt','dv','sv','pp','pt','gs','pm','elo','rh','ra']
def fit(X,tg,tr,te):
    l=make_pipeline(StandardScaler(),Ridge(alpha=50)).fit(tr[X],tr[tg]); t=HistGradientBoostingRegressor(max_iter=100,max_leaf_nodes=7,min_samples_leaf=65,learning_rate=.035,l2_regularization=15,early_stopping=False,random_state=1).fit(tr[X],tr[tg]); return (l.predict(te[X])+t.predict(te[X]))/2
out=[]
for y in(2024,2025,2026,2027):
    tr,te=o[o.y<y],o[o.y==y].copy(); te['ap']=fit(X,'M',tr,te); te['apt']=fit(X,'T',tr,te); k=(tr.dv*(tr.M-tr['mod'])).sum()/(tr.dv**2).sum(); te['baj']=te['mod']+k*te.dv; te['soloj']=fit(['pp','gs','pm','rh','ra'],'M',tr,te); out.append(te)
q=pd.concat(out); w=(q.M>0).values; rg=np.random.default_rng(7); ll=lambda m:-np.log(np.where(w,norm.cdf(m/14.2),1-norm.cdf(m/14.2)))
for n,c in(('puntos por equipo','mod'),('+ bajas (lo de hoy)','baj'),('solo jugadores (ella)','soloj'),('todo junto aprendido','ap')): print('%-24s'%n,len(q),'margen %.3f sorpresa %.4f acierta %.1f'%(abs(q.M-q[c]).mean(),ll(q[c]).mean(),100*((q[c]>0)==w).mean()))
cf=lambda v:100*(rg.choice(v,(2000,len(v))).mean(1)>0).mean()
print('aprendido vs lo de hoy: sorpresa %.1f margen %.1f'%(cf(ll(q.baj)-ll(q.ap)),cf(abs(q.M-q.baj).values-abs(q.M-q.ap).values)),{y:round((abs(q.M-q.baj)-abs(q.M-q.ap))[q.y==y].mean(),3) for y in(2024,2025,2026,2027)}); print('total: hoy %.3f aprendido %.3f conf %.1f'%(abs(q['T']-q.modt).mean(),abs(q['T']-q.apt).mean(),cf(abs(q['T']-q.modt).values-abs(q['T']-q.apt).values)))
od={}
for l in open('/tmp/probe/odds_hist.txt'):
    if l.startswith('OUT ["nba"'):
        r=json.loads(l[4:])
        if r[4]=='post' and r[9] and r[9][1] is not None and r[9][2] and r[9][3] and r[9][4]: od[int(r[1])]=r[9]
z=q[q.id.isin(od)].copy(); z['sp']=[-od[i][1] for i in z.id]; z['tl']=[od[i][2] for i in z.id]; w=(z.M>0).values; mk=np.array([imp(od[i][3])/(imp(od[i][3])+imp(od[i][4])) for i in z.id]); L2=lambda p:-np.log(np.where(w,p,1-p)); P=norm.cdf(z.ap/14.2)
print('con linea',len(z),'margen: hoy %.3f aprendido %.3f casa %.3f'%tuple(abs(z.M-z[c]).mean() for c in('baj','ap','sp')),'total aprendido %.3f casa %.3f'%(abs(z['T']-z.apt).mean(),abs(z['T']-z.tl).mean()),'sorpresa aprendido %.4f casa %.4f'%(L2(P).mean(),L2(mk).mean()))
for ww in(.1,.2,.3,.4): print('casa + %d%%'%(100*ww),'sorpresa %.4f conf %.1f | margen %.3f conf %.1f'%(L2((1-ww)*mk+ww*P).mean(),cf(L2(mk)-L2((1-ww)*mk+ww*P)),abs(z.M-((1-ww)*z.sp+ww*z.ap)).mean(),cf(abs(z.M-z.sp).values-abs(z.M-((1-ww)*z.sp+ww*z.ap)).values)))
for t in(.05,.08,.12):
    s=abs(P-mk)>=t; hh=(P>mk)[s]; win=hh==w[s]; o2=np.array([od[i][3] if a else od[i][4] for i,a in zip(z.id[s],hh)]); pay=np.where(win,np.where(o2>0,o2/100,100/-o2),-1); print('contra la casa %d+'%(100*t),s.sum(),'gana %.1f casa %.1f resultado %+.1f%% (+-%.1f)'%(100*win.mean(),100*np.where(hh,mk[s],1-mk[s]).mean(),100*pay.mean(),196*pay.std()/len(pay)**.5))
