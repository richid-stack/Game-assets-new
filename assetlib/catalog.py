"""Build CATALOG.md, CREDITS.md and catalog.json from the per-source manifests stored in the releases."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .core import FREE_LICENSES, NOTICE_LICENSES, _gh


def load_manifests(folder: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(folder).rglob("*.manifest.json"))]


def download_manifests(repo: str, categories: list[str], dest: Path) -> int:
    n = 0
    for cat in categories:
        out = Path(dest) / cat
        res = _gh("release", "download", f"assets-{cat}", "--repo", repo, "-p", "*.manifest.json",
                  "-D", str(out), "--clobber")
        if res.returncode == 0:
            n += len(list(out.glob("*.manifest.json")))
    return n


def _mb(n: int) -> str:
    return f"{n / 1024**2:,.0f} MB"


def render(manifests: list[dict], repo: str = "") -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    cats: dict[str, list[dict]] = {}
    for m in manifests:
        cats.setdefault(m["category"], []).append(m)

    lines = ["# Asset library catalog", "", f"Generated {stamp}.", ""]
    if repo:
        lines += [f"Each category lives in the release `assets-<category>` of `{repo}`. "
                  "Placeholder = stylised / low-fidelity, not final art.", ""]
    total_items = total_bytes = 0
    for cat in sorted(cats):
        lines += [f"## {cat}", "", "| Source | Items | Size | Licence | Placeholder |", "|---|---:|---:|---|---|"]
        for m in sorted(cats[cat], key=lambda x: x["source"]):
            items = len(m.get("items", {}))
            size = sum(p["size"] for p in m.get("parts", []))
            total_items += items
            total_bytes += size
            lic = m.get("license", "?")
            if lic == "per-item":
                lic = ", ".join(sorted({i.get("license", "?") for i in m["items"].values()})) or "per-item"
            lines.append(f"| {m['source']} | {items} | {_mb(size)} | {lic} | {'yes' if m.get('placeholder') else 'no'} |")
        lines.append("")
    lines += [f"**Total: {total_items} items, {_mb(total_bytes)}**", ""]

    credits = ["# Credits and licence notices", "",
               "Items under CC-BY / MIT / Apache / BSD must be credited in the shipped game. "
               "CC0 / public-domain items need nothing (credit lines are listed anyway where the source asks).", ""]
    credit_lines = sorted({m["credit"] for m in manifests if m.get("credit")})
    for c in credit_lines:
        credits.append(f"- {c}")
    if credit_lines:
        credits.append("")
    for m in sorted(manifests, key=lambda x: x["source"]):
        need = [(k, v) for k, v in sorted(m.get("items", {}).items()) if v.get("license") in NOTICE_LICENSES]
        if not need:
            continue
        credits += [f"## {m['source']}", ""]
        for key, v in need:
            credits.append(f"- {v.get('title', key)} — {v.get('author') or 'unknown author'} — "
                           f"{v['license']} — {v.get('url', '')}")
        credits.append("")
    unknown = [(m["source"], k, v.get("license")) for m in manifests for k, v in m.get("items", {}).items()
               if v.get("license") not in NOTICE_LICENSES | FREE_LICENSES]
    if unknown:
        credits += ["## Needs manual licence review", ""]
        credits += [f"- {s}/{k}: {lic}" for s, k, lic in unknown]
        credits.append("")

    return {"catalog_md": "\n".join(lines), "credits_md": "\n".join(credits),
            "json": json.dumps({"generated": stamp, "sources": manifests}, indent=1, sort_keys=True)}
