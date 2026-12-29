"""Open a design gallery, click through its items like a visitor, take 3 timed pictures of each (so motion shows).
Request: {"url": "https://recent.design/", "name": "recent", "match": "/i/", "items": 24, "run": 1}"""
import json,os,re,pathlib,collections,urllib.robotparser
from urllib.parse import urljoin,urlparse
from playwright.sync_api import sync_playwright
from PIL import Image,ImageDraw
req=json.load(open("pipeline/gallery_request.json"))
def detect(hrefs,home):
    """Item pages are usually the biggest family of same-site links, such as /i/<x> or /website/<x>."""
    fam=collections.defaultdict(list)
    for h in hrefs:
        u=urlparse(h); parts=[x for x in u.path.split("/") if x]
        if u.netloc.removeprefix("www.")==urlparse(home).netloc.removeprefix("www.") and len(parts)>=2 and h not in fam[parts[0]]: fam[parts[0]].append(h)
    best=max(fam.items(),key=lambda kv:len(kv[1]),default=(None,[]))
    return best[0],best[1]
def run(r):
    d=pathlib.Path("view/references")/r["name"]; d.mkdir(parents=True,exist_ok=True)
    robots=urllib.robotparser.RobotFileParser(urljoin(r["url"],"/robots.txt")); robots.read()
    log={"url":r["url"],"items":[]}
    with sync_playwright() as p:
        b=p.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        g=b.new_page(viewport={"width":1280,"height":800})
        res=g.goto(r["url"],wait_until="load",timeout=90000); g.wait_for_timeout(6000)
        if res.status in (401,403,429) or not robots.can_fetch("*",r["url"]): raise RuntimeError(f"refused: {res.status}")
        for i in range(4):
            g.screenshot(path=str(d/f"sheet-home-{i}.jpg"),type="jpeg",quality=75); g.mouse.wheel(0,700); g.wait_for_timeout(1800)
        hrefs=g.eval_on_selector_all("a[href]","a=>a.map(x=>x.href)")
        if r.get("match"): links=list(dict.fromkeys(h for h in hrefs if r["match"] in h and not any(x in h for x in r.get("skip",[]))))
        else: log["family"],links=detect(hrefs,g.url)
        log["all_links"]=list(dict.fromkeys(hrefs))[:150]; print(r["url"],res.status,log.get("family"),len(links))
        cells=[]
        for n,u in enumerate(links[:r.get("items",24)]):
            if not robots.can_fetch("*",u): continue
            try:
                res=g.goto(u,wait_until="load",timeout=60000)
                if res and res.status in (401,403,429): break
                g.wait_for_timeout(3500); frames=[]
                for k in range(3):
                    f=f"/tmp/{n}-{k}.jpg"; g.screenshot(path=f,type="jpeg",quality=80); frames.append(Image.open(f).convert("RGB").resize((426,266))); g.wait_for_timeout(1400)
                row=Image.new("RGB",(1290,288),"white")
                for k,im in enumerate(frames): row.paste(im,(k*432,22))
                ImageDraw.Draw(row).text((4,6),f"{n+1}. {u.split('/')[-1]}",fill="black"); cells.append(row)
                log["items"].append({"n":n+1,"url":u,"title":g.title(),"videos":g.locator("video").count()})
            except Exception as e: log["items"].append({"n":n+1,"url":u,"error":str(e)[:150]})
    for s in range(0,len(cells),8):
        part=cells[s:s+8]; o=Image.new("RGB",(1290,296*len(part)),"black")
        for k,c in enumerate(part): o.paste(c,(0,k*296))
        o.save(d/f"sheet-items-{s//8}.jpg",quality=82)
    json.dump(log,open(d/"items.json","w"),indent=1)
    print(len(cells),"items captured")
for r in req.get("galleries",[req]):
    try: run(r)
    except BaseException as e: print(r["url"],"failed:",str(e)[:200])
