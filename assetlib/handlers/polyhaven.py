"""Poly Haven (CC0) via its public API: HDRIs, PBR textures and models.

API terms (https://polyhaven.com/our-api): free for non-commercial use, commercial use of the *API*
needs a licence/sponsorship, and every request needs a unique User-Agent. The assets themselves are CC0.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from ..core import Skip

API ="https://api.polyhaven.com"
TEXTURE_MAPS = ["Diffuse", "nor_gl", "Rough", "Displacement", "AO", "arm", "Metal"]


def _res_key(res: str) -> int:
    m = re.match(r"(\d+)k", res)
    return int(m.group(1)) if m else 0


def pick_res(available, want: str):
    """Largest resolution <= want, else the smallest one that exists."""
    ordered = sorted(available, key=_res_key)
    if not ordered:
        return None
    below = [r for r in ordered if _res_key(r) <= _res_key(want)]
    return below[-1] if below else ordered[0]


def _matches(meta: dict, terms: list[str]) -> bool:
    hay = " ".join([*(meta.get("categories") or []), *(meta.get("tags") or []), meta.get("name", "")]).lower()
    return any(t in hay for t in terms)


def _hdri(it, files, p, want):
    tree = files.get("hdri") or {}
    res = pick_res(tree, want)
    if not res:
        raise ValueError("no hdri files listed")
    for fmt in p.get("hdri_formats", ["hdr", "exr"]):
        entry = tree[res].get(fmt)
        if entry:
            it.fetch(entry["url"], f"{it.id}_{res}.{fmt}", size=entry.get("size"), md5=entry.get("md5"))
            return
    raise ValueError(f"none of {p.get('hdri_formats', ['hdr', 'exr'])} at {res}")


def _texture(it, files, p, want):
    got = 0
    for name in p.get("maps", TEXTURE_MAPS):
        tree = files.get(name)
        if not isinstance(tree, dict):
            continue
        res = pick_res(tree, want)
        formats = tree.get(res) or {}
        fmt = next((f for f in ("jpg", "png", "exr") if f in formats), None)
        if not fmt:
            continue
        entry = formats[fmt]
        it.fetch(entry["url"], f"{it.id}_{name}_{res}.{fmt}", size=entry.get("size"), md5=entry.get("md5"))
        got += 1
    if not got:
        raise ValueError("none of the requested texture maps exist")


def _model(it, files, p, want):
    got = 0
    for fmt in p.get("formats", ["gltf"]):
        tree = files.get(fmt)
        if not isinstance(tree, dict):
            continue
        res = pick_res(tree, want)
        main = (tree.get(res) or {}).get(fmt)
        if not main:
            continue
        it.fetch(main["url"], f"{fmt}/{urlparse(main['url']).path.rsplit('/', 1)[-1]}",
                 size=main.get("size"), md5=main.get("md5"))
        for rel, dep in (main.get("include") or {}).items():
            it.fetch(dep["url"], f"{fmt}/{rel}", size=dep.get("size"), md5=dep.get("md5"))
        got += 1
    if not got:
        # Not every Poly Haven model ships in every format; that is a skip, not a failure of the source.
        raise Skip(f"none of the formats {p.get('formats', ['gltf'])} exist")


def run(ctx):
    p = ctx.params
    kind = p["asset_type"]  # hdris | textures | models
    want = p.get("resolution", "2k")
    terms = [t.lower() for t in p.get("match", [])]
    builder = {"hdris": _hdri, "textures": _texture, "models": _model}[kind]
    listing = ctx.http.get_json(f"{API}/assets", params={"t": kind})
    ids = sorted(listing, key=lambda i: (-(listing[i].get("download_count") or 0), i))
    cap, taken = ctx.cap(), 0
    for aid in ids:
        meta = listing[aid]
        if terms and not _matches(meta, terms):
            continue
        if cap is not None and taken >= cap:
            break
        taken += 1  # "top N matches" counts stored ones too, so reruns are idempotent
        if ctx.have(aid):
            continue
        authors = ", ".join((meta.get("authors") or {}).keys())
        with ctx.item(aid, title=meta.get("name", aid), author=authors, license="cc0", kind=kind,
                      url=f"https://polyhaven.com/a/{aid}") as it:
            files = ctx.http.get_json(f"{API}/files/{aid}")
            builder(it, files, p, want)
    if terms and taken == 0:
        ctx.warn(f"no {kind} matched {terms}; check the match terms against polyhaven.com categories/tags")
