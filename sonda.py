# Lineas de cierre y marcadores de NBA (temporada regular) para medir el ancho de la mezcla con la casa.
import json,time,urllib.request as u
from concurrent.futures import ThreadPoolExecutor
def get(x):
    for k in range(4):
        try: return json.load(u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0'}),timeout=25))
        except Exception: time.sleep(1+k)
def odds(i):
    d=get(f'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/events/{i}/competitions/{i}/odds?limit=20')
    for it in (d or {}).get('items',[]):
        if 'live' in it.get('provider',{}).get('name','').lower() or it.get('overUnder') is None or it.get('spread') is None: continue
        return [it['provider'].get('name'),it['spread'],it['overUnder'],(it.get('homeTeamOdds') or {}).get('favorite')]
ev={}
for y in range(2020,2027):
    for m in ('10','11','12','01','02','03','04','05'):
        ym=f"{y+(m<'09')}{m}"
        if ym>'202612': continue
        d=get(f'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?limit=1000&dates={ym}')
        if d is None: print('ERR',ym); continue
        for e in d.get('events',[]):
            t={x['homeAway']:x for x in e['competitions'][0]['competitors']}
            if e['season']['type']!=2 or not e['status']['type'].get('completed') or len(t)!=2: continue
            ev[e['id']]=[y,e['id'],e['date'],t['home']['team'].get('abbreviation'),t['away']['team'].get('abbreviation'),int(float(t['home']['score'])),int(float(t['away']['score']))]
with ThreadPoolExecutor(16) as ex:
    for r,o in zip(ev.values(),ex.map(odds,list(ev))): print('OUT '+json.dumps(r+[o]))
