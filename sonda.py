# 2027-01-01T05:48:13
import json,time,zlib,base64,sys,urllib.request as u
from concurrent.futures import ThreadPoolExecutor
YEARS=(2024,2025,2026)
def get(x):
    for k in range(5):
        try: return json.loads(u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0'}),timeout=60).read())
        except Exception as e:
            if '404' in str(e): return None
            time.sleep(1.5*(k+1))
    return None
M='https://statsapi.mlb.com/api/v1/'; S={}; who=set(); t0=time.time()
for y in YEARS:
    for m in range(3,12):
        d=get(f'{M}schedule?sportId=1&startDate={y}-{m:02d}-01&endDate={y}-{m:02d}-{30 if m in(4,6,9,11) else 31}&gameType=R&hydrate=linescore,weather,officials,probablePitcher') or {}
        for x in d.get('dates',[]):
            for g in x['games']:
                if g['status'].get('codedGameState')=='F' and g['gamePk'] not in S:
                    l=g.get('linescore',{}).get('innings',[]); o=[z['official']['id'] for z in g.get('officials',[]) if z['officialType']=='Home Plate']; w=g.get('weather',{})
                    S[g['gamePk']]=[g['officialDate'],g['gameDate'],g['venue']['id'],g['doubleHeader'],g.get('dayNight'),w.get('temp'),w.get('wind'),o[0] if o else 0,[[i.get('away',{}).get('runs',0),i.get('home',{}).get('runs',0)] for i in l],[g['teams'][z].get('probablePitcher',{}).get('id',0) for z in('home','away')]]
print('OUT INFO calendario',len(S),round(time.time()-t0),flush=True)
B=('plateAppearances','atBats','hits','doubles','triples','homeRuns','baseOnBalls','hitByPitch','strikeOuts','sacFlies','runs')
P=('outs','battersFaced','strikeOuts','baseOnBalls','hitByPitch','homeRuns','hits','runs','numberOfPitches')
def one(k):
    b=get(f'{M}game/{k}/boxscore')
    if not b: return [k,None]
    r=[k]
    for z in('home','away'):
        t=b['teams'][z]; pl=t['players']; bat=[]
        for i in t['batters']:
            p=pl.get(f'ID{i}'); q=p and p['stats'].get('batting')
            if q and p.get('battingOrder'): bat.append([i,int(p['battingOrder']),p['position']['abbreviation'],*[q.get(n,0) for n in B]])
        pit=[[i,*[pl[f'ID{i}']['stats'].get('pitching',{}).get(n,0) for n in P]] for i in t['pitchers']]
        r.append([t['team']['id'],t['team'].get('abbreviation'),t['teamStats']['batting'].get('runs'),bat,pit])
    return r
with ThreadPoolExecutor(12) as ex: R=list(ex.map(one,S))
bad=[r for r in R if r[1] is None]; R=[r for r in R if r[1] is not None]
for r in R:
    for t in r[1:]: who|={x[0] for x in t[3]}|{x[0] for x in t[4]}
who=sorted(who); H={}
for k in range(0,len(who),150):
    for p in (get(M+'people?personIds='+','.join(map(str,who[k:k+150]))) or {}).get('people',[]): H[p['id']]=[p['fullName'],p.get('batSide',{}).get('code'),p.get('pitchHand',{}).get('code')]
print('OUT INFO cajas',len(R),len(bad),len(H),round(time.time()-t0),flush=True)
b=base64.b64encode(zlib.compress(json.dumps([S,R,H],separators=(',',':')).encode(),9)).decode()
for k in range(0,len(b),8000): print('OUT Z',k,b[k:k+8000],flush=True)
