"""Ad-hoc sources: a list of direct URLs (fetch-url workflow) or local files (`add` command)."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse, unquote


def run(ctx):
    item_id = ctx.params.get("item") or ctx.id
    if ctx.have(item_id):
        return
    entries = [u if isinstance(u, dict) else {"url": u} for u in ctx.params.get("urls", [])]
    with ctx.item(item_id, title=ctx.params.get("title") or item_id, author=ctx.params.get("author", ""),
                  license=ctx.src["license"], url=ctx.params.get("source_url", "")) as it:
        if not entries:
            raise ValueError("no URLs given")
        for e in entries:
            name = e.get("rel") or unquote(Path(urlparse(e["url"]).path).name) or "download.bin"
            it.fetch(e["url"], name, unzip=bool(e.get("unzip", ctx.params.get("unzip", False))))


def run_local(ctx):
    item_id = ctx.params.get("item") or ctx.id
    with ctx.item(item_id, title=ctx.params.get("title") or item_id, author=ctx.params.get("author", ""),
                  license=ctx.src["license"], url=ctx.params.get("source_url", "")) as it:
        count = 0
        for raw in ctx.params.get("paths", []):
            path = Path(raw)
            files = [f for f in sorted(path.rglob("*")) if f.is_file()] if path.is_dir() else [path]
            for f in files:
                rel = str(f.relative_to(path)) if path.is_dir() else f.name
                it.add_file(f, rel)
                count += 1
        if not count:
            raise ValueError("no files found")
