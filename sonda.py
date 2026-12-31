# 2026-12-31T02:00:20
import subprocess,sys,io,urllib.request as u
subprocess.run([sys.executable,'-m','pip','install','-q','pdfplumber'],check=True)
import pdfplumber
for h in('12_00PM','05_45PM','08_45PM'):
    try: b=u.urlopen(u.Request(f'https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-30_{h}.pdf',headers={'User-Agent':'Mozilla/5.0 (sportlab)'}),timeout=30).read()
    except Exception as e: print('OUT @@',h,'fallo',e); continue
    with pdfplumber.open(io.BytesIO(b)) as p:
        for i,g in enumerate(p.pages):
            print('OUT @@',h,'pagina',i+1,g.width,g.height)
            for l in (g.extract_text() or '').split('\n'): print('OUT ',l)
        if h=='05_45PM':
            for w in p.pages[0].extract_words()[:40]: print('OUT W',w['text'],round(w['x0']),round(w['top']))
