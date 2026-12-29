import json,time,urllib.request as u
from concurrent.futures import ThreadPoolExecutor
def g(x,n=4):
    for i in range(n):
        try: return json.loads(u.urlopen(u.Request(x,headers={"User-Agent":"Mozilla/5.0 (sportlab)"}),timeout=40).read())
        except Exception as e:
            err=e; time.sleep(2*(i+1))
    print("ERR",x,err)
B="https://api-web.nhle.com/v1"
ids={}
T=["ANA","BOS","BUF","CGY","CAR","CHI","COL","CBJ","DAL","DET","EDM","FLA","LAK","MIN","MTL","NSH","NJD","NYI","NYR","OTT","PHI","PIT","SJS","SEA","STL","TBL","TOR","UTA","VAN","VGK","WSH","WPG"]
for s in("20252026","20262027"):
    for t in T:
        for x in (g(f"{B}/club-schedule-season/{t}/{s}") or {"games":[]})["games"]:
            if x["gameType"]==2 and x["gameState"] in("OFF","FINAL"): ids[x["id"]]=(s,x["gameDate"])
def one(i):
    b=g(f"{B}/gamecenter/{i}/boxscore")
    if not b: return
    r=[i,*ids[i],b["homeTeam"]["abbrev"],b["awayTeam"]["abbrev"],b["homeTeam"]["score"],b["awayTeam"]["score"],b["homeTeam"].get("sog"),b["awayTeam"].get("sog"),b["periodDescriptor"].get("periodType"),b.get("gameOutcome",{}).get("lastPeriodType")]
    for s in("homeTeam","awayTeam"):
        r.append([[p["playerId"],p["name"]["default"],bool(p.get("starter")),p.get("shotsAgainst"),p.get("goalsAgainst"),p.get("toi")] for p in b["playerByGameStats"][s]["goalies"] if p.get("toi") not in(None,"00:00")])
    return r
with ThreadPoolExecutor(6) as ex:
    for r in ex.map(one,sorted(ids)):
        if r: print("ROW",json.dumps(r,ensure_ascii=False,separators=(",",":")))
d=g("https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard?dates=20261229")
for e in (d or {"events":[]})["events"][:4]:
    for c in e["competitions"][0]["competitors"]: print("PROB",c["team"]["abbreviation"],json.dumps(c.get("probables"))[:500])
