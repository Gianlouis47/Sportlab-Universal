import json,re,time,urllib.request as u
from concurrent.futures import ThreadPoolExecutor
def get(x,k=3):
    for i in range(k):
        try: return u.urlopen(u.Request(x,headers={"User-Agent":"Mozilla/5.0 (sportlab)"}),timeout=40).read().decode()
        except Exception as e: err=e; time.sleep(1+i)
    raise err
B="https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
TE="chi atl orl cha lac ind mia dal sa mem mil okc bkn por phi sac hou lal".split()
P=[]
for t in TE:
    for a in json.loads(get(f"{B}/teams/{t}/roster"))["athletes"]: P.append((t.upper(),a["id"],a["displayName"]))
def one(p):
    t,i,n=p; out=[]
    try: d=json.loads(get(f"https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{i}/gamelog"))
    except Exception as e: return ["OUT ERR "+n+" "+str(e)[:60]]
    for s in d.get("seasonTypes",[]):
        if "Regular" not in s["displayName"]: continue
        for c in s["categories"]:
            if c.get("type")!="event": continue
            for e in c["events"]:
                m=d["events"][e["eventId"]]
                out.append("OUT ROW "+json.dumps([t,n,s["displayName"],m["gameDate"],(m.get("team")or{}).get("abbreviation"),m.get("atVs"),(m.get("opponent")or{}).get("abbreviation"),e["stats"]]))
    return out or ["OUT SIN "+t+" "+n]
print("OUT N",len(P))
with ThreadPoolExecutor(8) as ex:
    for r in ex.map(one,P): print("\n".join(r))
h=get("https://www.basketball-reference.com/leagues/NBA_2027.html").replace("<!--","").replace("-->","")
m=re.search(r'<table[^>]*id="per_game-opponent".*?</table>',h,re.S)
for row in re.findall(r"<tr[^>]*>(.*?)</tr>",m.group(0),re.S):
    c={k:re.sub("<[^>]+>","",v).strip() for k,v in re.findall(r'data-stat="(\w+)"[^>]*>(.*?)</t[dh]>',row,re.S)}
    if c.get("team") and c["team"]!="Team": print("OUT TAB",json.dumps(c))
