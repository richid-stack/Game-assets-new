"""Tool binaries from GitHub releases (Godot, Terrain3D, Phantom Camera, ...).

The licence comes from the GitHub API (SPDX id), not from sources.yml, so a repo that changes
licence is caught by the policy check instead of slipping through.
"""
from __future__ import annotations

import os
import re

API = "https://api.github.com"


def _headers() -> dict:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    h = {"Accept": "application/vnd.github+json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def pick_release(releases: list[dict], tag_regex: str | None, prerelease: bool) -> dict | None:
    for rel in releases:
        if rel.get("draft"):
            continue
        if rel.get("prerelease") and not prerelease:
            continue
        if tag_regex and not re.search(tag_regex, rel.get("tag_name", "")):
            continue
        return rel
    return None


def run(ctx):
    from ..core import Skip
    for spec in ctx.params.get("repos", []):
        repo = spec["repo"]
        name = repo.split("/")[1]
        h = _headers()
        meta = ctx.http.get_json(f"{API}/repos/{repo}", headers=h)
        spdx = (meta.get("license") or {}).get("spdx_id") or "unknown"
        releases = ctx.http.get_json(f"{API}/repos/{repo}/releases", params={"per_page": 30}, headers=h)
        rel = pick_release(releases, spec.get("tag_regex"), bool(spec.get("prerelease")))
        if not rel:
            ctx.fail(repo, "no matching release found")
            continue
        item_id = f"{name}@{rel['tag_name']}"
        if ctx.have(item_id):
            continue
        with ctx.item(item_id, title=f"{repo} {rel['tag_name']}", author=repo.split("/")[0],
                      url=rel.get("html_url"), license=spdx) as it:
            if not ctx.license_ok(spdx):
                raise Skip(f"licence {spdx!r} not allowed by policy")
            patterns = [re.compile(p) for p in spec.get("asset_regex", [])]
            chosen = [a for a in rel.get("assets", []) if any(p.search(a["name"]) for p in patterns)]
            for asset in chosen:
                it.fetch(asset["browser_download_url"], asset["name"], size=asset.get("size"))
            if (spec.get("source_zip") or (not chosen and spec.get("source_zip_fallback"))) and rel.get("zipball_url"):
                it.fetch(rel["zipball_url"], f"{name}-{rel['tag_name']}-source.zip")
