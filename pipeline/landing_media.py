#!/usr/bin/env python3
"""Fetch maps, textures, skies and photos listed in landing_media.json. Public domain, CC0 or CC-BY only."""
import io, json, math, os, re, sys, time, urllib.parse, urllib.request
from PIL import Image, ImageDraw
Image.MAX_IMAGE_PIXELS = None
UA = {"User-Agent": "landing-asset-fetch/1.0 (https://github.com/richid-stack/Game-assets-new)"}
OUT = "out"
credits, shots = [], []


def get(url, raw=False):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
                data = r.read()
            return data if raw else json.loads(data)
        except Exception as exc:
            err = exc
            time.sleep(3 * (i + 1))
    raise err


def commons(params):
    q = {"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime", "iiurlwidth": 1600}
    q.update(params)
    pages = get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(q)).get("query", {}).get("pages", {})
    return sorted(pages.values(), key=lambda p: p.get("index", 0))


def free(meta):
    lic = meta.get("LicenseShortName", {}).get("value", "")
    return lic if re.match(r"(?i)(cc0|public domain|cc by \d)", lic) else None


def save(img, name, side, q=86):
    img = img.convert("RGB")
    img.thumbnail((side, side))
    img.save(f"{OUT}/{name}", quality=q)


def note(label, img):
    t = img.convert("RGB").copy()
    t.thumbnail((400, 228))
    shots.append((label, t))


def files(cfg):
    for name, urls in cfg.items():
        for url in urls:
            try:
                if url.startswith("commons:"):
                    info = commons({"titles": "File:" + url[8:], "iiurlwidth": 8192})[0]["imageinfo"][0]
                    url = info.get("thumburl") or info["url"]
                img = Image.open(io.BytesIO(get(url, raw=True)))
                save(img, name, 8192, 92)
                note(name, img)
                credits.append({"file": name, "source": url, "license": "MIT (three.js)" if "three.js" in url else "public domain (NASA)"})
                break
            except Exception as exc:
                print(f"{name} from {url}: {exc}", file=sys.stderr)


def textures(cfg):
    for kind, ids in cfg.items():
        for aid in ids:
            try:
                f = get(f"https://api.polyhaven.com/files/{aid}")
                for m, short in (("Diffuse", "diff"), ("nor_gl", "nor"), ("Rough", "rough")):
                    img = Image.open(io.BytesIO(get(f[m]["2k"]["jpg"]["url"], raw=True)))
                    save(img, f"tex_{kind}_{aid}_{short}.jpg", 2048, 90)
                    if short == "diff":
                        note(f"{kind}: {aid}", img)
                credits.append({"file": f"tex_{kind}_{aid}_*", "source": f"https://polyhaven.com/a/{aid}", "license": "CC0"})
            except Exception as exc:
                print(f"texture {aid}: {exc}", file=sys.stderr)


def skies(ids):
    for aid in ids:
        try:
            f = get(f"https://api.polyhaven.com/files/{aid}")
            img = Image.open(io.BytesIO(get(f["tonemapped"]["url"], raw=True)))
            save(img, f"sky_{aid}.jpg", 8192, 90)
            note(f"sky: {aid}", img)
            credits.append({"file": f"sky_{aid}.jpg", "source": f"https://polyhaven.com/a/{aid}", "license": "CC0"})
        except Exception as exc:
            print(f"sky {aid}: {exc}", file=sys.stderr)


def photos(cfg, per=5):
    for key, queries in cfg.items():
        got, seen = 0, set()
        for query in queries if isinstance(queries, list) else [queries]:
          if got >= per:
              break
          try:
              found = commons({"generator": "search", "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": 6, "gsrlimit": 50, "iiurlwidth": 1280})
          except Exception as exc:
              print(f"search {key}: {exc}", file=sys.stderr)
              continue
          print(f"search {key} '{query}': {len(found)} results", file=sys.stderr)
          for p in found:
            info = p.get("imageinfo", [{}])[0]
            meta = info.get("extmetadata", {})
            lic = free(meta)
            if got >= per or p["title"] in seen or not lic or info.get("width", 0) < 1200 or info.get("width", 0) < info.get("height", 1) * 1.2:
                continue
            seen.add(p["title"])
            try:
                img = Image.open(io.BytesIO(get(info.get("thumburl") or info["url"], raw=True)))
                name = f"photo_{key}_{got + 1}.jpg"
                save(img, name, 1600)
                note(name, img)
                author = re.sub("<[^>]+>", "", meta.get("Artist", {}).get("value", "unknown")).strip()[:80]
                credits.append({"file": name, "title": p["title"], "author": author, "license": lic, "source": info["descriptionurl"]})
                got += 1
                time.sleep(1)
            except Exception as exc:
                print(f"photo {p.get('title')}: {exc}", file=sys.stderr)
        print(f"== {key}: {got}")


def sheet(cols=5, w=400, h=250):
    img = Image.new("RGB", (cols * w, math.ceil(len(shots) / cols) * h), "#22242a")
    draw = ImageDraw.Draw(img)
    for i, (label, pic) in enumerate(shots):
        x, y = (i % cols) * w, (i // cols) * h
        img.paste(pic, (x, y))
        draw.text((x + 6, y + h - 16), label.encode("ascii", "replace").decode(), fill="white")
    img.save(f"{OUT}/sheet.jpg", quality=82)


if __name__ == "__main__":
    cfg = json.load(open("pipeline/landing_media.json"))
    os.makedirs(OUT, exist_ok=True)
    files(cfg.get("files", {}))
    textures(cfg.get("textures", {}))
    skies(cfg.get("skies_tonemapped", []))
    photos(cfg.get("photos", {}))
    json.dump(credits, open(f"{OUT}/credits.json", "w"), indent=1)
    sheet()
    print(len(credits), "items")
