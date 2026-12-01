"""Kenney (CC0) packs. Kenney has no API, so the zip link is read off each pack's page (robots.txt honoured)."""
from __future__ import annotations

import re
from urllib.parse import urljoin

BASE = "https://kenney.nl/assets/"
ZIP_HREF = re.compile(r"""href=["']([^"']+\.zip)["']""", re.I)


def find_zip(html: str, page_url: str, slug_: str) -> str | None:
    links = [urljoin(page_url, h) for h in ZIP_HREF.findall(html)]
    links = [u for u in links if "kenney.nl" in u]
    for u in links:
        if slug_ in u.lower():
            return u
    return links[0] if links else None


def run(ctx):
    for pack in ctx.params.get("packs", []):
        if ctx.have(pack):
            continue
        page = BASE + pack
        with ctx.item(pack, title=f"Kenney {pack}", author="Kenney (kenney.nl)", license="cc0", url=page) as it:
            if not ctx.http.robots_allows(page):
                raise ValueError("robots.txt disallows fetching this page")
            html = ctx.http.get_text(page)
            link = find_zip(html, page, pack)
            if not link:
                raise ValueError("no .zip link on the pack page (site layout changed? add it via the fetch-url workflow)")
            it.fetch(link, f"kenney_{pack}.zip", unzip=ctx.params.get("unzip", True))
