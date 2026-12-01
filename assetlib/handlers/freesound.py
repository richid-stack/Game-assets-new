"""Freesound sound effects. Needs FREESOUND_API_KEY.

Originals need OAuth2 (a browser login), so this fetches the high-quality OGG preview (~192 kbps)
that any API key can download. For lossless WAVs of specific sounds, download them manually.
"""
from __future__ import annotations

from ..core import Skip, normalize_license, slug

API = "https://freesound.org/apiv2"
LICENSE_FILTER = {"cc0": '"Creative Commons 0"', "by": '"Attribution"'}
FIELDS = "id,name,license,username,previews,duration,url"


def build_filter(search: dict) -> str:
    lics = " OR ".join(LICENSE_FILTER[x] for x in search.get("licenses", ["cc0", "by"]))
    parts = [f"license:({lics})"]
    lo, hi = search.get("min_duration", 0.1), search.get("max_duration", 30)
    parts.append(f"duration:[{lo} TO {hi}]")
    if search.get("filter"):
        parts.append(search["filter"])
    return " ".join(parts)


def _pages(ctx, params, headers):
    try:
        data = ctx.http.get_json(f"{API}/search/", params=params, headers=headers)
    except Exception:
        data = ctx.http.get_json(f"{API}/search/text/", params=params, headers=headers)  # older route
    while True:
        yield from data.get("results") or []
        if not data.get("next"):
            return
        data = ctx.http.get_json(data["next"], headers=headers)


def run(ctx):
    headers = {"Authorization": f"Token {ctx.require_env('FREESOUND_API_KEY')}"}
    for search in ctx.params.get("searches", []):
        cap = ctx.cap(search)
        group = search.get("group") or slug(search["query"])
        params = {"query": search["query"], "filter": build_filter(search), "sort": "downloads_desc",
                  "fields": FIELDS, "page_size": min(int(cap or 50), 150) if cap else 100}
        taken = 0
        for snd in _pages(ctx, params, headers):
            if cap is not None and taken >= cap:
                break
            taken += 1
            item_id = f"fs-{snd['id']}"
            if ctx.have(item_id):
                continue
            lic = normalize_license(snd.get("license"))
            with ctx.item(item_id, group=group, flat=True, title=snd.get("name", item_id), author=snd.get("username", ""),
                          license=lic, url=snd.get("url") or f"https://freesound.org/s/{snd['id']}/") as it:
                if not ctx.license_ok(lic):
                    raise Skip(f"licence {lic!r} not allowed")
                link = (snd.get("previews") or {}).get("preview-hq-ogg")
                if not link:
                    raise ValueError("no preview-hq-ogg link")
                it.fetch(link, f"{snd['id']}_{slug(snd.get('name', 'sound'))[:50]}.ogg")
