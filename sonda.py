import json,urllib.request as u,time
P={"nba":"basketball/nba","nhl":"hockey/nhl","nfl":"football/nfl"}
for sp,path in P.items():
    for y in(2023,2024,2025,2026):
        for m in("09","10","11","12","01","02","03","04"):
            yy=y+(m<"09"); 
            if f"{yy}{m}">"202612": continue
            for k in range(3):
                try:
                    d=json.loads(u.urlopen(u.Request(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?limit=1000&dates={yy}{m}",headers={"User-Agent":"Mozilla/5.0 (sportlab)"}),timeout=60).read());break
                except Exception as e: d={"events":[]};print("ERR",sp,yy,m,e);time.sleep(3)
            for e in d["events"]:
                c=e["competitions"][0];s={t["homeAway"]:t for t in c["competitors"]}
                if not e["status"]["type"].get("completed") or e["season"]["type"]!=2 or len(s)!=2: continue
                o=next((x for x in c.get("odds") or [] if x),{})
                print("ROW",json.dumps([sp,y,e["date"],s["home"]["team"]["abbreviation"],s["away"]["team"]["abbreviation"],int(float(s["home"]["score"])),int(float(s["away"]["score"])),c.get("neutralSite"),o.get("spread"),o.get("overUnder"),e["status"].get("period")]))
