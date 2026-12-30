# 2026-12-30T12:40:41
import json,urllib.request as u
def get(x): return json.loads(u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read())
B='https://site.api.espn.com/apis/site/v2/sports/'
for lg,sp in(('nba','basketball'),('nhl','hockey')):
    for e in get(f'{B}{sp}/{lg}/scoreboard?dates=20261229')['events']:
        c=e['competitions'][0]; s={x['homeAway']:(x['team']['abbreviation'],x.get('score')) for x in c['competitors']}
        print('OUT SC',lg,s['away'][0],s['home'][0],s['away'][1],s['home'][1],e['status']['type']['completed'],e['status']['type']['shortDetail'])
        if lg=='nba':
            for t in get(f'{B}{sp}/{lg}/summary?event='+e['id'])['boxscore'].get('players',[]):
                q=t['statistics'][0]
                for a in q['athletes']:
                    d=dict(zip(q['labels'],a['stats'])) if a['stats'] else {}
                    print('OUT BX',s['away'][0]+'@'+s['home'][0],t['team']['abbreviation'],a['athlete']['displayName'],*(d.get(k,'-') for k in('MIN','PTS','REB','AST','3PT')),sep='|')
