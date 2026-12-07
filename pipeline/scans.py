"""Harvest ready-made 3D scans/models with clear licences: Poly Haven (CC0) and Sketchfab (CC0 / CC-BY / CC-BY-SA, needs SKETCHFAB_TOKEN).
Writes models/<source>/<id>/ (glTF + textures), manifest_scans.json (same schema as pipeline/manifest.py) and a report.
Public repo: use --sources polyhaven (and sketchfab with --buckets public: only CC0/CC-BY). Private repo: --buckets public,private.
"""
import argparse, json, os, sys, time, urllib.request, urllib.parse, urllib.error, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("manifest", os.path.join(HERE, "manifest.py")); M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
UA = "gameassets-pipeline/1.0 (personal game project)"

def http(url, hdr=None, tries=4, raw=False, maxmb=300):
    last = None
    for i in range(tries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, **(hdr or {})}), timeout=90)
            d = r.read(maxmb * 1048576 + 1)
            if len(d) > maxmb * 1048576: raise ValueError("too big")
            return d if raw else json.loads(d)
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (404, 403, 401, 410): break
            try: w = int(e.headers.get("Retry-After", 5 * (i + 1)))
            except ValueError: w = 5 * (i + 1)
            time.sleep(min(w, 60))
        except Exception as e: last = e; time.sleep(3 * (i + 1))
    raise last

# ---------- Poly Haven ----------
def polyhaven_pick(files, res="1k"):
    """Return (main_url, {relpath: url}) for the glTF at the requested resolution, or None."""
    g = (files.get("gltf") or {})
    for r in (res, "2k", "1k", "4k"):
        e = (g.get(r) or {}).get("gltf")
        if e and e.get("url"):
            return e["url"], {k: v["url"] for k, v in (e.get("include") or {}).items() if v.get("url")}
    return None

def polyhaven(a, items, rej):
    assets = http("https://api.polyhaven.com/assets?t=models")
    ids = sorted(assets)
    cats = [c for c in a.categories.split(",") if c]
    n = 0
    for aid in ids:
        if n >= a.per_source: break
        meta = assets[aid]
        if cats and not (set(meta.get("categories", [])) | set(meta.get("tags", []))) & set(cats): continue
        dest = f"{a.out}/models/polyhaven/{aid}"
        if os.path.exists(f"{dest}/.done"): continue
        try:
            pick = polyhaven_pick(http(f"https://api.polyhaven.com/files/{aid}"), a.res)
            if not pick: rej("polyhaven:no-gltf"); continue
            main, inc = pick; os.makedirs(dest, exist_ok=True)
            open(f"{dest}/{aid}.gltf", "wb").write(http(main, raw=True))
            for rel, u in inc.items():
                p = os.path.join(dest, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(http(u, raw=True))
            open(f"{dest}/.done", "w").write("1")
        except Exception as e: rej(f"polyhaven:{getattr(e, 'code', type(e).__name__)}"); continue
        items.append({"id": f"polyhaven-{aid}", "kind": "model", "source": "Poly Haven", "source_url": f"https://polyhaven.com/a/{aid}",
                      "licence": "cc0", "author": ", ".join((meta.get("authors") or {}).keys()) or "Poly Haven", "title": meta.get("name", aid),
                      "category": (meta.get("categories") or ["model"])[0], "file": f"models/polyhaven/{aid}/{aid}.gltf"})
        n += 1; time.sleep(0.5)

# ---------- Sketchfab ----------
SK_LIC = {"cc0": "cc0", "by": "cc-by", "by-sa": "cc-by-sa"}
def sketchfab_results(q, lic, tok):
    u = "https://api.sketchfab.com/v3/search?" + urllib.parse.urlencode({"type": "models", "downloadable": "true", "license": lic, "q": q, "sort_by": "-likeCount", "count": 24})
    return http(u, {"Authorization": f"Token {tok}"}).get("results", [])

def sketchfab(a, items, rej):
    tok = os.environ.get("SKETCHFAB_TOKEN")
    if not tok: print("no SKETCHFAB_TOKEN, skipping sketchfab", file=sys.stderr); return
    qs = json.load(open(a.queries))
    got = 0; seen = set()
    cats = [c for c in a.categories.split(",") if c]
    for cat, spec_ in qs.items():
        if cats and cat not in cats: continue
        n = 0
        for q in (spec_ if isinstance(spec_, list) else spec_.get("sketchfab", spec_.get("queries", []))):
            for lic, norm in SK_LIC.items():
                if M.bucket(norm) not in a.buckets.split(","): continue
                try: res = sketchfab_results(q + " photogrammetry scan", lic, tok)
                except Exception as e: rej(f"sketchfab-search:{getattr(e, 'code', type(e).__name__)}"); continue
                for m in res:
                    uid = m["uid"]
                    if uid in seen or n >= a.per_category or got >= a.per_source: continue
                    seen.add(uid)
                    if (m.get("faceCount") or 0) > a.max_faces: rej("too-heavy"); continue
                    dest = f"{a.out}/models/sketchfab/{uid}"
                    try:
                        dl = http(f"https://api.sketchfab.com/v3/models/{uid}/download", {"Authorization": f"Token {tok}"})
                        url = (dl.get("gltf") or {}).get("url")
                        if not url: rej("sketchfab:no-gltf"); continue
                        os.makedirs(dest, exist_ok=True); open(f"{dest}/model.zip", "wb").write(http(url, raw=True, maxmb=400))
                    except Exception as e: rej(f"sketchfab-dl:{getattr(e, 'code', type(e).__name__)}"); continue
                    items.append({"id": f"sketchfab-{uid}", "kind": "model", "source": "Sketchfab", "source_url": m.get("viewerUrl") or f"https://sketchfab.com/3d-models/{uid}",
                                  "licence": norm, "author": (m.get("user") or {}).get("displayName", "unknown"), "title": m.get("name", uid)[:120],
                                  "category": cat, "file": f"models/sketchfab/{uid}/model.zip", "faces": m.get("faceCount")})
                    n += 1; got += 1; time.sleep(1.0)
        print("sketchfab", cat, n, file=sys.stderr)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out"); ap.add_argument("--sources", default="polyhaven")
    ap.add_argument("--buckets", default="public"); ap.add_argument("--categories", default="")
    ap.add_argument("--queries", default=os.path.join(HERE, "queries.json")); ap.add_argument("--per-category", type=int, default=6)
    ap.add_argument("--per-source", type=int, default=200); ap.add_argument("--res", default="1k"); ap.add_argument("--max-faces", type=int, default=500000)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    items, rejects = [], {}
    def rej(r): rejects[r] = rejects.get(r, 0) + 1
    for s in a.sources.split(","):
        {"polyhaven": polyhaven, "sketchfab": sketchfab}[s](a, items, rej)
    bad = [(i["id"], M.validate(i)) for i in items if M.validate(i)]
    json.dump(items, open(f"{a.out}/manifest_scans.json", "w"), indent=1)
    open(f"{a.out}/CREDITS_scans_public.md", "w").write(M.credits_md(items))
    open(f"{a.out}/CREDITS_scans_private_only.md", "w").write(M.credits_md(items, include=("private",)))
    open(f"{a.out}/scans_report.md", "w").write(f"# Scan harvest\n\nKept {len(items)} models.\n\nRejected: {json.dumps(rejects)}\n\nManifest problems: {bad}\n")
    print("kept", len(items), rejects)
if __name__ == "__main__": main()
