"""Licence-aware photo harvester.
Sources: Wikimedia Commons, Openverse (no key); Pexels, Pixabay, Unsplash (free keys via env PEXELS_KEY, PIXABAY_KEY, UNSPLASH_KEY).
Writes out/photos/<category>/<id>.jpg, out/manifest.json, out/CREDITS_public.md, out/harvest_report.md, out/sheets/<category>.jpg.
Only items whose licence maps to the 'public' bucket are kept. Share-alike and unknown are counted but not downloaded."""
import argparse, json, os, re, sys, time, urllib.parse, urllib.request, io
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import manifest as M

UA = "asset-pipeline/1.0 (richid-stack game assets; contact via GitHub)"

def http_json(url, headers=None, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
            return json.load(urllib.request.urlopen(req, timeout=40))
        except Exception as e:
            err = e; time.sleep(2 * (i + 1))
    print("http fail", url[:90], err, file=sys.stderr)
    return None

def http_bytes(url, maxmb=25, tries=4):
    """Download with retries; honours Retry-After on 429/503 (Wikimedia and others rate-limit bursts)."""
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "image/*"})
            r = urllib.request.urlopen(req, timeout=60)
            data = r.read(maxmb * 1024 * 1024 + 1)
            if len(data) > maxmb * 1024 * 1024: raise ValueError("too big")
            return data
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 503, 502, 504):
                try: wait = int(e.headers.get("Retry-After", 5 * (i + 1)))
                except ValueError: wait = 5 * (i + 1)
                time.sleep(min(wait, 60))
            elif e.code in (403, 404, 410): break
            else: time.sleep(2 * (i + 1))
        except Exception as e:
            last = e; time.sleep(2 * (i + 1))
    raise last

def strip_html(s): return re.sub(r"<[^>]+>", "", s or "").strip()[:100] or "unknown"

# ---- sources: each yields dicts {source,url,page,licence,author,title,w,h}
def wikimedia(q, n):
    p = {"action": "query", "format": "json", "generator": "search", "gsrsearch": f"{q} filetype:bitmap", "gsrnamespace": 6,
         "gsrlimit": min(n, 50), "prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiurlwidth": 2000}
    d = http_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(p))
    for pg in ((d or {}).get("query", {}).get("pages", {}) or {}).values():
        ii = (pg.get("imageinfo") or [{}])[0]; md = ii.get("extmetadata", {})
        yield {"source": "Wikimedia Commons", "url": ii.get("thumburl") or ii.get("url"), "page": ii.get("descriptionurl"),
               "licence": (md.get("LicenseShortName") or {}).get("value", ""), "author": strip_html((md.get("Artist") or {}).get("value")),
               "title": pg["title"].replace("File:", ""), "w": ii.get("width"), "h": ii.get("height")}

def openverse(q, n):
    p = {"q": q, "license_type": "commercial,modification", "page_size": min(n, 20), "extension": "jpg,jpeg,png", "mature": "false"}
    d = http_json("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(p))
    for r in (d or {}).get("results", []):
        lic = r.get("license", "")
        yield {"source": f"Openverse/{r.get('source')}", "url": r.get("url"), "page": r.get("foreign_landing_url"),
               "licence": lic, "author": r.get("creator") or "unknown", "title": r.get("title") or q, "w": r.get("width"), "h": r.get("height")}

def pexels(q, n):
    k = os.environ.get("PEXELS_KEY")
    if not k: return
    d = http_json("https://api.pexels.com/v1/search?" + urllib.parse.urlencode({"query": q, "per_page": min(n, 40)}), {"Authorization": k})
    for r in (d or {}).get("photos", []):
        yield {"source": "Pexels", "url": r["src"].get("large2x") or r["src"]["original"], "page": r["url"], "licence": "Pexels License",
               "author": r.get("photographer", "unknown"), "title": r.get("alt") or q, "w": r.get("width"), "h": r.get("height")}

def pixabay(q, n):
    k = os.environ.get("PIXABAY_KEY")
    if not k: return
    d = http_json("https://pixabay.com/api/?" + urllib.parse.urlencode({"key": k, "q": q, "image_type": "photo", "per_page": max(3, min(n, 50)), "safesearch": "true"}))
    for r in (d or {}).get("hits", []):
        yield {"source": "Pixabay", "url": r.get("largeImageURL"), "page": r.get("pageURL"), "licence": "Pixabay License",
               "author": r.get("user", "unknown"), "title": r.get("tags") or q, "w": r.get("imageWidth"), "h": r.get("imageHeight")}

def unsplash(q, n):
    k = os.environ.get("UNSPLASH_KEY")
    if not k: return
    d = http_json("https://api.unsplash.com/search/photos?" + urllib.parse.urlencode({"query": q, "per_page": min(n, 30)}), {"Authorization": f"Client-ID {k}"})
    for r in (d or {}).get("results", []):
        yield {"source": "Unsplash", "url": r["urls"].get("regular"), "page": r["links"]["html"], "licence": "Unsplash License",
               "author": (r.get("user") or {}).get("name", "unknown"), "title": r.get("alt_description") or q, "w": r.get("width"), "h": r.get("height")}

SOURCES = {"wikimedia": wikimedia, "openverse": openverse, "pexels": pexels, "pixabay": pixabay, "unsplash": unsplash}

# ---- image quality helpers
def dhash(img, size=8):
    g = img.convert("L").resize((size + 1, size))
    px = list(g.getdata()); bits = 0
    for y in range(size):
        for x in range(size):
            bits = (bits << 1) | (px[y * (size + 1) + x] > px[y * (size + 1) + x + 1])
    return bits

def sharpness(img):
    import numpy as np
    a = np.asarray(img.convert("L").resize((512, 512)), dtype="float32")
    lap = a[1:-1, 1:-1] * 4 - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:]
    return float(lap.var())

def hamming(a, b): return bin(a ^ b).count("1")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", default=os.path.join(os.path.dirname(__file__), "queries.json"))
    ap.add_argument("--out", default="out")
    ap.add_argument("--categories", default="")
    ap.add_argument("--sources", default="wikimedia,openverse,pexels,pixabay,unsplash")
    ap.add_argument("--per-query", type=int, default=6)
    ap.add_argument("--per-category", type=int, default=30)
    ap.add_argument("--min-side", type=int, default=900)
    ap.add_argument("--min-sharp", type=float, default=40.0)
    ap.add_argument("--max-side", type=int, default=2400)
    ap.add_argument("--max-minutes", type=float, default=150, help="stop harvesting after this long and still write results")
    ap.add_argument("--buckets", default="public", help="licence buckets to keep: public (public repo), public,private (private repo only)")
    a = ap.parse_args()
    from PIL import Image
    qs = json.load(open(a.queries))
    cats = [c for c in a.categories.split(",") if c] or list(qs)
    srcs = [s for s in a.sources.split(",") if s in SOURCES]
    os.makedirs(a.out, exist_ok=True)
    items, seen_url, hashes, stats = [], set(), [], {"rejected": {}, "licence_bucket": {}}
    def rej(why): stats["rejected"][why] = stats["rejected"].get(why, 0) + 1
    t0 = time.time(); late = lambda: (time.time() - t0) / 60 > a.max_minutes
    for cat in cats:
        if late(): print("time limit reached, stopping", file=sys.stderr); break
        os.makedirs(f"{a.out}/photos/{cat}", exist_ok=True)
        got = 0
        for q in qs.get(cat, []):
            for sname in srcs:
                if got >= a.per_category or late(): break
                try:
                    cands = list(SOURCES[sname](q, a.per_query * 3))
                except Exception as e:
                    print("source error", sname, e, file=sys.stderr); continue
                taken = 0
                pre = []
                for c in cands:
                    if not c.get("url") or c["url"] in seen_url: continue
                    seen_url.add(c["url"])
                    b = M.bucket(c["licence"]); stats["licence_bucket"][b] = stats["licence_bucket"].get(b, 0) + 1
                    if b not in a.buckets.split(","): rej(f"licence:{b}"); continue
                    if min(c.get("w") or 99999, c.get("h") or 99999) < a.min_side: rej("too-small"); continue
                    pre.append(c)
                def fetch(c):
                    try: return c, http_bytes(c["url"]), None
                    except Exception as e: return c, None, e
                with ThreadPoolExecutor(max_workers=4) as ex: fetched = list(ex.map(fetch, pre))
                for c, data, err in fetched:
                    if got >= a.per_category or taken >= a.per_query or late(): break
                    try:
                        if err: raise err
                        img = Image.open(io.BytesIO(data)); img.load()
                    except Exception as e:
                        code = getattr(e, "code", None)
                        rej(f"download:{code or type(e).__name__}"); continue
                    if min(img.size) < a.min_side: rej("too-small"); continue
                    if sharpness(img) < a.min_sharp: rej("blurry"); continue
                    h = dhash(img)
                    if any(hamming(h, o) <= 4 for o in hashes): rej("duplicate"); continue
                    hashes.append(h)
                    img = img.convert("RGB")
                    if max(img.size) > a.max_side:
                        img.thumbnail((a.max_side, a.max_side))
                    iid = f"{cat}-{len(items):05d}"
                    img.save(f"{a.out}/photos/{cat}/{iid}.jpg", quality=92)
                    items.append({"id": iid, "kind": "photo", "source": c["source"], "source_url": c["page"] or c["url"], "licence": c["licence"],
                                  "author": c["author"], "title": c["title"][:120], "category": cat, "query": q,
                                  "file": f"photos/{cat}/{iid}.jpg", "width": img.size[0], "height": img.size[1]})
                    got += 1; taken += 1; time.sleep(0.1)
        print(cat, got, file=sys.stderr)
    json.dump(items, open(f"{a.out}/manifest.json", "w"), indent=1)
    open(f"{a.out}/CREDITS_public.md", "w").write(M.credits_md(items))
    open(f"{a.out}/CREDITS_private_only.md", "w").write(M.credits_md(items, include=("private",)))
    # contact sheets so photos can be judged without downloading
    os.makedirs(f"{a.out}/sheets", exist_ok=True)
    for cat in cats:
        rows = [i for i in items if i["category"] == cat][:24]
        if not rows: continue
        sheet = Image.new("RGB", (6 * 240, ((len(rows) + 5) // 6) * 180), (20, 20, 20))
        for n, i in enumerate(rows):
            t = Image.open(f"{a.out}/{i['file']}"); t.thumbnail((236, 176))
            sheet.paste(t, ((n % 6) * 240 + 2, (n // 6) * 180 + 2))
        sheet.save(f"{a.out}/sheets/{cat}.jpg", quality=80)
    by_cat = {}
    for i in items: by_cat[i["category"]] = by_cat.get(i["category"], 0) + 1
    rep = ["# Harvest report", "", f"Kept {len(items)} photos.", "", "| Category | Kept |", "|---|---|"]
    rep += [f"| {c} | {by_cat.get(c, 0)} |" for c in cats]
    rep += ["", "Sources used: " + ", ".join(srcs), "", "Rejected / skipped:", ""] + [f"- {k}: {v}" for k, v in sorted(stats["rejected"].items())]
    rep += ["", "Licence buckets seen: " + json.dumps(stats["licence_bucket"])]
    open(f"{a.out}/harvest_report.md", "w").write("\n".join(rep) + "\n")
    print("\n".join(rep))

if __name__ == "__main__":
    main()
