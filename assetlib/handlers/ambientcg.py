"""ambientCG (CC0) through the v2 JSON API (v3 exists, v2 keeps working and is documented)."""
from __future__ import annotations

import re

API = "https://ambientcg.com/api/v2/full_json"
PAGE = 100


def _downloads(asset: dict):
    for folder in (asset.get("downloadFolders") or {}).values():
        for category in (folder.get("downloadFiletypeCategories") or {}).values():
            yield from category.get("downloads") or []


def _attr(dl: dict) -> str:
    if dl.get("attribute"):
        return str(dl["attribute"]).upper()
    m = re.search(r"_([0-9]+K-[A-Z0-9-]+)\.", dl.get("fileName", ""), re.I)
    return m.group(1).upper() if m else ""


def _link(dl: dict) -> str | None:
    return dl.get("downloadLink") or dl.get("rawLink") or dl.get("fullDownloadPath")


def _search(ctx, search: dict) -> None:
    wanted = [a.upper() for a in search.get("attributes", ["2K-JPG", "1K-JPG"])]
    cap = ctx.cap(search)
    params = {"type": search.get("type", "Material"), "sort": search.get("sort", "Popular"),
              "include": "downloadData", "limit": PAGE, "offset": 0}
    if search.get("q"):
        params["q"] = search["q"]
    taken = 0
    while True:
        data = ctx.http.get_json(API, params=params)
        found = data.get("foundAssets") or []
        for asset in found:
            if cap is not None and taken >= cap:
                return
            taken += 1
            aid = asset["assetId"]
            if ctx.have(aid):
                continue
            with ctx.item(aid, title=aid, author="ambientCG", license="cc0", url=f"https://ambientcg.com/view?id={aid}",
                          kind=params["type"]) as it:
                zips = [d for d in _downloads(asset) if str(d.get("fileName", "")).lower().endswith(".zip") and _link(d)]
                chosen = next((d for w in wanted for d in zips if _attr(d) == w), None)
                if not chosen:
                    raise ValueError(f"no download with attribute {wanted}; available: {sorted({_attr(d) for d in zips})}")
                it.fetch(_link(chosen), chosen["fileName"], size=chosen.get("size"), unzip=search.get("unzip", True))
        params["offset"] += PAGE
        if len(found) < PAGE or params["offset"] >= int(data.get("numberOfResults") or 0):
            return


def run(ctx):
    for search in ctx.params.get("searches", []):
        _search(ctx, search)
