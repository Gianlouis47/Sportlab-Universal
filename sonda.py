# 2027-01-01T05:02:29
import json,urllib.request
def j(u):
    try: return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'sportlab'}),timeout=30))
    except Exception as e: return {'err':str(e)}
W='https://api-web.nhle.com/v1/'
s=j(W+'schedule/2026-12-31'); g=s['gameWeek'][0]['games'][0]; i=g['id']; print('OUT juego',i,g['awayTeam']['abbrev'],g['homeTeam']['abbrev'],[k for k in g])
r=j(W+f'gamecenter/{i}/right-rail'); print('OUT rail',list(r)); print('OUT info',json.dumps(r.get('gameInfo'))[:1500])
b=j(W+f'gamecenter/{i}/boxscore'); p=b['playerByGameStats']['homeTeam']; print('OUT box',list(p),json.dumps(p['forwards'][0]),json.dumps(p['goalies'][0]))
l=j(W+f'gamecenter/{i}/landing'); print('OUT land',list(l), json.dumps(l.get('matchup'))[:200])
n=j(W+'partner-game/US/now'); print('OUT partner',list(n),json.dumps(n)[:900])
s=j(W+'schedule/2027-01-01'); g=s['gameWeek'][0]['games'][0]; i=g['id']; r=j(W+f'gamecenter/{i}/right-rail'); print('OUT pre',i,g['gameState'],list(r),json.dumps(r.get('gameInfo'))[:500]); l=j(W+f'gamecenter/{i}/landing'); print('OUT preland',list(l),json.dumps(l.get('matchup'))[:1200])
for y in('2022020100','2023020100'): r=j(W+f'gamecenter/{y}/right-rail'); print('OUT viejo',y,json.dumps(r.get('gameInfo'))[:700])
q=j('https://api.nhle.com/stats/rest/en/skater/summary?isAggregate=false&isGame=true&start=0&limit=2&cayenneExp=seasonId=20252026%20and%20gameTypeId=2'); print('OUT rest',q.get('total'),json.dumps(q.get('data'))[:900],q.get('err'))
q=j('https://api.nhle.com/stats/rest/en/skater/timeonice?isAggregate=false&isGame=true&start=0&limit=1&cayenneExp=seasonId=20252026%20and%20gameTypeId=2'); print('OUT toi',q.get('total'),json.dumps(q.get('data'))[:900],q.get('err'))
