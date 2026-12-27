import json,re
from playwright.sync_api import sync_playwright
r=json.load(open("pipeline/shots_request.json"))
import os
with sync_playwright() as p:
    b=p.chromium.launch(args=["--use-gl=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"])
    for url in r["urls"]:
        d="out/references/web/"+re.sub(r"[^a-z0-9]+","-",url.split("//")[-1].lower()).strip("-");os.makedirs(d,exist_ok=True)
        g=b.new_page(viewport={"width":390,"height":844},device_scale_factor=2,is_mobile=True,has_touch=True)
        try:
            g.goto(url,wait_until="load",timeout=90000);g.wait_for_timeout(8000)
            for i in range(40):
                g.screenshot(path=f"{d}/{i:02d}.jpg",type="jpeg",quality=80)
                g.mouse.wheel(0,700);g.wait_for_timeout(900)
        except Exception as e: print(url,e)
        g.close()
