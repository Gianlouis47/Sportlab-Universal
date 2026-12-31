import warnings; warnings.filterwarnings('ignore')
import pandas as pd,numpy as np,json,sys,datetime as DT
from collections import defaultdict
from scipy.stats import norm
sys.path.insert(0,'/home/claude/sportlab-universal')
from sportlab.projection import TeamForm,project,CALIBRATION
from dataclasses import replace
C=CALIBRATION['nba']; imp=lambda o:-o/(100-o) if o<0 else 100/(100+o)
b=pd.concat([pd.read_csv(f'/tmp/nba/box{y}.csv') for y in range(2022,2028)]); b=b[b.season_type==2]
b['pos']=b.field_goals_attempted+.44*b.free_throws_attempted-b.offensive_rebounds+b.total_turnovers
h=b[b.team_home_away=='home'].set_index('game_id'); a=b[b.team_home_away=='away'].set_index('game_id'); g=h.join(a,lsuffix='_h',rsuffix='_a',how='inner'); print('juegos',len(g),'posesiones sin dato',int(g.pos_h.isna().sum()),'media',round(g.pos_h.mean(),1))
g=g[g.team_score_h.gt(0)&g.pos_h.gt(50)&g.pos_a.gt(50)].reset_index().sort_values(['game_date_h','game_id'])
od={}
for l in open('/tmp/probe/odds_hist.txt'):
    if l.startswith('OUT ["nba"'):
        r=json.loads(l[4:])
        if r[4]=='post' and r[9] and r[9][1] is not None and r[9][2] and r[9][3] and r[9][4]: od[int(r[1])]=r[9]
rows=[]
def run(sh,mode):
    c=replace(C,shrink_games=sh); H=None; out={}
    for r in g.itertuples():
        if r.season_h!=H: H=r.season_h; T=defaultdict(lambda:[0,0.,0.,0.,0.,None]); L=[0,0.,0.]
        x,y=T[r.team_id_h],T[r.team_id_a]; d=pd.Timestamp(r.game_date_h); pos=(r.pos_h+r.pos_a)/2
        if x[0]>=10 and y[0]>=10:
            b2=lambda t:t[5]==d-pd.Timedelta(days=1); lgp=L[1]/L[0]; lgpace=L[2]/L[0]
            f=lambda n,t:TeamForm(n,t[0],t[1],t[2],b2(t))
            p=project('nba',f('H',x),f('A',y),lgp,absences={'H':[],'A':[]},calibration=c)
            m,t=p.margin,p.total
            if mode=='100':
                pc=lambda z:(z[3]+sh*lgpace)/(z[0]+sh); q=pc(x)*pc(y)/lgpace/100
                hs=(c.home_advantage+c.back_to_back*(b2(y)-b2(x))); m=(m-hs)*q+hs; t=t*q
            out[r.game_id]=(m,t)
        ph,pa=r.team_score_h,r.team_score_a
        if mode=='100': ph,pa=100*ph/pos,100*pa/pos
        ot=max(0,round((pos-100)/11)) if False else 0
        for z,u,v in((x,ph,pa),(y,pa,ph)): z[0]+=1; z[1]+=u; z[2]+=v; z[3]+=pos; z[5]=d
        L[0]+=2; L[1]+=ph+pa; L[2]+=2*pos
    return out
G=g.set_index('game_id'); M=(G.team_score_h-G.team_score_a); TT=G.team_score_h+G.team_score_a; S=G.season_h
def ev(o,ys):
    k=[i for i in o if S[i] in ys]; m=np.array([o[i][0] for i in k]); t=np.array([o[i][1] for i in k]); m0=M[k].values; w=m0>0; p=norm.cdf(m/14.4)
    return -np.log(np.where(w,p,1-p)),abs(m-m0),abs(t-TT[k].values),(m>0)==w,k
R={}
for mode in('pts','100'):
    for sh in(8,11,15,20,28): R[mode,sh]=run(sh,mode); e=ev(R[mode,sh],[2022,2023]); print(mode,sh,'ajuste 2022-23: sorpresa %.4f margen %.3f total %.3f'%tuple(x.mean() for x in e[:3]))
b1=min((s for s in(8,11,15,20,28)),key=lambda s:ev(R['100',s],[2022,2023])[0].mean()); print('elegido',b1)
rg=np.random.default_rng(7); A,B=R['pts',15],R['100',b1]
for ys in([2024],[2025],[2026],[2027],[2024,2025,2026,2027]):
    e,f=ev(A,ys),ev(B,ys); c=[100*(rg.choice(e[i]-f[i],(2000,len(e[i]))).mean(1)>0).mean() for i in range(3)]
    print(ys,len(e[0]),'nuestro %.4f %.3f %.3f %.1f%%'%(*[x.mean() for x in e[:3]],100*e[3].mean()),'| por 100 %.4f %.3f %.3f %.1f%%'%(*[x.mean() for x in f[:3]],100*f[3].mean()),'| confianza ganador %.1f margen %.1f total %.1f'%tuple(c))
k=[i for i in B if i in od]; w=np.array([M[i]>0 for i in k]); mk=np.array([imp(od[i][3])/(imp(od[i][3])+imp(od[i][4])) for i in k]); pb=norm.cdf(np.array([B[i][0] for i in k])/14.4); ll=lambda p:-np.log(np.where(w,p,1-p))
print('con cuota',len(k),'casa %.4f %.1f%% por100 %.4f %.1f%%'%(ll(mk).mean(),100*((mk>.5)==w).mean(),ll(pb).mean(),100*((pb>.5)==w).mean()))
for q in(.1,.2): d=ll(mk)-ll((1-q)*mk+q*pb); print('casa + %d%%'%(100*q),'%.4f confianza %.1f'%(d.mean(),100*(rg.choice(d,(2000,len(d))).mean(1)>0).mean()))
for t in(.05,.10,.15):
    s=abs(pb-mk)>=t; hh=pb[s]>mk[s]; win=hh==w[s]; o=np.array([od[i][3] if x else od[i][4] for i,x in zip(np.array(k)[s],hh)]); pr=np.where(hh,mk[s],1-mk[s]); pay=np.where(win,np.where(o>0,o/100,100/-o),-1); se=pay.std()/len(pay)**.5
    print('contra la casa %d+ pts'%(100*t),s.sum(),'gana %.1f casa decia %.1f resultado %+.1f%% (+-%.1f)'%(100*win.mean(),100*pr.mean(),100*pay.mean(),196*se))
print('--- separado')
def cmp(n,A,B,ys=(2024,2025,2026,2027)):
    e,f=ev(A,ys),ev(B,ys); print(n,len(e[0]),' '.join('%s %.4f->%.4f (%.1f%%)'%(x,e[i].mean(),f[i].mean(),100*(rg.choice(e[i]-f[i],(2000,len(e[i]))).mean(1)>0).mean()) for i,x in enumerate(('sorpresa','margen','total'))),'acierta %.1f->%.1f'%(100*e[3].mean(),100*f[3].mean()))
for s in(8,15): cmp('solo posesiones, peso %d'%s,R['pts',s],R['100',s])
cmp('solo peso 15->8',R['pts',15],R['pts',8]); cmp('solo peso 15->11',R['pts',15],R['pts',11])
for y in(2024,2025,2026,2027): cmp('  posesiones %d'%y,R['pts',15],R['100',15],[y])
q=.1; k=[i for i in R['pts',15] if i in od]
for n,o in(('puntos',R['pts',15]),('por 100',R['100',15])):
    mg=np.array([.9*-od[i][1]+.1*o[i][0] for i in k]); tt=np.array([.9*od[i][2]+.1*o[i][1] for i in k]); print('mezcla 90%% casa con %s: margen %.3f total %.3f'%(n,abs(mg-M[k]).mean(),abs(tt-TT[k]).mean()))
