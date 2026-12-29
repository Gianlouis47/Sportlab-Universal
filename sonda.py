# 2026-12-29T23:31:02
import json,re,urllib.request as u
def get(x,h={}):
    return u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0',**h}),timeout=30).read().decode('utf8','ignore')
T='Bulls Hawks Clippers Pacers Magic Hornets Heat Mavericks Bucks Thunder Spurs Grizzlies Nets Blazers 76ers Kings Rockets Lakers'.split()
try:
    d=json.loads(get('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries'))
    for t in d['injuries']:
        if any(t['displayName'].endswith(x) for x in T):
            for i in t['injuries']:
                if i['date']>='2026-12-28T20': print('OUT NBA',t['displayName'],'|',i['athlete']['displayName'],'|',i['status'],'|',i['date'],'|',i.get('shortComment','')[:170])
except Exception as e: print('OUT err',e)
try:
    h=get('https://www.dailyfaceoff.com/starting-goalies/2026-12-29'); j=json.loads(re.search(r'__NEXT_DATA__" type="application/json">(.*?)</script>',h,re.S)[1])
    for g in j['props']['pageProps']['data']: print('OUT DFO',g['awayTeamName'],'@',g['homeTeamName'],'|',g['awayGoalieName'],g['awayNewsStrengthName'],g['awayNewsCreatedAt'],'|',g['homeGoalieName'],g['homeNewsStrengthName'],g['homeNewsCreatedAt'])
except Exception as e: print('OUT err dfo',repr(e))
try:
    d=json.loads(get('https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard?dates=20261229'))
    for e in d['events']:
        for c in e['competitions'][0]['competitors']: print('OUT ESPN',e['shortName'],c['team']['abbreviation'],[(p['athlete']['displayName'],p.get('status',{}).get('name')) for p in c.get('probables',[])])
except Exception as e: print('OUT err nhl',repr(e))
try:
    d=json.loads(get('https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/injuries'))
    for t in d['injuries']:
        for i in t['injuries']:
            if i['date']>='2026-12-29T04': print('OUT NHL',t['displayName'],'|',i['athlete']['displayName'],i['athlete'].get('position',{}).get('abbreviation'),'|',i['status'],'|',i['date'],'|',i.get('shortComment','')[:140])
except Exception as e: print('OUT err',e)
