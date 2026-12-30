# 2026-12-30T19:21:04
import json,urllib.request as u
def get(x): return json.loads(u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0'}),timeout=40).read())
for sp,lg in(('soccer','eng.1'),('hockey','nhl')):
    for e in get(f'https://site.api.espn.com/apis/site/v2/sports/{sp}/{lg}/scoreboard?dates=20261230')['events']:
        if 'AVL' in e['shortName'] or 'NYI' in e['shortName']:
            i=e['id']; print('OUT',e['shortName'],e['status']['type']['shortDetail'])
            for it in get(f'https://sports.core.api.espn.com/v2/sports/{sp}/leagues/{lg}/events/{i}/competitions/{i}/odds?limit=20').get('items',[]):
                h,w,d=it.get('homeTeamOdds') or {},it.get('awayTeamOdds') or {},it.get('drawOdds') or {}
                print('OUT ODDS',it['provider'].get('name'),it.get('overUnder'),it.get('overOdds'),it.get('underOdds'),h.get('moneyLine'),w.get('moneyLine'),d.get('moneyLine'))
            if lg=='nhl': print('OUT G',[(x['team']['abbreviation'],[(q['athlete']['displayName'],(q.get('status') or {}).get('name')) for q in x.get('probables',[])]) for x in e['competitions'][0]['competitors']])
