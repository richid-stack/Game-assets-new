"""Fetch freely licensed photos and video from Wikimedia Commons, with credits.
Request: {"name":..,"queries":{key:words},"videos":{key:words},"per":4}"""
import json,pathlib,urllib.request,urllib.parse,re,io,time,subprocess
from PIL import Image,ImageDraw
r=json.load(open("pipeline/photos_request.json")); d=pathlib.Path("view/photos")/r["name"]; d.mkdir(parents=True,exist_ok=True)
UA={"User-Agent":"LandingStudio/1.0 (https://github.com/richid-stack/Game-assets-new) python-urllib"}
def get(u):
    for t in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=120).read()
        except Exception as e: print("retry",str(e)[:100],u[:120]); time.sleep(6*(t+1))
    raise RuntimeError(u)
OK=re.compile(r"^(CC0|Public domain|CC BY(-SA)? [\d.]+)",re.I); credits=[]; cells=[]
def search(q,kind,extra):
    api="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","format":"json","generator":"search","gsrsearch":q+" filetype:"+kind,"gsrnamespace":6,"gsrlimit":20,**extra})
    return sorted(json.loads(get(api)).get("query",{}).get("pages",{}).values(),key=lambda p:p["index"])
def credit(f,p,i,m,lic):
    credits.append({"file":f,"title":p["title"],"author":re.sub("<[^>]+>","",m.get("Artist",{}).get("value","")).strip()[:80],"licence":lic,"page":i["descriptionurl"]})
def cell(f,im):
    c=Image.new("RGB",(300,250),"white"); im.thumbnail((300,230)); c.paste(im,(0,18)); ImageDraw.Draw(c).text((3,3),f,fill="black"); cells.append(c)
for key,q in r.get("queries",{}).items():
    time.sleep(6); n=0
    try:
        pages=search(q,"bitmap",{"prop":"imageinfo","iiprop":"url|extmetadata|size","iiurlwidth":1920})
    except Exception as e: print(key,e); continue
    print(key,len(pages),"found")
    for p in pages:
        i=p["imageinfo"][0]; m=i["extmetadata"]; lic=m.get("LicenseShortName",{}).get("value","")
        if n>=r.get("per",4) or not OK.match(lic) or i["width"]<1600: continue
        try: im=Image.open(io.BytesIO(get(i["thumburl"]))).convert("RGB")
        except Exception: continue
        f=f"{key}-{n}.jpg"; im.save(d/f,quality=90); n+=1; time.sleep(1); credit(f,p,i,m,lic); cell(f,im)
for key,q in r.get("videos",{}).items():
    time.sleep(6); n=0
    try:
        pages=search(q,"video",{"prop":"videoinfo","viprop":"url|extmetadata|size|derivatives"})
    except Exception as e: print(key,e); continue
    print(key,len(pages),"videos")
    for p in pages:
        i=p["videoinfo"][0]; m=i["extmetadata"]; lic=m.get("LicenseShortName",{}).get("value","")
        if n>=r.get("vper",2) or not OK.match(lic) or i.get("width",0)<1280: continue
        ds=[x for x in i.get("derivatives",[]) if 700<=x.get("height",0)<=1100]
        src=min(ds,key=lambda x:x["height"])["src"] if ds else i["url"]
        try:
            open("in.bin","wb").write(get(src)); f=f"{key}-{n}.mp4"
            subprocess.run(["ffmpeg","-v","error","-y","-i","in.bin","-t","10","-an","-vf","scale=-2:720,fps=30","-c:v","libx264","-crf","26","-pix_fmt","yuv420p","-movflags","+faststart",str(d/f)],check=True,timeout=300)
            for k,t in enumerate((0,3,7)):
                subprocess.run(["ffmpeg","-v","error","-y","-ss",str(t),"-i",str(d/f),"-frames:v","1",f"s.jpg"],check=True)
                cell(f"{f} @{t}s",Image.open("s.jpg").convert("RGB"))
        except Exception as e: print("video failed",e); continue
        n+=1; credit(f,p,i,m,lic)
if not cells: raise SystemExit("nothing fetched")
o=Image.new("RGB",(1800,250*((len(cells)+5)//6)),"white")
for k,c in enumerate(cells): o.paste(c,((k%6)*300,(k//6)*250))
o.save(d/"sheet.jpg",quality=80); json.dump(credits,open(d/"credits.json","w"),indent=1); print(len(cells),"cells")
