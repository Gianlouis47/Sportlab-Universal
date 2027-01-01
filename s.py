import json,urllib.request as u
def get(x):
    try: return json.loads(u.urlopen(u.Request(x.replace('http://','https://'),headers={'User-Agent':'Mozilla/5.0 (sportlab)'}),timeout=30).read())
    except Exception as e: return {'error':str(e)}
B='https://sports.core.api.espn.com/v2/sports/%s/events/%s/competitions/%s/odds'
for sp,ids in (('basketball/leagues/nba',['401910236','401910241']),('hockey/leagues/nhl',['401893046','401893047']),('football/leagues/nfl',['401873160'])):
    for i in ids:
        o=get(B%(sp,i,i)); print('##',sp,i,o.get('error'),[(x['provider']['id'],x['provider']['name'],list(x)[-6:], x.get('propBets')) for x in o.get('items',[])])
        for x in o.get('items',[]):
            r=(x.get('propBets') or {}).get('$ref') or B%(sp,i,i)+'/%s/propBets'%x['provider']['id']
            p=get(r.split('?')[0]+'?limit=1000'); it=p.get('items',[])
            print('   props',x['provider']['id'],p.get('error'),p.get('count'),p.get('pageCount'),len(it))
            c={}
            for y in it: c.setdefault(y.get('type',{}).get('name'),[]).append(y)
            for k,v in c.items(): print('     ',k,len(v),json.dumps(v[0])[:900] if len(c)<60 else '')
