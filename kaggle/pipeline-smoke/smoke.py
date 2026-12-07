"""Phase 0 smoke test on a Kaggle GPU. Proves, in one run:
  1. the GPU/VRAM/RAM/disk we actually get, and that torch sees CUDA
  2. internet works for Hugging Face, GitHub, Wikimedia
  3. a harvester finds, licence-checks and downloads photos (Wikimedia Commons) into a manifest + credits file
  4. which pipeline packages install (pycolmap, trimesh, open3d)
Everything is written to /kaggle/working so the workflow publishes it."""
import json, os, subprocess, sys, time, urllib.parse, urllib.request, shutil

import types
M = types.ModuleType('manifest')
exec(compile('"""Asset-pipeline manifest: one record per source image/video/model with its licence, plus a credits generator.\n\nA manifest is a JSON list of items. Every item must carry enough to credit the author and to decide which repo may hold it:\n  public  -> safe to publish in this (public) repo, credit line generated automatically\n  private -> keep in the private repo only (share-alike, unknown, or non-redistributable)\n  reject  -> do not use (non-commercial, no-derivatives, or no licence)\n"""\nimport json, re, sys\n\nREQUIRED = ["id", "kind", "source", "source_url", "licence", "author", "title", "category"]\nKINDS = {"photo", "video", "model", "own"}\nPUBLIC = {"cc0", "pdm", "cc-by", "pexels", "pixabay", "unsplash", "own"}\nPRIVATE = {"cc-by-sa", "unknown"}\nREJECT = {"cc-by-nc", "cc-by-nc-sa", "cc-by-nd", "cc-by-nc-nd", "all-rights-reserved"}\n\ndef norm_licence(s):\n    """Map free-text licence names (Wikimedia, Openverse, Flickr...) to our small vocabulary."""\n    t = (s or "").strip().lower().replace("_", "-").replace(" ", "-")\n    t = re.sub(r"-?[0-9]\\.[0-9](-[a-z]+)?$", "", t)  # drop version and jurisdiction suffix\n    t = t.replace("creative-commons-", "cc-")\n    if t in ("cc0", "cc-zero", "cc0-1.0", "public-domain-dedication", "cc0-public-domain-dedication"):\n        return "cc0"\n    if t in ("pd", "pdm", "public-domain", "public-domain-mark", "pd-self", "pd-old", "pd-usgov"):\n        return "pdm"\n    if t in ("by", "cc-by"): return "cc-by"\n    if t in ("by-sa", "cc-by-sa"): return "cc-by-sa"\n    for k in ("by-nc-nd", "by-nc-sa", "by-nc", "by-nd"):\n        if t in (k, "cc-" + k): return "cc-" + k\n    if "nc" in t.split("-") and "by" in t.split("-"): return "cc-by-nc"\n    if t.startswith("pexels"): return "pexels"\n    if t.startswith("pixabay"): return "pixabay"\n    if t.startswith("unsplash"): return "unsplash"\n    if t in ("own", "own-work", "owner"): return "own"\n    if t in ("arr", "all-rights-reserved", "copyright"): return "all-rights-reserved"\n    return "unknown"\n\ndef bucket(licence):\n    l = norm_licence(licence)\n    if l in PUBLIC: return "public"\n    if l in PRIVATE: return "private"\n    return "reject"\n\ndef validate(item):\n    errs = [f"missing {k}" for k in REQUIRED if not item.get(k)]\n    if item.get("kind") not in KINDS: errs.append(f"kind must be one of {sorted(KINDS)}")\n    return errs\n\ndef credit_line(item):\n    l = norm_licence(item["licence"])\n    if l in ("cc0", "pdm", "own"):\n        return f"{item[\'title\']} ({item[\'source\']}, {l.upper()})"\n    return f"\\"{item[\'title\']}\\" by {item[\'author\']} ({item[\'source\']}), {l.upper()}: {item[\'source_url\']}"\n\ndef credits_md(items, include=("public",)):\n    rows = [i for i in items if bucket(i["licence"]) in include]\n    rows.sort(key=lambda i: (i["category"], i["id"]))\n    out = ["# Source credits", ""]\n    cat = None\n    for i in rows:\n        if i["category"] != cat:\n            cat = i["category"]; out += ["", f"## {cat}", ""]\n        out.append(f"- {credit_line(i)}")\n    return "\\n".join(out) + "\\n"\n\ndef load(path):\n    return json.load(open(path))\n\ndef check(items):\n    problems, seen = [], set()\n    for n, it in enumerate(items):\n        for e in validate(it): problems.append(f"item {n} ({it.get(\'id\')}): {e}")\n        if it.get("id") in seen: problems.append(f"item {n}: duplicate id {it[\'id\']}")\n        seen.add(it.get("id"))\n    return problems\n\nif __name__ == "__main__":\n    items = load(sys.argv[1])\n    p = check(items)\n    if p:\n        print("\\n".join(p)); sys.exit(1)\n    counts = {}\n    for i in items: counts[bucket(i["licence"])] = counts.get(bucket(i["licence"]), 0) + 1\n    print(len(items), "items", counts)\n    if len(sys.argv) > 2: open(sys.argv[2], "w").write(credits_md(items))\n', 'manifest', 'exec'), M.__dict__)
OUT = os.environ.get("SMOKE_OUT", "/kaggle/working")
os.makedirs(f"{OUT}/photos", exist_ok=True)
report = {"started": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())}

def sh(cmd, t=600):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=t)
        return (r.stdout + r.stderr).strip()[-1500:]
    except Exception as e:
        return f"ERR {e}"

report["nvidia_smi"] = sh("nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv")
report["disk_gb_free"] = round(shutil.disk_usage(OUT).free / 1e9, 1)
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
