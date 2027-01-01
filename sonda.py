# 2027-01-01T05:41:34
import json,urllib.request
def j(u):
    try: return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=40))
    except Exception as e: return {'err':str(e)}
for d in('20260815','20250815','20240815','20230815','20220815'):
    e=j(f'https://site.api.espn.com/apis/site/v2/sports/baseball/mlb/scoreboard?dates={d}&limit=100')['events'][0]; i=e['id']
    o=j(f'https://sports.core.api.espn.com/v2/sports/baseball/leagues/mlb/events/{i}/competitions/{i}/odds'); print('OUT',d,i,e['shortName'],o.get('err'),o.get('count'),[(x.get('provider',{}).get('name'),x.get('overUnder'),(x.get('homeTeamOdds') or {}).get('moneyLine'),(x.get('awayTeamOdds') or {}).get('moneyLine')) for x in o.get('items',[])][:6]); print('OUT raw',json.dumps((o.get('items') or [None])[0])[:900])
