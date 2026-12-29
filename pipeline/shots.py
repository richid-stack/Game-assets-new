"""Study reference sites: walk their pages like a visitor, screenshot, record a scroll clip, note the tech.
Request: {"run":n,"name":"set-name","urls":[...],"pages":5,"shots":14,"taps":10}
out/  goes to the release (all frames + videos); view/ goes to the branch (contact sheets + tech.json)."""
import json,re,os,time,pathlib,shutil
from urllib.parse import urlparse,urljoin
from playwright.sync_api import sync_playwright
from PIL import Image,ImageDraw
r=json.load(open("pipeline/shots_request.json"))
r["urls"]=r["urls"][int(os.environ.get("SHARD",0))::int(os.environ.get("SHARDS",1))]
PAGES,SHOTS,TAPS=r.get("pages",5),r.get("shots",14),r.get("taps",10)
ARGS=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
slug=lambda u:re.sub(r"[^a-z0-9]+","-",u.split("//")[-1].lower()).strip("-")[:60]
PROBE="""()=>({title:document.title,
 libs:{three:window.__THREE__||(window.THREE&&window.THREE.REVISION)||null,gsap:(window.gsap&&window.gsap.version)||((window.gsapVersions||[])[0])||null,
  lenis:!!(window.lenisVersion||document.documentElement.classList.contains('lenis')),scrollTrigger:!!window.ScrollTrigger,next:!!(window.__NEXT_DATA__||window.next),nuxt:!!window.__NUXT__,webflow:!!window.Webflow},
 canvases:document.querySelectorAll('canvas').length,videos:document.querySelectorAll('video').length,
 fonts:[...new Set([...document.fonts].filter(f=>f.status==='loaded').map(f=>f.family.replace(/["']/g,'')))].slice(0,12),
 height:document.documentElement.scrollHeight,
 scripts:[...document.scripts].map(s=>s.src).filter(Boolean).map(s=>s.split('?')[0].split('/').pop()).slice(0,25)})"""
HIDE="""[id*=cookie i]:not(html):not(body),[class*=cookie i]:not(html):not(body),[id*=consent i]:not(html):not(body),[class*=consent i]:not(html):not(body),#CybotCookiebotDialog,#CybotCookiebotDialogBodyUnderlay,#onetrust-consent-sdk,#axeptio_overlay{display:none!important}"""
def enter(g):
    # refuse cookies where there is a button for it, enter any splash screen, then hide what is left
    for t in ["Reject all","Reject","Decline","Tout refuser","Refuser","Rejeitar todos","Enter without sound","Enter without audio","Enter","Entrer"]:
        try:
            name=re.compile("^\\s*"+t+"\\W*$",re.I)
            el=g.get_by_role("button",name=name).first
            # some splash screens use a plain div or link, so match the words too
            if t.startswith("Ent") and not el.is_visible(timeout=300): el=g.get_by_text(name).first
            if el.is_visible(timeout=300): el.click(timeout=1500); g.wait_for_timeout(1500)
        except Exception: pass
    try:
        g.add_style_tag(content=HIDE)
        g.evaluate("()=>{for(const e of [document.documentElement,document.body]){e.classList.forEach(c=>/cookie|consent/i.test(c)&&e.classList.remove(c))}}")
        g.evaluate("scrollTo(0,0)"); g.wait_for_timeout(800)
    except Exception: pass
def sheet(files,out):
    ims=[Image.open(f).convert("RGB") for f in files]
    if not ims: return
    w=300; ims=[i.resize((w,int(i.height*w/i.width))) for i in ims]; h=max(i.height for i in ims); cols=min(7,len(ims))
    s=Image.new("RGB",(cols*(w+8),((len(ims)-1)//cols+1)*(h+8)),"white")
    for n,i in enumerate(ims): s.paste(i,((n%cols)*(w+8),(n//cols)*(h+8)))
    s.save(out,quality=80)
# never press anything that buys, signs up, sends or leaves the site
NEVER=re.compile(r"buy|pay|checkout|cart|subscri|sign|log ?in|regist|submit|send|delete|download|book|order|apply|donat|share|contact|demo|trial|start free|accept|allow|agree",re.I)
def small(path): return Image.open(path).convert("L").resize((48,96))
def changed(a,b): return sum(abs(x-y) for x,y in zip(small(a).tobytes(),small(b).tobytes()))/(48*96)
def explore(g,d,limit):
    """Tap what looks tappable, drag canvases, and keep a picture only when the screen really changed."""
    g.evaluate("scrollTo(0,0)"); g.wait_for_timeout(1500); found=[]; home=g.url; seen=set()
    els=g.query_selector_all('button,[role=button],[role=tab],summary,[aria-expanded],a[href^="#"],canvas,[class*=card i],[class*=slider i]')
    for el in els:
        if len(found)>=limit: break
        try:
            meta=el.evaluate("""e=>({tag:e.tagName,type:e.type||'',form:!!e.closest('form'),href:e.getAttribute('href')||'',
              text:((e.innerText||'')+' '+(e.getAttribute('aria-label')||'')).trim().slice(0,60),cls:String(e.className).slice(0,40)})""")
            key=(meta["tag"],meta["text"],meta["cls"])
            if key in seen or meta["form"] or meta["type"]=="submit" or NEVER.search(meta["text"]) or not el.is_visible(): continue
            seen.add(key); el.scroll_into_view_if_needed(timeout=1500); g.wait_for_timeout(600)
            box=el.bounding_box()
            if not box or box["width"]<20 or box["height"]<20: continue
            n=len(found); a=f"{d}/tap-{n:02d}a.jpg"; z=f"{d}/tap-{n:02d}b.jpg"
            g.screenshot(path=a,type="jpeg",quality=72)
            cx=box["x"]+box["width"]/2; cy=min(max(box["y"]+box["height"]/2,80),760)
            if meta["tag"]=="CANVAS" or "slider" in meta["cls"].lower():
                g.mouse.move(cx-90,cy); g.mouse.down(); g.mouse.move(cx+90,cy,steps=14); g.mouse.up(); act="drag"
            else: g.mouse.click(cx,cy); act="tap"
            g.wait_for_timeout(1600); g.screenshot(path=z,type="jpeg",quality=72)
            diff=changed(a,z)
            if diff>4: found.append({"n":n,"did":act,"on":meta["text"] or meta["cls"] or meta["tag"],"change":round(diff,1)})
            else: os.remove(a); os.remove(z)
            if g.url.split("#")[0]!=home.split("#")[0]: g.go_back(wait_until="load",timeout=30000); g.wait_for_timeout(2000)
            else: g.keyboard.press("Escape")
        except Exception: pass
    pics=[f"{d}/tap-{x['n']:02d}{k}.jpg" for x in found for k in "ab"]
    sheet(pics,f"{d}/sheet-taps.jpg"); return found
def play(g,d):
    """One-screen 3D pages have nothing to scroll: drive them with drags, keys, holds and taps on the scene itself."""
    if not g.evaluate("document.documentElement.scrollHeight<innerHeight*1.2 && !!document.querySelector('canvas')"): return []
    W,H=g.viewport_size["width"],g.viewport_size["height"]; home=g.url; files=[]; log=[]
    def safe(x,y):   # never tap a real button or link whose words say it buys, signs up or leaves
        t=g.evaluate("([x,y])=>{const e=document.elementFromPoint(x,y),a=e&&e.closest('a,button,[role=button]');return a?(a.innerText+' '+(a.getAttribute('aria-label')||'')+' '+(a.href||'')):''}",[x,y])
        return not NEVER.search(t) and not ("http" in t and urlparse(home).netloc not in t)
    def tap(x,y):
        if safe(x,y): g.mouse.click(x,y)
    def drag(x0,y0,x1,y1):
        if safe(x0,y0): g.mouse.move(x0,y0); g.mouse.down(); g.mouse.move(x1,y1,steps=20); g.mouse.up()
    def hold(k,ms=2500): g.keyboard.down(k); g.wait_for_timeout(ms); g.keyboard.up(k)
    def press_hold():
        if safe(W/2,H/2): g.mouse.move(W/2,H/2); g.mouse.down(); g.wait_for_timeout(2500); g.mouse.up()
    steps=[("start",lambda:tap(W/2,H*.55)),("tap-low",lambda:tap(W/2,H*.8)),("enter-key",lambda:g.keyboard.press("Enter")),
      ("forward",lambda:hold("ArrowUp")),("turn",lambda:(hold("ArrowRight",900),hold("ArrowUp",1500))),("wasd",lambda:hold("w")),
      ("drag-across",lambda:drag(W*.25,H/2,W*.75,H/2)),("drag-up",lambda:drag(W/2,H*.75,W/2,H*.3)),("wheel",lambda:g.mouse.wheel(0,H*2)),
      ("hold",press_hold),("tap-left",lambda:tap(W*.28,H*.45)),("tap-right",lambda:tap(W*.72,H*.45))]
    def shot(name):
        f=f"{d}/play-{len(files):02d}-{name}.jpg"; g.screenshot(path=f,type="jpeg",quality=72,timeout=60000); files.append(f); return f
    last=shot("idle")
    for name,act in steps:
        try:
            act(); g.wait_for_timeout(2500)
            if g.url.split("#")[0]!=home.split("#")[0] and urlparse(g.url).netloc!=urlparse(home).netloc:
                g.go_back(timeout=30000); g.wait_for_timeout(4000); continue
            f=shot(name); log.append({"did":name,"change":round(changed(last,f),1)}); last=f
        except Exception as e: log.append({"did":name,"error":str(e)[:100]})
    sheet(files,f"{d}/sheet-play.jpg"); return log
def walk(g,d,name,count):
    enter(g); files=[]
    try:   # a one-screen 3D page often waits for a tap before it starts
        if g.evaluate("document.documentElement.scrollHeight<innerHeight*1.2 && !!document.querySelector('canvas')"):
            g.mouse.click(g.viewport_size["width"]/2,g.viewport_size["height"]*.55); g.wait_for_timeout(5000)
    except Exception: pass
    for i in range(count):
        f=f"{d}/{name}-{i:02d}.jpg"; g.screenshot(path=f,type="jpeg",quality=72,timeout=60000); files.append(f)
        g.mouse.move(180,500); g.mouse.wheel(0,int(g.viewport_size["height"]*.8)); g.wait_for_timeout(1100)
        if len(files)>3 and Image.open(files[-1]).resize((24,24)).tobytes()==Image.open(files[-3]).resize((24,24)).tobytes(): break
    sheet(files,f"{d}/sheet-{name}.jpg"); return files
with sync_playwright() as p:
    b=p.chromium.launch(args=ARGS)
    for url in r["urls"]:
        d=f"out/references/{r.get('name','web')}/{slug(url)}"; os.makedirs(d,exist_ok=True); info={"url":url,"pages":{}}
        try:
            # desktop visit: clip of the home page scroll, and the site's own links
            c=b.new_context(viewport={"width":1280,"height":720},record_video_dir=d,record_video_size={"width":640,"height":360})
            g=c.new_page(); total=[0]
            g.on("response",lambda res:total.__setitem__(0,total[0]+int(res.headers.get("content-length",0) or 0)))
            res=g.goto(url,wait_until="load",timeout=90000); g.wait_for_timeout(r.get("wait",9000))
            info["status"]=res.status if res else None
            if res and res.status in (401,403,429):   # the site says no to robots: leave it alone
                info["error"]="refused"; c.close(); raise RuntimeError("refused")
            walk(g,d,"desktop",10)
            info["play"]=play(g,d); info["desktop"]=g.evaluate(PROBE); info["bytes_declared"]=total[0]
            host=urlparse(g.url).netloc; links=[]
            for h in g.eval_on_selector_all("a[href]","a=>a.map(x=>x.href)"):
                u=h.split("#")[0].split("?")[0].rstrip("/")
                if urlparse(u).netloc==host and u!=g.url.rstrip("/") and u not in links and not re.search(r"privacy|terms|legal|cookie|login|sign|\.(pdf|zip|jpg|png)$",u,re.I): links.append(u)
            v=g.video; c.close()
            if v: os.replace(v.path(),f"{d}/scroll-desktop.webm")
            for n,u in enumerate([url]+links[:PAGES-1]):
                rec={"record_video_dir":d,"record_video_size":{"width":390,"height":844}} if n==0 else {}
                c=b.new_context(viewport={"width":390,"height":844},device_scale_factor=2,is_mobile=True,has_touch=True,**rec)
                g=c.new_page()
                try:
                    g.goto(u,wait_until="load",timeout=90000); g.wait_for_timeout(max(8000,r.get("wait",0)))
                    walk(g,d,f"p{n}",SHOTS if n==0 else max(6,SHOTS//2)); info["pages"][f"p{n}"]={"url":u,**g.evaluate(PROBE)}
                except Exception as e: info["pages"][f"p{n}"]={"url":u,"error":str(e)[:200]}
                if n==0: info["taps"]=explore(g,d,TAPS)
                v=g.video; c.close()
                if v: os.replace(v.path(),f"{d}/scroll-phone.webm")
        except Exception as e: info["error"]=str(e)[:300]
        json.dump(info,open(f"{d}/tech.json","w"),indent=1); print(url,"done",info.get("error",""),flush=True)
        v=f"view/references/{r.get('name','web')}/{slug(url)}"; os.makedirs(v,exist_ok=True)
        for f in pathlib.Path(d).iterdir():
            if f.name=="tech.json" or f.name.startswith("sheet-"): shutil.copy(f,v)
        os.makedirs("release",exist_ok=True); shutil.make_archive(f"release/{slug(url)}","zip",d)
