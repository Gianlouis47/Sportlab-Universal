import warnings; warnings.filterwarnings('ignore')
import pandas as pd,numpy as np,json,sys
from collections import defaultdict
from scipy.stats import norm
sys.path.insert(0,'/home/claude/sportlab-universal')
from sportlab.projection import TeamForm,project,CALIBRATION
C=CALIBRATION['nba']; imp=lambda o:-o/(100-o) if o<0 else 100/(100+o)
U=['game_id','season','season_type','game_date','athlete_id','team_id','minutes','field_goals_made','field_goals_attempted','free_throws_made','free_throws_attempted','offensive_rebounds','defensive_rebounds','assists','steals','blocks','turnovers','fouls','points','starter','reason','home_away','team_score','opponent_team_score']
d=pd.concat([pd.read_csv(f'/tmp/nba/pl{y}.csv',usecols=U) for y in range(2022,2028)]); d=d[d.season_type==2].copy(); d['minutes']=d.minutes.fillna(0)
d['gs']=(d.points+.4*d.field_goals_made-.7*d.field_goals_attempted-.4*(d.free_throws_attempted-d.free_throws_made)+.7*d.offensive_rebounds+.3*d.defensive_rebounds+d.steals+.7*d.assists+.7*d.blocks-.4*d.fouls-d.turnovers).fillna(0)
od={}
for l in open('/tmp/probe/odds_hist.txt'):
    if l.startswith('OUT ["nba"'):
        r=json.loads(l[4:])
        if r[4]=='post' and r[9] and r[9][1] is not None and r[9][2] and r[9][3] and r[9][4]: od[int(r[1])]=r[9]
play=d[d.minutes>0]; tm=d.groupby(['game_id','team_id']).first().reset_index()
G=tm[tm.home_away=='home'].merge(tm[tm.home_away=='away'],on='game_id',suffixes=('_h','_a')).sort_values(['game_date_h','game_id'])
PG={k:v[['athlete_id','minutes','gs']].values for k,v in play.groupby(['game_id','team_id'])}
cur=None; rows=[]
for r in G.itertuples():
    if r.season_h!=cur:
        cur=r.season_h; T=defaultdict(lambda:[0,0.,0.,None]); L=[0,0.]; A=defaultdict(lambda:defaultdict(lambda:[0,0.,0.,-1])); lg=[0.,0.]
    x,y=T[r.team_id_h],T[r.team_id_a]; dt=pd.Timestamp(r.game_date_h); ph,pa=PG.get((r.game_id,r.team_id_h)),PG.get((r.game_id,r.team_id_a))
    if ph is None or pa is None or not r.team_score_h>0: continue
    if x[0]>=10 and y[0]>=10:
        rate=lg[1]/lg[0]; out=[]
        for t,p,n in((r.team_id_h,ph,x[0]),(r.team_id_a,pa,y[0])):
            here=set(p[:,0]); v=0; mi=0; new=0
            for i,(k,mm,gg,last) in A[t].items():
                if i in here or n-last>40: continue
                if mm/max(k,1)>=12:   # rotacion
                    v+=(mm/n)*(((gg+150*rate*.75)/(mm+150))-rate*.75); mi+=mm/n; new+=(mm/k)*(n-last<=1)
            out.append((v,mi,new))
        b=lambda t:t[3]==dt-pd.Timedelta(days=1); p=project('nba',TeamForm('H',x[0],x[1],x[2],b(x)),TeamForm('A',y[0],y[1],y[2],b(y)),L[1]/L[0],absences={'H':[],'A':[]})
        rows.append((r.game_id,cur,p.margin,p.total,r.team_score_h-r.team_score_a,r.team_score_h+r.team_score_a,out[0][0]-out[1][0],out[0][0]+out[1][0],out[0][1]-out[1][1],out[0][2],out[1][2]))
    for t,p,z,u,w in((r.team_id_h,ph,x,r.team_score_h,r.team_score_a),(r.team_id_a,pa,y,r.team_score_a,r.team_score_h)):
        z[0]+=1; z[1]+=u; z[2]+=w; z[3]=dt
        for i,mm,gg in p: q=A[t][i]; q[0]+=1; q[1]+=mm; q[2]+=gg; q[3]=z[0]; lg[0]+=mm; lg[1]+=gg
    L[0]+=2; L[1]+=r.team_score_h+r.team_score_a
o=pd.DataFrame(rows,columns='id y m t M T dv sv dm nh na'.split()); o.to_pickle('/tmp/nba/bajas.pkl'); print(len(o),'valor ausente medio',o.sv.mean().round(2))
tr=o[o.y<=2024]; te=o[o.y>=2025].copy(); k=(tr.dv*(tr.M-tr.m)).sum()/(tr.dv**2).sum(); kt=(tr.sv*(tr['T']-tr.t)).sum()/(tr.sv**2).sum(); print('puntos por unidad de valor: margen %.2f total %.2f'%(k,kt))
rg=np.random.default_rng(7); te['m2']=te.m+k*te.dv; te['t2']=te.t+kt*te.sv
def ll(m,M): p=norm.cdf(m/14.4); return -np.log(np.where(M>0,p,1-p))
for y in(2025,2026,2027,0):
    q=te if not y else te[te.y==y]; a,b=ll(q.m,q.M),ll(q.m2,q.M); e,f=abs(q.M-q.m).values,abs(q.M-q.m2).values
    c=lambda v:100*(rg.choice(v,(2000,len(v))).mean(1)>0).mean()
    print(y or 'todas',len(q),'sorpresa %.4f->%.4f (%.1f%%) margen %.3f->%.3f (%.1f%%) total %.3f->%.3f acierta %.1f->%.1f'%(a.mean(),b.mean(),c(a-b),e.mean(),f.mean(),c(e-f),abs(q['T']-q.t).mean(),abs(q['T']-q.t2).mean(),100*((q.m>0)==(q.M>0)).mean(),100*((q.m2>0)==(q.M>0)).mean()))
q=te[te.id.isin(od)].copy(); sp=np.array([-od[i][1] for i in q.id]); mk=np.array([imp(od[i][3])/(imp(od[i][3])+imp(od[i][4])) for i in q.id]); w=(q.M>0).values; l=lambda p:-np.log(np.where(w,p,1-p))
print('con linea',len(q),'margen: sin bajas %.3f con bajas %.3f casa %.3f'%(abs(q.M-q.m).mean(),abs(q.M-q.m2).mean(),abs(q.M-sp).mean()),'| sorpresa %.4f %.4f %.4f'%(l(norm.cdf(q.m/14.4)).mean(),l(norm.cdf(q.m2/14.4)).mean(),l(mk).mean()))
for ww in(.1,.2,.3): print('casa+%d%%'%(100*ww),'margen %.3f'%abs(q.M-((1-ww)*sp+ww*q.m2)).mean(),'sorpresa %.4f'%l((1-ww)*mk+ww*norm.cdf(q.m2/14.4)).mean(), 'conf vs casa %.1f'%(100*(rg.choice(l(mk)-l((1-ww)*mk+ww*norm.cdf(q.m2/14.4)),(2000,len(q))).mean(1)>0).mean()))
s=norm.cdf(q.m2/14.4)-mk
for t in(.05,.1):
    z=abs(s)>=t; hh=(s>0)[z]; win=hh==w[z]; od2=np.array([od[i][3] if a else od[i][4] for i,a in zip(q.id[z],hh)]); print('contra la casa %d+'%(100*t),z.sum(),'gana %.1f casa %.1f resultado %+.1f%%'%(100*win.mean(),100*np.where(hh,mk[z],1-mk[z]).mean(),100*np.where(win,np.where(od2>0,od2/100,100/-od2),-1).mean()))
