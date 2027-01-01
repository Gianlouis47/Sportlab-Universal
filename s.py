import json,urllib.request as u
from collections import defaultdict
def get(x):
    try: return json.loads(u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0 (sportlab)'}),timeout=30).read())
    except Exception as e: return {'error':str(e)}
def props(sp,i):
    b=f'https://sports.core.api.espn.com/v2/sports/{sp}/events/{i}/competitions/{i}/odds/100/propBets?limit=1000&page='
    a=get(b+'1'); out=a.get('items',[])
    for n in range(2,(a.get('pageCount') or 1)+1): out+=get(b+str(n)).get('items',[])
    return out,a.get('error')
aid=lambda y:y['athlete']['$ref'].split('athletes/')[1].split('?')[0]
for sp,ids in (('basketball/leagues/nba',['401910235','401910241','401910250']),('hockey/leagues/nhl',['401893046','401893045','401893047']),('football/leagues/nfl',['401873160'])):
    for i in ids:
        it,e=props(sp,i); g=defaultdict(lambda:defaultdict(list))
        for y in it:
            if 'athlete' in y: g[y['type']['name']][aid(y)].append((y['odds']['total'].get('value'),y['odds']['american'].get('value')))
        print('##',sp,i,e,len(it))
        for k,v in g.items(): print('  T',k,'jug',len(v),'filas',sorted({len(x) for x in v.values()}),'ej',list(v.values())[:2])
for s,t in (('basketball/nba','DET'),('hockey/nhl','PIT'),('football/nfl','JAX')):
    r=get(f'https://site.api.espn.com/apis/site/v2/sports/{s}/teams/{t}/roster'); a=r.get('athletes',[])
    print('R',s,r.get('error'),len(a),json.dumps(a[0])[:300] if a else '')
s=get('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20261230')
for e in s.get('events',[]):
    i=e['id']; names={}
    for c in e['competitions'][0]['competitors']:
        for a in get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{c['team']['abbreviation']}/roster").get('athletes',[]): names[str(a['id'])]=a['displayName']
    it,_=props('basketball/leagues/nba',i); g=defaultdict(list)
    for y in it:
        if 'athlete' in y and y['type']['name'] in('Total Points','Total Rebounds','Total Assists'): g[aid(y),y['type']['name']].append((y['odds']['total'].get('value'),y['odds']['american'].get('value')))
    for (a,t),v in g.items(): print('V|%s|%s|%s'%(names.get(a),t,json.dumps(v)))
