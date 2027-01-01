# 2027-01-01T05:03:00
import json,time,zlib,base64,urllib.request as u
from concurrent.futures import ThreadPoolExecutor
def get(x):
    for k in range(5):
        try: return json.loads(u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read())
        except Exception as e:
            if '404' in str(e): return None
            time.sleep(1.5*(k+1))
    return 'FALLO'
names={}
def side(p):
    o=[]
    for k,c in(('forwards','F'),('defense','D'),('goalies','G')):
        for x in p.get(k,[]):
            m,s=(x.get('toi') or '0:0').split(':'); t=int(m)*60+int(s)
            names[x['playerId']]=x['name']['default']
            if not t: continue
            o.append([x['playerId'],c,t]+([x.get('goals',0),x.get('assists',0),x.get('sog',0),x.get('plusMinus',0),x.get('powerPlayGoals',0)] if c!='G' else [x.get('shotsAgainst',0),x.get('goalsAgainst',0),int(bool(x.get('starter')))]))
    return o
def one(i):
    d=get(f'https://api-web.nhle.com/v1/gamecenter/{i}/boxscore')
    if d=='FALLO': return (i,'FALLO')
    if not d or d.get('gameState') not in('OFF','FINAL') or 'playerByGameStats' not in d: return None
    H,A=d['homeTeam'],d['awayTeam']; p=d['playerByGameStats']
    return [i,d['gameDate'],d['startTimeUTC'],H['abbrev'],A['abbrev'],H.get('score'),A.get('score'),d.get('gameOutcome',{}).get('lastPeriodType'),side(p['homeTeam']),side(p['awayTeam'])]
ids=[f'{y}02{n:04d}' for y,m in((2022,1312),(2023,1312),(2024,1312),(2025,1312),(2026,720)) for n in range(1,m+1)]
t0=time.time()
with ThreadPoolExecutor(8) as ex: R=[r for r in ex.map(one,ids) if r]
bad=[r for r in R if r[1]=='FALLO']; R=[r for r in R if r[1]!='FALLO']
print('OUT INFO',len(R),len(bad),round(time.time()-t0))
b=base64.b64encode(zlib.compress(json.dumps([R,names],separators=(',',':')).encode(),9)).decode()
for k in range(0,len(b),8000): print('OUT Z',b[k:k+8000])
