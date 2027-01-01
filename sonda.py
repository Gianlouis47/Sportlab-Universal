# 2027-01-01T04:58:28
import sys,json,subprocess,urllib.request
sys.path.insert(0,'.')
from datetime import date
from sportlab.daily import season_games
for s,t in((2022,date(2023,4,30)),(2023,date(2024,4,30)),(2024,date(2025,4,30)),(2025,date(2026,4,30)),(2026,date(2027,1,1))):
    for g in season_games('nhl',t):
        if g['type']==2 and g['done']: print('OUT G',s,g['date'],g['time'],g['home'],g['away'],g['hs'],g['as'],g.get('mkt_total'))
j=lambda u:json.load(urllib.request.urlopen(u,timeout=30))
S='https://site.api.espn.com/apis/site/v2/sports/'
for p in('football/nfl','hockey/nhl','basketball/nba'):
    for e in j(f'{S}{p}/scoreboard?dates=20261231')['events']:
        c=e['competitions'][0]; print('OUT F',p[-3:],e['id'],[(x['team']['abbreviation'],x.get('score')) for x in c['competitors']],e['status']['type']['shortDetail'])
        if p.endswith('nfl'):
            for t in j(f"{S}{p}/summary?event={e['id']}").get('boxscore',{}).get('players',[]):
                for z in t['statistics']:
                    if z['name'] in('passing','receiving'):
                        for a in z['athletes']: print('OUT N',t['team']['abbreviation'],z['name'],a['athlete']['displayName'],dict(zip(z['labels'],a['stats'])))
