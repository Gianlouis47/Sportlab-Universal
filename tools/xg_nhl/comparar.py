import json,random,sys,datetime as D
from math import log
from collections import defaultdict
sys.path.insert(0,'/home/claude/sportlab-universal')
from sportlab.projection import TeamForm,AbsenceImpact,project,CALIBRATION,nhl_starter
from dataclasses import replace
F={'LAK':'LA','TBL':'TB','NJD':'NJ','SJS':'SJ','UTA':'UTAH'}; f=lambda t:F.get(t,t)
C=CALIBRATION['nhl']; imp=lambda o:-o/(100-o) if o<0 else 100/(100+o)
odds=defaultdict(list)
for l in open('/tmp/probe/odds_hist.txt'):
    if l.startswith('OUT ["nhl"'):
        r=json.loads(l[4:])
        if r[4]=='post' and r[9] and r[9][3] and r[9][4]: odds[f(r[5]),f(r[6])].append((D.datetime.strptime(r[2][:16],'%Y-%m-%dT%H:%M')-D.timedelta(hours=8),imp(r[9][3])/(imp(r[9][3])+imp(r[9][4]))))
G=[]
gp=lambda s:{x.split(':')[0]:tuple(map(float,x.split(':')[1:])) for x in s.split(';')} if s!='-' else {}
for l in open('/tmp/probe/sout'):
    if l.startswith('OUT X'):
        p=l.split()[2:]; dt=D.datetime.strptime(p[3],'%Y-%m-%d'); o=[x for x in odds[f(p[1]),f(p[2])] if x[0].date()==dt.date()]
        G.append(dict(y=p[0][:4],h=f(p[1]),a=f(p[2]),d=dt,hs=int(p[4]),as_=int(p[5]),x=[float(v) for v in p[6:14]],o=o[0][1] if o else None,gk=((p[14],gp(p[15])),(p[16],gp(p[17])))))
G.sort(key=lambda g:g['d'])
base=[g for g in G if g['y']=='2022']; tot=sum(g['hs']+g['as_'] for g in base); K=[tot/sum(g['x'][i]+g['x'][4+i] for g in base) for i in(0,1)]
KG=sum(v[1] for g in base for _,d in g['gk'] for v in d.values())/sum(v[2] for g in base for _,d in g['gk'] for v in d.values())
def preds(w,s,i,gm):
    """gm: None sin portero | 'equipo' como hoy | 'liga' contra la liga | n = goles evitados sobre xG, prior n"""
    c=replace(C,shrink_games=s); H=defaultdict(list); L=[0,0.]; out=[]; prev=None; now=defaultdict(lambda:[0.,0.,0.]); old={}
    for g in G:
        if g['y']!=prev: H=defaultdict(list); L=[0,0.]; prev=g['y']; old=dict(now); now=defaultdict(lambda:[0.,0.,0.]); T=defaultdict(lambda:[0.,0.])
        A,B=H[g['h']],H[g['a']]
        if g['y']!='2022' and len(A)>=10 and len(B)>=10:
            tf=lambda n,v:TeamForm(n,len(v),sum(r[0] for r in v),sum(r[1] for r in v),(g['d']-v[-1][2]).days==1)
            ab={}
            for t,(st,_) in zip((g['h'],g['a']),g['gk']):
                n,b=now[st] if st in now else (0,0,0),old.get(st,(0,0,0)); z=[x+y/2 for x,y in zip(n,b)]
                if gm is None: ab[t]=[]
                elif gm=='equipo': ab[t]=[nhl_starter(st,z[:2],tuple(T[t]))]
                elif gm=='liga': ab[t]=[nhl_starter(st,z[:2],(0,0))]
                else: ab[t]=[AbsenceImpact(st,0.,(z[1]-KG*z[2])/(z[0]+gm)*27)]
            P=project('nhl',tf(g['h'],A),tf(g['a'],B),L[1]/L[0],absences=ab,calibration=c); out.append((g,P.covers(g['h'],0),P.total))
        hv,av=w*g['x'][i]*K[i]+(1-w)*g['hs'],w*g['x'][4+i]*K[i]+(1-w)*g['as_']
        H[g['h']].append((hv,av,g['d'])); H[g['a']].append((av,hv,g['d'])); L[0]+=2; L[1]+=hv+av
        for t,(_,dd) in zip((g['h'],g['a']),g['gk']):
            for q,v in dd.items():
                for j in range(3): now[q][j]+=v[j]
                T[t][0]+=v[0]; T[t][1]+=v[1]
    return out
m=lambda v:sum(v)/len(v); W=lambda g:g['hs']>g['as_']; ll=lambda p,y:-log(p if y else 1-p)
def sc(o,y): z=[x for x in o if x[0]['y']==y]; return m([ll(p,W(g)) for g,p,_ in z]),m([abs(t-g['hs']-g['as_']) for g,_,t in z])

from sportlab.evolve import RESAMPLES
from sportlab.projection import nhl_final_scores
import math
def exact(o,s): return None
act,new=preds(0,40,0,'equipo'),preds(1,10,1,'equipo'); alt=preds(1,10,1,None); act0=preds(0,40,0,None)
random.seed(7)
def show(n,a,b):
    print(n)
    for ys in(('2023',),('2024',),('2025',),('2026',),('2023','2024'),('2023','2024','2025','2026')):
        z=[(g,p,q,t,u) for (g,p,t),(_,q,u) in zip(a,b) if g['y'] in ys]; d=[ll(p,W(g))-ll(q,W(g)) for g,p,q,_,_ in z]
        w=sum(sum(random.choices(d,k=len(d)))>0 for _ in range(RESAMPLES))/RESAMPLES; T=lambda i:m([abs(x[i]-x[0]['hs']-x[0]['as_']) for x in z])
        print('  ','+'.join(ys),len(z),'hoy %.4f xG %.4f mejora %.4f confianza %.1f%% | error total hoy %.3f xG %.3f | acierta favorito hoy %.1f xG %.1f'%(m([ll(p,W(g)) for g,p,*_ in z]),m([ll(q,W(g)) for g,_,q,*_ in z]),m(d),100*w,T(3),T(4),100*m([(p>.5)==W(g) for g,p,*_ in z]),100*m([(q>.5)==W(g) for g,_,q,*_ in z])))
show('CON PORTERO',act,new); show('SIN PORTERO',act0,alt)
