import json,urllib.request,time
from concurrent.futures import ThreadPoolExecutor
S={'nhl':('hockey','nhl'),'nba':('basketball','nba')}
def get(u):
    for k in range(3):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=25))
        except Exception as e: time.sleep(1+k)
    return None
def odds(sp,i):
    a,b=S[sp]; d=get(f'https://sports.core.api.espn.com/v2/sports/{a}/leagues/{b}/events/{i}/competitions/{i}/odds?limit=20')
    for it in (d or {}).get('items',[]):
        h,w=it.get('homeTeamOdds') or {},it.get('awayTeamOdds') or {}
        if it.get('overUnder') or h.get('moneyLine'):
            if 'live' in (it.get('provider',{}).get('name','').lower()): continue
            return [it['provider'].get('name'),it.get('spread'),it.get('overUnder'),h.get('moneyLine'),w.get('moneyLine'),h.get('favorite'),it.get('overOdds'),it.get('underOdds')]
    return None
rows=[]
for sp,(a,b) in S.items():
    ev={}
    for m in ['202510','202511','202512','202601','202602','202603','202604','202610','202611','202612']:
        d=get(f'https://site.api.espn.com/apis/site/v2/sports/{a}/{b}/scoreboard?limit=1000&dates={m}') or {}
        for e in d.get('events',[]):
            if e['season']['type']!=2: continue
            c=e['competitions'][0]; t={x['homeAway']:x for x in c['competitors']}
            ev[e['id']]=[sp,e['id'],e['date'],e['season']['year'],e['status']['type']['state'],t['home']['team'].get('abbreviation'),t['away']['team'].get('abbreviation'),t['home'].get('score'),t['away'].get('score')]
    with ThreadPoolExecutor(12) as ex:
        for r,o in zip(ev.values(),ex.map(lambda r:odds(sp,r[1]) if r[4]!='pre' or r[2][:10] in('2026-12-29','2026-12-30') else None,ev.values())): print('OUT '+json.dumps(r+[o]))
