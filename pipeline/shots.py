"""Study reference sites: walk their pages like a visitor, screenshot, record a scroll clip, note the tech.
Request: {"run":n,"name":"set-name","urls":[...],"pages":5,"shots":14}"""
import json,re,os,time,pathlib
from urllib.parse import urlparse,urljoin
from playwright.sync_api import sync_playwright
from PIL import Image,ImageDraw
r=json.load(open("pipeline/shots_request.json"))
PAGES,SHOTS=r.get("pages",5),r.get("shots",14)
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
    for t in ["Reject all","Reject","Decline","Tout refuser","Refuser","Rejeitar todos","Enter without sound","Enter","Entrer"]:
        try:
            el=g.get_by_role("button",name=re.compile("^"+t+"$",re.I)).first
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
def walk(g,d,name,count):
    enter(g); files=[]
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
            g.goto(url,wait_until="load",timeout=90000); g.wait_for_timeout(9000); walk(g,d,"desktop",10)
            info["desktop"]=g.evaluate(PROBE); info["bytes_declared"]=total[0]
            host=urlparse(g.url).netloc; links=[]
            for h in g.eval_on_selector_all("a[href]","a=>a.map(x=>x.href)"):
                u=h.split("#")[0].split("?")[0].rstrip("/")
                if urlparse(u).netloc==host and u!=g.url.rstrip("/") and u not in links and not re.search(r"privacy|terms|legal|cookie|login|sign|\.(pdf|zip|jpg|png)$",u,re.I): links.append(u)
            v=g.video; c.close()
            if v: os.replace(v.path(),f"{d}/scroll-desktop.webm")
            for n,u in enumerate([url]+links[:PAGES-1]):
                c=b.new_context(viewport={"width":390,"height":844},device_scale_factor=2,is_mobile=True,has_touch=True)
                g=c.new_page()
                try:
                    g.goto(u,wait_until="load",timeout=90000); g.wait_for_timeout(8000)
                    walk(g,d,f"p{n}",SHOTS if n==0 else max(6,SHOTS//2)); info["pages"][f"p{n}"]={"url":u,**g.evaluate(PROBE)}
                except Exception as e: info["pages"][f"p{n}"]={"url":u,"error":str(e)[:200]}
                c.close()
        except Exception as e: info["error"]=str(e)[:300]
        json.dump(info,open(f"{d}/tech.json","w"),indent=1); print(url,"done",info.get("error",""),flush=True)
