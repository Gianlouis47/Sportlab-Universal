from playwright.sync_api import sync_playwright
import re
U="https://www.appuesta.do/sportsbook/prelive?page=championship&championshipIds=3232"
with sync_playwright() as p:
    b=p.chromium.launch(); g=b.new_page(locale="es-DO",timezone_id="America/Santo_Domingo",viewport={"width":1366,"height":1800})
    hosts=set(); g.on("response",lambda r:hosts.add((r.url.split("/")[2],r.status)))
    r=g.goto(U,wait_until="domcontentloaded",timeout=60000); print("OUT status",r.status,g.title())
    if r.status<400:
        g.wait_for_timeout(20000)
        for f in g.frames:
            try: t=f.evaluate("()=>{const o=[];const w=n=>{if(n.shadowRoot)w(n.shadowRoot);for(const c of n.childNodes){if(c.nodeType===3&&c.textContent.trim()&&!['SCRIPT','STYLE'].includes(n.nodeName))o.push(c.textContent.trim());else if(c.nodeType===1)w(c)}};w(document.documentElement);return o.join(' | ')}")
            except Exception as e: t="ERR "+str(e)[:100]
            print("OUT frame",f.url[:120],len(t),t[:3500])
    else: print("OUT body",g.inner_text("body")[:600])
    print("OUT hosts",sorted(hosts)[:40]); b.close()
