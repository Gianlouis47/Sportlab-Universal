import re,json,urllib.request as u
h=u.urlopen(u.Request("https://www.basketball-reference.com/leagues/NBA_2027.html",headers={"User-Agent":"Mozilla/5.0 (sportlab)"}),timeout=40).read().decode().replace("<!--","").replace("-->","")
for tid in("per_game-opponent","per_game-team"):
    m=re.search(r'<table[^>]*id="%s".*?</table>'%tid,h,re.S)
    print("TAB",tid,bool(m))
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>",m.group(0),re.S):
        c={k:re.sub("<[^>]+>","",v).strip() for k,v in re.findall(r'data-stat="(\w+)"[^>]*>(.*?)</t[dh]>',row,re.S)}
        if c.get("team") and c["team"]!="Team": print("ROW",json.dumps([tid,c]))
