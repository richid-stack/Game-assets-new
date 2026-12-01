"""Sketchfab downloadable models via the Data/Download API. Needs SKETCHFAB_TOKEN (your account's API token).

Only models under licences you list (cc0 / by by default) are requested, each with an ATTRIBUTION.txt.
The Download API serves glTF/GLB (not FBX/OBJ), which is what Godot wants anyway.
"""
from __future__ import annotations

from ..core import HttpError, SetupError, normalize_license, slug

API = "https://api.sketchfab.com/v3"
PAGE = 24


def license_of(model: dict, requested: str) -> str:
    lic = model.get("license")
    if isinstance(lic, dict):
        lic = lic.get("slug") or lic.get("label") or lic.get("fullName")
    return normalize_license(lic or requested)


def _results(ctx, params, headers):
    data = ctx.http.get_json(f"{API}/search", params=params, headers=headers)
    while True:
        yield from data.get("results") or []
        nxt = data.get("next")
        if not nxt:
            return
        data = ctx.http.get_json(nxt, headers=headers)


def _search(ctx, search: dict, headers: dict) -> None:
    cap = ctx.cap(search)
    group = search.get("group") or slug(search["q"])
    for requested in search.get("licenses", ["cc0", "by"]):
        params = {"type": "models", "q": search["q"], "downloadable": "true", "license": requested,
                  "sort_by": search.get("sort_by", "-likeCount"), "count": PAGE}
        for key, name in (("min_faces", "min_face_count"), ("max_faces", "max_face_count")):
            if search.get(key):
                params[name] = search[key]
        if search.get("animated") is not None:
            params["animated"] = str(bool(search["animated"])).lower()
        taken = 0
        for model in _results(ctx, params, headers):
            if cap is not None and taken >= cap:
                break
            taken += 1
            uid = model["uid"]
            item_id = f"sf-{uid}"
            if ctx.have(item_id):
                continue
            lic = license_of(model, requested)
            author = (model.get("user") or {}).get("displayName") or (model.get("user") or {}).get("username") or ""
            url = model.get("viewerUrl") or f"https://sketchfab.com/3d-models/{uid}"
            name = model.get("name") or uid
            with ctx.item(item_id, group=group, title=name, author=author, license=lic, url=url,
                          faces=model.get("faceCount")) as it:
                if not ctx.license_ok(lic):
                    from ..core import Skip
                    raise Skip(f"licence {lic!r} not allowed")
                try:
                    dl = ctx.http.get_json(f"{API}/models/{uid}/download", headers=headers)
                except HttpError as exc:
                    if exc.status == 401:
                        raise SetupError("SKETCHFAB_TOKEN was rejected (401)") from exc
                    raise
                base = slug(name)[:60]
                if (dl.get("glb") or {}).get("url"):
                    it.fetch(dl["glb"]["url"], f"{base}.glb")
                elif (dl.get("gltf") or {}).get("url"):
                    it.fetch(dl["gltf"]["url"], f"{base}.gltf.zip", unzip=True)
                else:
                    raise ValueError(f"download response had no glb/gltf: {sorted(dl)}")
                it.add_text("ATTRIBUTION.txt",
                            f'"{name}" by {author or "unknown"} ({url}) is licensed under {lic}.\n')


def run(ctx):
    headers = {"Authorization": f"Token {ctx.require_env('SKETCHFAB_TOKEN')}"}
    for search in ctx.params.get("searches", []):
        _search(ctx, search, headers)
