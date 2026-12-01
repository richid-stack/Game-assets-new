"""MakeHuman community asset packs (zips for MPFB / MakeHuman). Most are CC0, some CC-BY.

The packs are listed on one index page and each pack has its own page with the mirror links. We keep
the original zips untouched (MPFB reads them as-is) and honour robots.txt: the site recently had to
block abusive bots, so keep the delay generous.
"""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

INDEX = "https://static.makehumancommunity.org/assets/assetpacks/"
SKIP = {"index", "faq", "release_20221122"}
HREF = re.compile(r"""href=["']([^"']+\.html)(?:#[^"']*)?["']""", re.I)
ZIP_HREF = re.compile(r"""href=["'](https?://[^"']*makehumancommunity\.org/[^"']+\.zip)["']""", re.I)


def pack_names(index_html: str) -> list[str]:
    names = []
    for href in HREF.findall(index_html):
        path = urlparse(urljoin(INDEX, href)).path
        m = re.fullmatch(r"/assets/assetpacks/([a-z0-9_]+)\.html", path)
        if m and m.group(1) not in SKIP and m.group(1) not in names:
            names.append(m.group(1))
    return names


def pack_license(zip_url: str, page_html: str) -> str:
    name = zip_url.rsplit("/", 1)[-1].lower()
    if "_ccby" in name or "_cc-by" in name:
        return "cc-by"
    if "_cc0" in name:
        return "cc0"
    has_by, has_zero = "cc-by" in page_html.lower(), "cc0" in page_html.lower()
    if has_by and not has_zero:
        return "cc-by"
    if has_zero and not has_by:
        return "cc0"
    return "unknown"


def run(ctx):
    include = re.compile(ctx.params.get("include", ".*"))
    exclude = re.compile(ctx.params["exclude"]) if ctx.params.get("exclude") else None
    if not ctx.http.robots_allows(INDEX):
        raise RuntimeError("robots.txt disallows the asset pack index")
    names = [n for n in pack_names(ctx.http.get_text(INDEX))
             if include.fullmatch(n) and not (exclude and exclude.fullmatch(n))]
    if not names:
        ctx.warn("no asset packs matched include/exclude; has the site layout changed?")
    cap = ctx.cap()
    for taken, name in enumerate(names):
        if cap is not None and taken >= cap:
            break
        if ctx.have(name):
            continue
        page = f"{INDEX}{name}.html"
        with ctx.item(name, title=f"MakeHuman asset pack {name}", author="MakeHuman community", url=page) as it:
            if not ctx.http.robots_allows(page):
                raise ValueError("robots.txt disallows this page")
            html = ctx.http.get_text(page)
            zips = ZIP_HREF.findall(html)
            if not zips:
                raise ValueError("no zip link found on the pack page")
            zips.sort(key=lambda u: (urlparse(u).netloc.startswith("files2"), u))  # primary mirror first
            link = zips[0]
            lic = pack_license(link, html)
            if not ctx.license_ok(lic):
                from ..core import Skip
                raise Skip(f"licence {lic!r} not allowed by policy")
            it.meta["license"] = lic
            it.fetch(link, link.rsplit("/", 1)[-1], unzip=ctx.params.get("unzip", False))
