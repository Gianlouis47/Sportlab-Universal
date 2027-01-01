# 2027-01-01T04:59:09
import json,urllib.request,time
from datetime import datetime,timedelta
def j(u):
    for i in range(4):
        try: return json.load(urllib.request.urlopen(u,timeout=40))
        except Exception as e: err=e; time.sleep(2)
    print('OUT ERR',u,err); return {'events':[]}
for s in range(2022,2027):
    for y,m in [(s,10),(s,11),(s,12)]+([(s+1,k) for k in(1,2,3,4)] if s<2026 else []):
        for e in j(f'https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard?limit=1000&dates={y}{m:02d}')['events']:
            c=e['competitions'][0]; t={x['homeAway']:x for x in c['competitors']}
            if (e.get('season')or{}).get('type')==2 and e['status']['type'].get('completed'):
                print('OUT G',s,e['date'],e['id'],t['home']['team'].get('abbreviation'),t['away']['team'].get('abbreviation'),t['home'].get('score'),t['away'].get('score'))
S='https://site.api.espn.com/apis/site/v2/sports/'
for p in('football/nfl','hockey/nhl','basketball/nba'):
    for e in j(f'{S}{p}/scoreboard?dates=20261231')['events']:
        c=e['competitions'][0]; print('OUT F',p[-3:],e['id'],[(x['team']['abbreviation'],x.get('score')) for x in c['competitors']],e['status']['type']['shortDetail'])
        if p.endswith('nfl'):
            for t in j(f"{S}{p}/summary?event={e['id']}").get('boxscore',{}).get('players',[]):
                for z in t['statistics']:
                    if z['name'] in('passing','receiving'):
                        for a in z['athletes']: print('OUT N',t['team']['abbreviation'],z['name'],a['athlete']['displayName'],dict(zip(z['labels'],a['stats'])))
