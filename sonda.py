# 2026-12-31T01:59:14
import urllib.request as u,time
for h in('09_30PM','09_45PM','05_45PM','09_00PM'):
    x=f'https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-30_{h}.pdf'
    try:
        r=u.urlopen(u.Request(x,headers={'User-Agent':'Mozilla/5.0 (sportlab)'}),timeout=30); b=r.read(); print('OUT',h,r.status,len(b),b[:8])
    except Exception as e: print('OUT',h,'fallo',e)
