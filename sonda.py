# 2026-12-30T02:32:44
import json,urllib.request as u
def get(x): return json.loads(u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read())
T='Nets Blazers 76ers Kings Rockets Lakers'.split()
for t in get('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries')['injuries']:
    if any(t['displayName'].endswith(x) for x in T):
        for i in t['injuries']:
            if i['date']>='2026-12-28T20': print('OUT INJ',t['displayName'],'|',i['athlete']['displayName'],'|',i['status'],'|',i['date'],'|',i.get('shortComment','')[:200])
for lg,sp in(('nba','basketball'),('nhl','hockey')):
    for e in get(f'https://site.api.espn.com/apis/site/v2/sports/{sp}/{lg}/scoreboard?dates=20261229')['events']:
        c=e['competitions'][0]; print('OUT SC',lg,e['id'],e['shortName'],[(x['team']['abbreviation'],x.get('score')) for x in c['competitors']],e['status']['type']['shortDetail'])
W={'Bennett Stirtz','Kenrich Williams','Tyler Herro','Shai Gilgeous-Alexander','Klay Thompson','Giannis Antetokounmpo','Cooper Flagg','Bam Adebayo','Cameron Boozer','Victor Wembanyama','Stephon Castle','Cam Spencer','Davion Mitchell'}
for e in get('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20261229')['events']:
    if any(k in e['shortName'] for k in('OKC','DAL','MEM')):
        for t in get('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event='+e['id'])['boxscore'].get('players',[]):
            s=t['statistics'][0]
            for a in s['athletes']:
                if a['athlete']['displayName'] in W and a['stats']: d=dict(zip(s['labels'],a['stats'])); print('OUT BOX',e['shortName'],a['athlete']['displayName'],{k:d.get(k) for k in('MIN','PTS','REB','AST')})
