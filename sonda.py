# Verifica en el acta oficial si jugaron cuatro jugadores sin calificar del 30-dic-2026.
import json,urllib.request as u
get=lambda x:json.load(u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0'}),timeout=30))
B='https://site.api.espn.com/apis/site/v2/sports/basketball/nba/'
W=('Eason','Porter','Hayes','Quickley')
for e in get(B+'scoreboard?dates=20261230')['events']:
    print('OUT',e['shortName'],e['status']['type']['name'])
    s=get(B+'summary?event='+e['id'])
    for t in s['boxscore'].get('players',[]):
        for g in t['statistics']:
            for a in g['athletes']:
                if any(w in a['athlete']['displayName'] for w in W): print('OUT  ',t['team']['abbreviation'],a['athlete']['displayName'],'DNP' if a.get('didNotPlay') else '',a.get('reason'),dict(zip(g['names'],a.get('stats',[]))))
    for t in s.get('injuries',[]):
        for i in t.get('injuries',[]):
            if any(w in i['athlete']['displayName'] for w in W): print('OUT   lesion',t['team']['abbreviation'],i['athlete']['displayName'],i.get('status'))
