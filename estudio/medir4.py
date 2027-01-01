import pickle,sys,numpy as np
sys.path.insert(0,'/home/claude/sportlab-universal')
from sportlab.models import nhl_ml as m
B=pickle.load(open('/tmp/probe/B.pkl','rb')); real,_=m.history(B); r=m.Ratings(); X=[];sc=[]
for g in B:
    r.start(g.season)
    if r.ready(g.home,g.away):
        on={t:{p[0] for p in g.skaters[t]} for t in(g.home,g.away)}
        ch={t:{w:0. for w,_ in r.lineup[t] if w not in on[t] and r.tally[t][w][1]/r.tally[t][w][0]>=720} for t in on}
        X.append([real[len(X)]['x'][0],*(r.strength(g.home,r.lineup[g.home],ch[g.home])-r.strength(g.away,r.lineup[g.away],ch[g.away]))])
    r.update(g)
X=np.array(X);S=np.array([x['season'] for x in real]);Y=np.array([x['won'] for x in real]);ok=S>=2023;q=np.full(len(S),np.nan);b=1/(1+np.exp(-X[:,0]))
for s in(2023,2024,2025,2026): q[S==s]=m.learn([x for x in real if x['season']<s]).predict_proba(X[S==s])[:,1]
ll=lambda p:np.where(Y,-np.log(p),-np.log(1-p)); d=ll(b)-ll(q); rng=np.random.default_rng(3)
print(ok.sum(),'bajas',ll(b)[ok].mean(),'->',ll(q)[ok].mean(),np.mean((b[ok]>.5)==Y[ok]),np.mean((q[ok]>.5)==Y[ok]),'conf',np.mean([rng.choice(d[ok],ok.sum()).sum()>0 for _ in range(10000)]),[round(d[S==s].mean()*1e4) for s in(2023,2024,2025,2026)])
for lo_,hi in((.5,.55),(.55,.6),(.6,.65),(.65,1)):
    f=np.maximum(q,1-q);k=ok&(f>=lo_)&(f<hi); print(lo_,hi,k.sum(),'dice',f[k].mean().round(3),'pasa',np.mean((q[k]>.5)==Y[k]).round(3))
import json
from datetime import datetime as DT,timedelta
n=lambda o:float(str(o).replace('+','')) if o not in(None,'') and str(o).replace('+','').replace('-','').replace('.','').isdigit() and abs(float(str(o)))>=100 else None
imp=lambda o:-o/(100-o) if o<0 else 100/(100+o)
F={'LA':'LAK','TB':'TBL','NJ':'NJD','SJ':'SJS','UTAH':'UTA'}; fx=lambda t:F.get(t,t); od={}
for l in open('/tmp/probe/oddsh_h.txt'):
    if l.startswith('OUT Q'):
        o=json.loads(l[6:]); dd=str((DT.strptime(o[2][:16],'%Y-%m-%dT%H:%M')-timedelta(hours=8)).date()); od[dd,fx(o[3])]=(n(o[8]),n(o[9]),n(o[14]),n(o[15]))
for l in open('/tmp/probe/odds_hist.txt'):
    if l.startswith('OUT ["nhl"'):
        r_=json.loads(l[4:])
        if r_[9]: od[str((DT.strptime(r_[2][:16],'%Y-%m-%dT%H:%M')-timedelta(hours=8)).date()),fx(r_[5])]=(r_[9][3],r_[9][4],None,None)
K=[(str(g.day),g.home) for g in B]; rt=m.Ratings(); ks=[]
for g in B:
    rt.start(g.season)
    if rt.ready(g.home,g.away): ks.append((str(g.day),g.home))
    rt.update(g)
fair=lambda a,b:imp(a)/(imp(a)+imp(b)) if a and b and 1.01<imp(a)+imp(b)<1.12 else np.nan
hc=np.array([fair(*od[k][:2]) if k in od else np.nan for k in ks]); ho=np.array([fair(*od[k][2:]) if k in od else np.nan for k in ks])
z=ok&~np.isnan(hc); print('\ncuotas',z.sum(),[int((z&(S==s)).sum()) for s in(2023,2024,2025,2026)],'casa %.4f modelo %.4f antes %.4f'%(ll(hc)[z].mean(),ll(q)[z].mean(),ll(b)[z].mean()),'acierta casa %.3f modelo %.3f'%(np.mean((hc[z]>.5)==Y[z]),np.mean((q[z]>.5)==Y[z])))
for a in(.1,.2,.3,.4,.5,.6):
    w=a*q+(1-a)*hc; d=(ll(hc)-ll(w))[z]; print('modelo',a,round(ll(w)[z].mean(),4),'conf vs casa %.1f%%'%(100*np.mean([rng.choice(d,len(d)).sum()>0 for _ in range(3000)])),[round((ll(hc)-ll(w))[z&(S==s)].mean()*1e4,1) for s in(2023,2024,2025,2026)],'| antes',round(ll(a*b+(1-a)*hc)[z].mean(),4))
zo=ok&~np.isnan(ho)&~np.isnan(hc); print('apertura',zo.sum(),'%.4f cierre %.4f modelo %.4f mitad %.4f'%tuple(ll(x)[zo].mean() for x in(ho,hc,q,(q+ho)/2)))
def roi(p,ix,mask,th):
    u=[]
    for i in np.where(mask)[0]:
        o=od[ks[i]][ix:ix+2]
        if not all(o): continue
        for pr,x,wn in((p[i],o[0],Y[i]),(1-p[i],o[1],not Y[i])):
            dd=1+(100/-x if x<0 else x/100)
            if pr*dd-1>th: u.append(dd*wn-1)
    return 'n %d %+.1f%% +-%.1f'%(len(u),100*np.mean(u),196*np.std(u)/len(u)**.5)
for th in(0,.03,.06,.1): print('th',th,'cierre',roi(q,0,z,th),'| mezcla 50',roi((q+hc)/2,0,z,min(th,.03)),'| apertura',roi(q,2,zo,th))
print('por temporada cierre th6',[roi(q,0,z&(S==s),.06) for s in(2023,2024,2025,2026)])
