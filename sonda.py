# 2027-01-01T05:36:00
import json,urllib.request,time
def j(u):
    try: return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=60))
    except Exception as e: return {'err':str(e)}
M='https://statsapi.mlb.com/api/v1/'
s=j(M+'schedule?sportId=1&date=2026-09-10&hydrate=probablePitcher,lineups,linescore,weather,officials,venue'); print('OUT',s.get('err'),s.get('totalGames'))
g=s['dates'][0]['games'][0]; print('OUT g',g['gamePk'],list(g)); print('OUT lin',[ (p['id'],p['fullName']) for p in g.get('lineups',{}).get('homePlayers',[])][:9]); print('OUT pp',g['teams']['home'].get('probablePitcher'),g.get('weather'),[(o['officialType'],o['official']['fullName']) for o in g.get('officials',[])])
t=time.time(); b=j(M+f"game/{g['gamePk']}/boxscore"); h=b['teams']['home']; print('OUT box',list(h),h['battingOrder'],h['pitchers'],round(time.time()-t,2)); p=h['players']['ID%d'%h['pitchers'][0]]['stats']; print('OUT pit',json.dumps(p['pitching'])[:900]); q=h['players']['ID%d'%h['battingOrder'][0]]; print('OUT bat',q['person'],q.get('battingOrder'),q['position']['abbreviation'],json.dumps(q['stats']['batting'])[:700])
m=j(M+'schedule?sportId=1&startDate=2026-08-01&endDate=2026-08-31&gameType=R&hydrate=linescore,probablePitcher'); print('OUT mes',m.get('totalGames'),m.get('err'))
m=j(M+'schedule?sportId=1&startDate=2027-03-01&endDate=2027-04-05'); print('OUT 2027',[(d['date'],d['totalGames'],d['games'][0]['gameType']) for d in m.get('dates',[])][:3],[d['date'] for d in m.get('dates',[]) if any(x['gameType']=='R' for x in d['games'])][:2])
i=j(M+'teams/147/roster?rosterType=40Man&date=2026-08-15'); print('OUT ros',[(x['person']['fullName'],x['status']['description']) for x in i.get('roster',[]) if x['status']['code']!='A'][:8],i.get('err'))
e=j('https://site.api.espn.com/apis/site/v2/sports/baseball/mlb/scoreboard?dates=20260815&limit=100'); x=e['events'][0]['competitions'][0]; print('OUT espn',json.dumps(x.get('odds'))[:900])
e=j('https://site.api.espn.com/apis/site/v2/sports/baseball/mlb/scoreboard?dates=20250815&limit=100'); x=e['events'][0]['competitions'][0]; print('OUT espn25',json.dumps(x.get('odds'))[:500])
for u in('https://api.nfl.com/football/v2/games/season/2026/seasonType/REG/week/17','https://site.api.espn.com/apis/site/v2/sports/football/nfl/injuries'): r=j(u); print('OUT nfl',u[:40],r.get('err'),list(r)[:5])
e=j('https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates=20261227'); i=e['events'][0]['id']; r=j(f'https://site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event={i}'); print('OUT nflsum',list(r),json.dumps(r.get('injuries'))[:600])
r=j(f'https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/events/{i}/competitions/{i}/competitors'); print('OUT core',json.dumps(r)[:200])
c=[z['team']['id'] for z in e['events'][0]['competitions'][0]['competitors']][0]; r=j(f'https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/events/{i}/competitions/{i}/competitors/{c}/roster'); print('OUT roster',r.get('err'),len(r.get('entries',[])),[{k:v for k,v in z.items() if not isinstance(v,dict)} for z in r.get('entries',[])[:3]],sum(1 for z in r.get('entries',[]) if z.get('didNotPlay')))
