# 2026-12-31T02:02:00
import subprocess,sys,io,urllib.request as u,datetime as D
subprocess.run([sys.executable,'-m','pip','install','-q','pdfplumber'],check=True)
import pdfplumber,re
from concurrent.futures import ThreadPoolExecutor
S=re.compile(r'(?:^|\s)([^\s,]+,\S+) (Out|Doubtful|Questionable|Probable|Available)\b ?(.*)$'); DT=re.compile(r'^(\d\d/\d\d/\d{4}) ')
def one(a):
    d,h=a
    try: b=u.urlopen(u.Request(f'https://ak-static.cms.nba.com/referee/injury/Injury-Report_{d}_{h}.pdf',headers={'User-Agent':'Mozilla/5.0 (sportlab)'}),timeout=30).read()
    except Exception as e: return [f'OUT F {d} {h} {e}']
    out=[f'OUT K {d} {h}']; cur=None
    with pdfplumber.open(io.BytesIO(b)) as p:
        for g in p.pages:
            for l in (g.extract_text() or '').split('\n'):
                if m:=DT.match(l): cur=m[1]
                if (m:=S.search(l)) and cur==d[5:7]+'/'+d[8:]+'/'+d[:4]: out.append(f'OUT R {d} {h} {m[1]} {m[2]} {m[3][:12]}')
    return out
L=[]; d=D.date(2026,10,20)
while d<=D.date(2026,12,29): L+=[(d.isoformat(),h) for h in('01_30PM','05_30PM','07_00PM')]; d+=D.timedelta(1)
with ThreadPoolExecutor(6) as ex:
    for r in ex.map(one,L): print('\n'.join(r))
