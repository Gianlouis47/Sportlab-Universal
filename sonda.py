# 2026-12-31T02:35:13
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); g=b.new_page(viewport={'width':1280,'height':1600})
    for u in('https://athena-sports.vercel.app/nfl/games/2026_17_BAL_CIN','https://athena-sports.vercel.app/nfl?week=17'):
        try:
            g.goto(u,wait_until='networkidle',timeout=45000); g.wait_for_timeout(6000)
            print('OUT @@',u,g.title())
            for l in g.inner_text('body').split('\n'):
                if l.strip(): print('OUT ',l.strip()[:300])
            if 'games' in u:
                for h in sorted({a.get_attribute('href') or '' for a in g.query_selector_all('a')}): print('OUT H',h[:150])
        except Exception as e: print('OUT fallo',u,str(e)[:200])
    b.close()
