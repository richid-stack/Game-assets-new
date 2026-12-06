"""Asset-pipeline manifest: one record per source image/video/model with its licence, plus a credits generator.

A manifest is a JSON list of items. Every item must carry enough to credit the author and to decide which repo may hold it:
  public  -> safe to publish in this (public) repo, credit line generated automatically
  private -> keep in the private repo only (share-alike, unknown, or non-redistributable)
  reject  -> do not use (non-commercial, no-derivatives, or no licence)
"""
import json, re, sys

REQUIRED = ["id", "kind", "source", "source_url", "licence", "author", "title", "category"]
KINDS = {"photo", "video", "model", "own"}
PUBLIC = {"cc0", "pdm", "cc-by", "pexels", "pixabay", "unsplash", "own"}
PRIVATE = {"cc-by-sa", "unknown"}
REJECT = {"cc-by-nc", "cc-by-nc-sa", "cc-by-nd", "cc-by-nc-nd", "all-rights-reserved"}

def norm_licence(s):
    """Map free-text licence names (Wikimedia, Openverse, Flickr...) to our small vocabulary."""
    t = (s or "").strip().lower().replace("_", "-").replace(" ", "-")
    t = re.sub(r"-?[0-9]\.[0-9](-[a-z]+)?$", "", t)  # drop version and jurisdiction suffix
    t = t.replace("creative-commons-", "cc-")
    if t in ("cc0", "cc-zero", "cc0-1.0", "public-domain-dedication", "cc0-public-domain-dedication"):
        return "cc0"
    if t in ("pd", "pdm", "public-domain", "public-domain-mark", "pd-self", "pd-old", "pd-usgov"):
        return "pdm"
    if t in ("by", "cc-by"): return "cc-by"
    if t in ("by-sa", "cc-by-sa"): return "cc-by-sa"
    for k in ("by-nc-nd", "by-nc-sa", "by-nc", "by-nd"):
        if t in (k, "cc-" + k): return "cc-" + k
    if "nc" in t.split("-") and "by" in t.split("-"): return "cc-by-nc"
    if t.startswith("pexels"): return "pexels"
    if t.startswith("pixabay"): return "pixabay"
    if t.startswith("unsplash"): return "unsplash"
    if t in ("own", "own-work", "owner"): return "own"
    if t in ("arr", "all-rights-reserved", "copyright"): return "all-rights-reserved"
    return "unknown"

def bucket(licence):
    l = norm_licence(licence)
    if l in PUBLIC: return "public"
    if l in PRIVATE: return "private"
    return "reject"

def validate(item):
    errs = [f"missing {k}" for k in REQUIRED if not item.get(k)]
    if item.get("kind") not in KINDS: errs.append(f"kind must be one of {sorted(KINDS)}")
    return errs

def credit_line(item):
    l = norm_licence(item["licence"])
    if l in ("cc0", "pdm", "own"):
        return f"{item['title']} ({item['source']}, {l.upper()})"
    return f"\"{item['title']}\" by {item['author']} ({item['source']}), {l.upper()}: {item['source_url']}"

def credits_md(items, include=("public",)):
    rows = [i for i in items if bucket(i["licence"]) in include]
    rows.sort(key=lambda i: (i["category"], i["id"]))
    out = ["# Source credits", ""]
    cat = None
    for i in rows:
        if i["category"] != cat:
            cat = i["category"]; out += ["", f"## {cat}", ""]
        out.append(f"- {credit_line(i)}")
    return "\n".join(out) + "\n"

def load(path):
    return json.load(open(path))

def check(items):
    problems, seen = [], set()
    for n, it in enumerate(items):
        for e in validate(it): problems.append(f"item {n} ({it.get('id')}): {e}")
        if it.get("id") in seen: problems.append(f"item {n}: duplicate id {it['id']}")
        seen.add(it.get("id"))
    return problems

if __name__ == "__main__":
    items = load(sys.argv[1])
    p = check(items)
    if p:
        print("\n".join(p)); sys.exit(1)
    counts = {}
    for i in items: counts[bucket(i["licence"])] = counts.get(bucket(i["licence"]), 0) + 1
    print(len(items), "items", counts)
    if len(sys.argv) > 2: open(sys.argv[2], "w").write(credits_md(items))
