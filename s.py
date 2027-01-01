import json,urllib.request as u
def get(x): return json.loads(u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0 (sportlab)'}),timeout=30).read())
for sp,i in (('football/leagues/nfl','401873160'),('hockey/leagues/nhl','401893047')):
    b=f'https://sports.core.api.espn.com/v2/sports/{sp}/events/{i}/competitions/{i}/odds/100/propBets?limit=1000'
    it=get(b)['items']; n={}
    for y in it:
        k=y['type']['name']; n[k]=n.get(k,0)+1
        if n[k]<=3 and k in('Total Passing Yards (incl. overtime)','Passing Yards Milestones','Anytime Touchdown Scorer','Total Points','Anytime Goalscorer','Total Shots on Goal'): print('X',sp,json.dumps({q:w for q,w in y.items() if q not in('competition','provider')}))
    print('N',sp,n)
