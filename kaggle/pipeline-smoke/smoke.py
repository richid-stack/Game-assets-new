"""Phase 0 smoke test on a Kaggle GPU. Proves, in one run:
  1. the GPU/VRAM/RAM/disk we actually get, and that torch sees CUDA
  2. internet works for Hugging Face, GitHub, Wikimedia
  3. a harvester finds, licence-checks and downloads photos (Wikimedia Commons) into a manifest + credits file
  4. which pipeline packages install (pycolmap, trimesh, open3d)
Everything is written to /kaggle/working so the workflow publishes it."""
import json, os, subprocess, sys, time, urllib.parse, urllib.request, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import manifest as M

OUT = "/kaggle/working"
os.makedirs(f"{OUT}/photos", exist_ok=True)
report = {"started": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())}

def sh(cmd, t=600):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=t)
        return (r.stdout + r.stderr).strip()[-1500:]
    except Exception as e:
        return f"ERR {e}"

report["nvidia_smi"] = sh("nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv")
report["disk_gb_free"] = round(shutil.disk_usage("/kaggle/working").free / 1e9, 1)
try:
    import torch
    report["torch"] = torch.__version__
    report["cuda"] = torch.cuda.is_available()
    report["gpus"] = [(torch.cuda.get_device_name(i), round(torch.cuda.get_device_properties(i).total_memory / 2**30, 1)) for i in range(torch.cuda.device_count())]
except Exception as e:
    report["torch_error"] = str(e)
report["ram"] = sh("free -g | head -2")

def head(url):
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "asset-pipeline-smoke/1.0"})
        return urllib.request.urlopen(req, timeout=20).status
    except Exception as e:
        return f"ERR {e}"
report["internet"] = {u: head(u) for u in ["https://huggingface.co", "https://github.com", "https://commons.wikimedia.org", "https://api.openverse.org/v1/"]}

def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "asset-pipeline-smoke/1.0 (richid-stack game assets)"})
    return json.load(urllib.request.urlopen(req, timeout=30))

def commons(query, limit=12):
    p = {"action": "query", "format": "json", "generator": "search", "gsrsearch": f"{query} filetype:bitmap", "gsrnamespace": 6,
         "gsrlimit": limit, "prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiurlwidth": 1600}
    d = get_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(p))
    for pg in (d.get("query", {}).get("pages", {}) or {}).values():
        ii = (pg.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata", {})
        yield {"title": pg["title"].replace("File:", ""), "url": ii.get("thumburl") or ii.get("url"), "page": ii.get("descriptionurl"),
               "w": ii.get("width"), "h": ii.get("height"),
               "licence": (md.get("LicenseShortName") or {}).get("value", ""),
               "author": (md.get("Artist") or {}).get("value", "unknown")}

import re
items, rejected = [], []
for cat, q in [("tro-tro", "tro-tro Accra"), ("kiosk", "roadside kiosk Africa"), ("market-stall", "market stall Lagos"), ("shopfront", "tyre shop Africa")]:
    try:
        for r in commons(q):
            b = M.bucket(r["licence"])
            if b == "reject" or not r["url"] or (r["w"] or 0) < 1000:
                rejected.append({"title": r["title"], "licence": r["licence"], "why": "licence or size"}); continue
            iid = re.sub(r"\W+", "-", f"{cat}-{r['title']}")[:60].lower()
            fn = f"{OUT}/photos/{iid}.jpg"
            try:
                req = urllib.request.Request(r["url"], headers={"User-Agent": "asset-pipeline-smoke/1.0"})
                open(fn, "wb").write(urllib.request.urlopen(req, timeout=60).read())
            except Exception as e:
                rejected.append({"title": r["title"], "why": f"download {e}"}); continue
            items.append({"id": iid, "kind": "photo", "source": "Wikimedia Commons", "source_url": r["page"], "licence": r["licence"],
                          "author": re.sub(r"<[^>]+>", "", r["author"])[:80], "title": r["title"], "category": cat, "file": f"photos/{iid}.jpg"})
            if sum(1 for i in items if i["category"] == cat) >= 3:
                break
    except Exception as e:
        report.setdefault("harvest_errors", []).append(f"{cat}: {e}")
        
json.dump(items, open(f"{OUT}/manifest.json", "w"), indent=1)
open(f"{OUT}/CREDITS_public.md", "w").write(M.credits_md(items))
open(f"{OUT}/CREDITS_private_only.md", "w").write(M.credits_md(items, include=("private",)))
report["manifest_problems"] = M.check(items)
report["harvested"] = len(items)
report["buckets"] = {b: sum(1 for i in items if M.bucket(i["licence"]) == b) for b in ("public", "private", "reject")}
report["rejected_examples"] = rejected[:10]

report["pip"] = {p: sh(f"pip install -q {p} 2>&1 | tail -2", 900) or "ok" for p in ["pycolmap-cuda12", "trimesh", "open3d"]}
report["finished"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
json.dump(report, open(f"{OUT}/smoke_report.json", "w"), indent=1)
print(json.dumps(report, indent=1))
