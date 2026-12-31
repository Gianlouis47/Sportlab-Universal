# 2026-12-31T12:41:07
import json,urllib.request,time
from concurrent.futures import ThreadPoolExecutor
def j(u):
    for i in range(4):
        try: return json.load(urllib.request.urlopen(u,timeout=30))
        except Exception as e: err=e; time.sleep(2)
    print('OUT ERR',u,err); return {}
B='https://site.api.espn.com/apis/site/v2/sports/'
nba=[]
for sp,k in(('basketball/nba','NBA'),('hockey/nhl','NHL')):
    for e in j(f'{B}{sp}/scoreboard?dates=20261230').get('events',[]):
        c=e['competitions'][0]; t={x['homeAway']:x for x in c['competitors']}
        print('OUT','|'.join(['S',k,e['id'],t['away']['team']['abbreviation'],t['away'].get('score',''),t['home']['team']['abbreviation'],t['home'].get('score',''),e['status']['type']['shortDetail']]))
        if k=='NBA': nba.append(e['id'])
def box(i): return i,j(f'{B}basketball/nba/summary?event={i}')
for i,d in ThreadPoolExecutor(4).map(box,nba):
    for t in d.get('boxscore',{}).get('players',[]):
        s=t['statistics'][0]; L=s['labels']
        for a in s['athletes']:
            st=dict(zip(L,a.get('stats') or []))
            print('OUT','|'.join(['P',i,t['team']['abbreviation'],a['athlete']['displayName'],st.get('MIN','DNP'),st.get('PTS',''),st.get('REB',''),st.get('AST','')]))
