"""Find new sites worth studying. Reads curated galleries, follows their entries to the real site and ranks
a site higher when more galleries picked it. Writes view/references/discovered.json."""
import json,os,re,collections
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright
r=json.load(open("pipeline/discover_request.json"))
SKIP=re.compile(r"google|facebook|twitter|x\.com|instagram|linkedin|youtube|vimeo|pinterest|tiktok|github|apple\.com|discord|medium\.com|dribbble|behance|cloudflare|wordpress\.org|gstatic|doubleclick|mailchimp|stripe\.com/|figma\.com")
ENTRY=re.compile(r"/(sites?|websites?|posts?|i|inspiration|item|project)/[^/?#]+/?$")
dom=lambda u:urlparse(u).netloc.lower().removeprefix("www.")
hits=collections.defaultdict(set); log={}
with sync_playwright() as p:
    b=p.chromium.launch(); g=b.new_page(viewport={"width":1280,"height":900})
    def links(u):
        res=g.goto(u,wait_until="domcontentloaded",timeout=60000); g.wait_for_timeout(4000)
        if res and res.status>=400: raise RuntimeError(f"status {res.status}")   # refused: skip, do not work around
        for _ in range(4): g.mouse.wheel(0,2500); g.wait_for_timeout(700)
        return g.eval_on_selector_all("a[href]","a=>a.map(x=>[x.href,(x.innerText||x.getAttribute('aria-label')||'').trim()])")
    for u in r["galleries"]:
        me=dom(u); n=0
        try:
            found=links(u); entries=[]
            for h,t in found:
                if dom(h)==me and ENTRY.search(urlparse(h).path) and h not in entries: entries.append(h)
                elif dom(h)!=me and h.startswith("http") and not SKIP.search(h): hits[dom(h)].add(me); n+=1
            for e in entries[:r.get("per_gallery",12)]:
                try:
                    out=[h for h,t in links(e) if dom(h)!=me and h.startswith("http") and not SKIP.search(h) and re.search("visit|view site|live|website",t,re.I)]
                    if out: hits[dom(out[0])].add(me); n+=1
                except Exception: pass
            log[me]=f"{n} links"
        except Exception as ex: log[me]=str(ex)[:120]
        print(me,log[me],flush=True)
os.makedirs("view/references",exist_ok=True)
ranked=sorted(({"site":k,"galleries":sorted(v)} for k,v in hits.items() if k),key=lambda x:(-len(x["galleries"]),x["site"]))
json.dump({"log":log,"sites":ranked[:200]},open("view/references/discovered.json","w"),indent=1)
