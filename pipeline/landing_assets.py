#!/usr/bin/env python3
"""Fetch the models and skies listed in landing_wants.json, for landing pages.

Sketchfab: CC0 and CC-BY only, each with ATTRIBUTION.txt. Poly Haven HDRIs: CC0.
Writes out/<key>.zip, out/manifest.json, out/CREDITS.md and out/sheet.jpg. Reuses the helpers in sketchfab_hands.py.
"""
import argparse, io, json, math, os, shutil, sys, time

import sketchfab_hands as sf

PH = "https://api.polyhaven.com"
MAXMB = 60


def candidates(want, token):
    found = sf.search(want["queries"], 24, token)
    out = []
    for c in found:
        if c["license"] not in ("cc0", "by"):
            continue
        text = (c["name"] + " " + " ".join(c["tags"])).lower()
        if not any(w in c["name"].lower() for w in want["must"]):
            continue
        if any(w in c["name"].lower() for w in want.get("exclude", [])):
            continue
        faces = c["faces"] or 0
        if not 1500 <= faces <= 600000:
            continue
        s = math.log10(1 + c["likes"]) * 2 + min(faces, 150000) / 60000
        if any(w in text for w in ("lowpoly", "low poly", "low-poly", "toy", "cartoon", "lego", "voxel")):
            s -= 3
        out.append((s, c))
    return [c for _, c in sorted(out, key=lambda x: -x[0])]


def fetch_models(wants, token, out, manifest, shots):
    for want in wants:
        key, got = want["key"], 0
        root = f"{out}/{key}"
        for c in candidates(want, token):
            if got >= want.get("top", 3):
                break
            done, skipped = sf.download([c["uid"]], token, root, MAXMB)
            print(*done, *skipped, sep="\n")
            if not done:
                continue
            got += 1
            manifest.append({"key": key, "uid": c["uid"], "name": c["name"], "author": c["author"], "license": c["license"],
                             "faces": c["faces"], "url": c["url"], "zip": f"{key}.zip"})
            try:
                shots.append((f"{key}: {c['uid'][:8]} {c['name'][:28]}", sf.get(c["thumb"], raw=True, maxmb=3)))
            except Exception as exc:
                print(f"no preview: {exc}", file=sys.stderr)
        print(f"== {key}: {got} downloaded")
        if got:
            shutil.make_archive(f"{out}/{key}", "zip", root)
        shutil.rmtree(root, ignore_errors=True)


def fetch_skies(cfg, out, manifest, shots):
    assets = sf.get(f"{PH}/assets?t=hdris")
    words = cfg["words"]

    def hits(item):
        aid, a = item
        text = " ".join([aid, a.get("name", "")] + a.get("tags", []) + a.get("categories", [])).lower()
        return sum(w in text for w in words)

    ranked = sorted((i for i in assets.items() if hits(i)), key=lambda i: (-hits(i), -i[1].get("download_count", 0)))
    res = cfg.get("resolution", "2k")
    root = f"{out}/skies"
    os.makedirs(root, exist_ok=True)
    got = 0
    for aid, a in ranked:
        if got >= cfg.get("top", 4):
            break
        try:
            files = sf.get(f"{PH}/files/{aid}")
            data = sf.get(files["hdri"][res]["hdr"]["url"], raw=True, maxmb=MAXMB)
            open(f"{root}/{aid}_{res}.hdr", "wb").write(data)
            got += 1
            manifest.append({"key": "skies", "uid": aid, "name": a.get("name"), "author": ", ".join(a.get("authors", {})),
                             "license": "cc0", "url": f"https://polyhaven.com/a/{aid}", "zip": "skies.zip"})
            shots.append((f"sky: {aid[:34]}", sf.get(f"https://cdn.polyhaven.com/asset_img/thumbs/{aid}.png?width=400", raw=True, maxmb=3)))
        except Exception as exc:
            print(f"sky {aid} failed: {exc}", file=sys.stderr)
    print(f"== skies: {got} downloaded")
    if got:
        shutil.make_archive(f"{out}/skies", "zip", root)
    shutil.rmtree(root, ignore_errors=True)


def sheet(shots, path, cols=4, w=400, h=250):
    from PIL import Image, ImageDraw
    if not shots:
        return
    img = Image.new("RGB", (cols * w, math.ceil(len(shots) / cols) * h), "#22242a")
    draw = ImageDraw.Draw(img)
    for i, (label, data) in enumerate(shots):
        x, y = (i % cols) * w, (i // cols) * h
        try:
            pic = Image.open(io.BytesIO(data)).convert("RGB")
            pic.thumbnail((w, h - 22))
            img.paste(pic, (x, y))
        except Exception:
            pass
        draw.text((x + 6, y + h - 17), label.encode("ascii", "replace").decode(), fill="white")
    img.save(path, quality=85)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wants", default="pipeline/landing_wants.json")
    ap.add_argument("--only", default="", help="keys separated by spaces (blank = all)")
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    wants = json.load(open(a.wants))
    only = a.only.split()
    os.makedirs(a.out, exist_ok=True)
    manifest, shots = [], []
    token = sf.clean_token(os.environ.get("SKETCHFAB_TOKEN"))
    print(sf.check_token(token))
    models = [w for w in wants.get("sketchfab", []) if not only or w["key"] in only]
    if models and token:
        fetch_models(models, token, a.out, manifest, shots)
    if wants.get("polyhaven_hdris") and (not only or "skies" in only):
        fetch_skies(wants["polyhaven_hdris"], a.out, manifest, shots)
    json.dump(manifest, open(f"{a.out}/manifest.json", "w"), indent=1)
    with open(f"{a.out}/CREDITS.md", "w") as f:
        f.write("# Credits\n\n" + "".join(f"- \"{m['name']}\" by {m['author']} ({m['url']}), {m['license'].upper()}\n" for m in manifest))
    sheet(shots, f"{a.out}/sheet.jpg")
    return 0 if manifest else 1


if __name__ == "__main__":
    sys.exit(main())
