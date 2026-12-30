# 2026-12-30T14:13:33
import json,urllib.request as u,datetime as D
def get(x):
    import time
    for k in range(4):
        try: return json.loads(u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0'}),timeout=40).read())
        except Exception as e: print('OUT ERR',x,e); time.sleep(2)
    return {'events':[],'injuries':[]}
B='https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/'
d=D.date(2026,10,1)
while d<=D.date(2026,12,31):
    e2=min(d+D.timedelta(6),D.date(2026,12,31))
    for e in get(f'{B}scoreboard?dates={d:%Y%m%d}-{e2:%Y%m%d}&limit=200')['events']:
        c=e['competitions'][0]; s={x['homeAway']:(x['team']['abbreviation'],x.get('score')) for x in c['competitors']}
        o=(c.get('odds') or [{}])[0] or {}
        print('OUT G',e['date'],e['season']['type'],*map(str,s['away']),*s['home'],e['status']['type']['name'],e['status']['type']['shortDetail'].replace(' ','_'),(o.get('details') or '-').replace(' ','_'),o.get('overUnder'))
    d=e2+D.timedelta(1)
for t in get(B+'injuries')['injuries']:
    print('OUT INJ',t['displayName'],'|',' ; '.join(i['athlete']['displayName']+' ('+i['status']+')' for i in t['injuries']))
