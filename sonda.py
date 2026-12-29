import json,urllib.request
for sp in('hockey/nhl','basketball/nba'):
    d=json.load(urllib.request.urlopen(f'https://site.api.espn.com/apis/site/v2/sports/{sp}/scoreboard?dates=20261229'))
    for e in d['events'][:2]:
        c=e['competitions'][0]; print('OUT',e['shortName'],json.dumps(c.get('odds'))[:1800])
    d=json.load(urllib.request.urlopen(f'https://site.api.espn.com/apis/site/v2/sports/{sp}/scoreboard?limit=1000&dates=202601'))
    print('OUT aplazados',[(e['shortName'],e['date'],e['status']['type']) for e in d['events'] if e['status']['type']['state']=='post' and all(float(x.get('score') or 0)==0 for x in e['competitions'][0]['competitors'])][:3])
