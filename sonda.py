# 2026-12-31T02:39:01
from playwright.sync_api import sync_playwright
U='https://athena-sports.vercel.app/nfl/games/2026_17_BAL_CIN'
with sync_playwright() as p:
    b=p.chromium.launch(); g=b.new_page(viewport={'width':1280,'height':1600})
    g.goto(U,wait_until='networkidle',timeout=45000); g.wait_for_timeout(6000)
    base=g.inner_text('body'); seen=set(base.split('\n'))
    print('OUT @@ cabecera'); 
    for l in base.split('\n')[:45]:
        if l.strip(): print('OUT ',l.strip()[:200])
    n=g.locator('details').count(); print('OUT details',n)
    g.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
    g.wait_for_timeout(2500)
    for i in ('score-outlook','team-outlook','game-odds'):
        e=g.locator('#'+i)
        print('OUT @@',i,e.count())
        if e.count():
            for l in e.first.inner_text().split('\n'):
                if l.strip(): print('OUT ',l.strip()[:250])
    e=g.locator('#player-outlook')
    if e.count():
        t=[x.strip() for x in e.first.inner_text().split('\n') if x.strip()]
        print('OUT @@ jugadores',len(t))
        for l in t[:120]: print('OUT ',l[:200])
    b.close()
