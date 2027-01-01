# 2027-01-01T05:45:18
import json,time,sys,urllib.request as u
from datetime import date,timedelta
from concurrent.futures import ThreadPoolExecutor
CFG=[('nba', 'basketball', 2022, 9), ('nba', 'basketball', 2022, 10), ('nba', 'basketball', 2022, 11), ('nba', 'basketball', 2022, 12), ('nba', 'basketball', 2023, 1), ('nba', 'basketball', 2023, 2), ('nba', 'basketball', 2023, 3), ('nba', 'basketball', 2023, 4), ('nba', 'basketball', 2023, 9), ('nba', 'basketball', 2023, 10), ('nba', 'basketball', 2023, 11), ('nba', 'basketball', 2023, 12), ('nba', 'basketball', 2024, 1), ('nba', 'basketball', 2024, 2), ('nba', 'basketball', 2024, 3), ('nba', 'basketball', 2024, 4), ('nba', 'basketball', 2024, 9), ('nba', 'basketball', 2024, 10), ('nba', 'basketball', 2024, 11), ('nba', 'basketball', 2024, 12), ('nba', 'basketball', 2025, 1), ('nba', 'basketball', 2025, 2), ('nba', 'basketball', 2025, 3), ('nba', 'basketball', 2025, 4)]
def get(x):
    for k in range(5):
        try: return json.loads(u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0'}),timeout=40).read())
        except Exception as e:
            if '404' in str(e): return None
            time.sleep(1.5*(k+1))
    return None
am=lambda d,k:((d or {}).get(k) or {}).get('american') if isinstance((d or {}).get(k),dict) else None
def one(a):
    lg,sp,i,day,h,w,hs,as_=a
    o=get(f'https://sports.core.api.espn.com/v2/sports/{sp}/leagues/{lg}/events/{i}/competitions/{i}/odds?limit=40')
    z=[x for x in (o or {}).get('items',[]) if 'Live' not in x.get('provider',{}).get('name','') and (x.get('homeTeamOdds') or {}).get('moneyLine') and (x.get('awayTeamOdds') or {}).get('moneyLine')]
    if not z: return None
    p={'DraftKings':0,'ESPN BET':1,'Caesars Sportsbook':2,'Bet365':3}; x=min(z,key=lambda q:p.get(q['provider']['name'],9)); H,A=x['homeTeamOdds'],x['awayTeamOdds']
    op=x.get('open') or {}; cl=x.get('close') or {}
    return [lg,i,day,h,w,hs,as_,x['provider']['name'],H['moneyLine'],A['moneyLine'],x.get('overUnder'),x.get('overOdds'),x.get('underOdds'),x.get('spread'),am(H.get('open'),'moneyLine'),am(A.get('open'),'moneyLine'),am(H.get('close'),'moneyLine'),am(A.get('close'),'moneyLine'),am(op,'total'),am(cl,'total'),am(op,'over'),am(op,'under')]
J=[]; t0=time.time()
def month(c):
    lg,sp,y,m=c; r=[]
    for e in (get(f'https://site.api.espn.com/apis/site/v2/sports/{sp}/{lg}/scoreboard?limit=1000&dates={y}{m:02d}') or {}).get('events',[]):
        c=e['competitions'][0]; t={x['homeAway']:x for x in c['competitors']}
        if (e.get('season') or {}).get('type')==2 and e['status']['type'].get('completed'): r.append((lg,sp,e['id'],e['date'],t['home']['team'].get('abbreviation'),t['away']['team'].get('abbreviation'),t['home'].get('score'),t['away'].get('score')))
    return r
with ThreadPoolExecutor(6) as ex:
    for r in ex.map(month,CFG): J+=r
J=list({x[2]:x for x in J}.values()); print('OUT INFO juegos',len(J),round(time.time()-t0),flush=True)
with ThreadPoolExecutor(16) as ex: R=[r for r in ex.map(one,J) if r]
print('OUT INFO cuotas',len(R),round(time.time()-t0),flush=True)
for r in R: print('OUT Q',json.dumps(r,separators=(',',':')))
