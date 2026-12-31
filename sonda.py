# 2026-12-31T13:57:33
import json,urllib.request
j=lambda u:json.load(urllib.request.urlopen(u,timeout=30))
B='https://site.api.espn.com/apis/site/v2/sports/football/nfl/'
for w in(7,17):
    for e in j(f'{B}scoreboard?dates=2026&seasontype=2&week={w}')['events']:
        c=e['competitions'][0]; n=[x['team']['abbreviation'] for x in c['competitors']]
        if set(n)=={'BAL','CIN'}:
            print('OUT',w,[(x['team']['abbreviation'],[l.get('displayValue',l.get('value')) for l in x.get('linescores',[])],x.get('score')) for x in c['competitors']],[(o.get('details'),o.get('overUnder'),(o.get('homeTeamOdds') or {}).get('moneyLine'),(o.get('awayTeamOdds') or {}).get('moneyLine')) for o in c.get('odds') or []])
            if w==17:
                for o in j(f"{B}summary?event={e['id']}").get('pickcenter',[]): print('OUT',o['provider']['name'],o.get('details'),o.get('overUnder'),o['homeTeamOdds'].get('moneyLine'),o['awayTeamOdds'].get('moneyLine'))
