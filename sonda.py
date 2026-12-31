# 2026-12-31T01:01:42
import json,math,time,urllib.request as u
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
def get(x):
    for k in range(4):
        try: return json.loads(u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read())
        except Exception as e:
            if '404' in str(e): return None
            time.sleep(1.5*(k+1))
    return None
KIND=lambda t: 'defl' if t in('tip-in','deflected','bat','cradle','poke','between-legs') else 'snap' if t in('snap','slap') else 'wrap' if t=='wrap-around' else t or 'na'
def parse(d):
    H,A=d['homeTeam'],d['awayTeam']; out=[]; last={}
    for p in d.get('plays',[]):
        if p['typeDescKey'] not in('shot-on-goal','missed-shot','goal') or p['periodDescriptor'].get('periodType')=='SO': continue
        q=p.get('details',{}); 
        if 'xCoord' not in q: continue
        home=q['eventOwnerTeamId']==H['id']; sit=p.get('situationCode','1551'); side=p.get('homeTeamDefendingSide')
        x,y=q['xCoord'],q['yCoord']; right=(side=='left')==home if side else x>0
        dx=(89-x) if right else (89+x); dist=math.hypot(dx,y); ang=abs(math.degrees(math.atan2(abs(y),dx)))
        m,s=p['timeInPeriod'].split(':'); t=p['periodDescriptor']['number']*3000+int(m)*60+int(s)
        reb=home in last and 0<=t-last[home]<=3; last[home]=t
        empty=sit[3 if not home else 0]=='0'   # portero rival fuera
        own,riv=(int(sit[2]),int(sit[1])) if home else (int(sit[1]),int(sit[2]))
        out.append((home,min(9,int(dist//8)),min(3,int(ang//25)),KIND(q.get('shotType')),reb,(own>riv)-(own<riv),empty,p['typeDescKey']=='goal'))
    return H['abbrev'],A['abbrev'],d['gameDate'],H.get('score'),A.get('score'),out
def one(i):
    d=get(f'https://api-web.nhle.com/v1/gamecenter/{i}/play-by-play')
    if not d or d.get('gameState') not in('OFF','FINAL'): return None
    try: return (i,)+parse(d)
    except Exception as e: return (i,'ERR',str(e))
ids=[f'{y}02{n:04d}' for y,m in((2024,1312),(2025,1312),(2026,720)) for n in range(1,m+1)]
t0=time.time()
with ThreadPoolExecutor(8) as ex: R=[r for r in ex.map(one,ids) if r]
bad=[r for r in R if r[1]=='ERR']; R=[r for r in R if r[1]!='ERR']
print('OUT INFO',len(R),len(bad),bad[:2],round(time.time()-t0))
N,G=defaultdict(float),defaultdict(float)
tr=[s for r in R if r[0][:4]=='2024' for s in r[6] if not s[6]]
base=sum(s[7] for s in tr)/len(tr)
def keys(s): return [(s[1],),(s[1],s[2]),(s[1],s[2],s[4]),(s[1],s[2],s[4],s[5]),(s[1],s[2],s[4],s[5],s[3])]
for s in tr:
    for k in keys(s): N[k]+=1; G[k]+=s[7]
def xg(s):
    p=base
    for k in keys(s): p=(G[k]+60*p)/(N[k]+60)
    return p
for y in('2024','2025','2026'):
    z=[(xg(s),s[7]) for r in R if r[0][:4]==y for s in r[6] if not s[6]]
    print('OUT CAL',y,len(z),'xG %.4f real %.4f logloss %.5f base %.5f'%(sum(a for a,_ in z)/len(z),sum(b for _,b in z)/len(z),-sum(math.log(a if b else 1-a) for a,b in z)/len(z),-sum(math.log(base if b else 1-base) for _,b in z)/len(z)))
for r in R:
    if r[0][:4]=='2024': continue
    v=[]
    for h in(True,False):
        q=[s for s in r[6] if s[0]==h and not s[6]]; v+=[round(sum(xg(s) for s in q),2),round(sum(xg(s) for s in q if s[5]==0),2),len(q),sum(s[7] for s in q)]
    print('OUT X',*r[0:6],*v)
