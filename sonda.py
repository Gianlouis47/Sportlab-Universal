from playwright.sync_api import sync_playwright
import json
U="https://www.appuesta.do/sportsbook/prelive?page=championship&championshipIds=3232"
with sync_playwright() as p:
    b=p.chromium.launch(); g=b.new_page(locale="es-DO",timezone_id="America/Santo_Domingo",viewport={"width":1366,"height":1800})
    def on(r):
        if "biahosted" in r.url:
            n=0
            try: n=len(r.body()) if r.request.resource_type in("xhr","fetch") else -1
            except Exception: pass
            print("OUT net",r.status,r.request.resource_type,n,r.url[:260])
    g.on("response",on); g.on("console",lambda m:m.type=="error" and print("OUT con",m.text[:200]))
    g.goto(U,wait_until="load",timeout=60000)
    for i in range(6): g.mouse.wheel(0,300); g.wait_for_timeout(5000)
    a=g.locator("body").aria_snapshot(); print("OUT aria",len(a),json.dumps(a[:6000],ensure_ascii=False))
    print("OUT dom",json.dumps(g.evaluate("()=>[...document.querySelectorAll('main *, [id*=alt], [class*=sport], [id*=sport]')].slice(0,60).map(e=>e.tagName+'#'+e.id+'.'+String(e.className).slice(0,40)+(e.shadowRoot?'[shadow]':'')).join(' ')")[:3000]))
    b.close()
