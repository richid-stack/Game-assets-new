"""Command line: list / fetch / fetch-url / add / pull / catalog."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

from . import __version__, catalog as catalog_mod
from .core import (Context, Http, Policy, Release, SetupError, _annotate, _gh, normalize_license,
                   repo_is_private, safe_extract)
from .handlers import get_handler

ROOT = Path(__file__).resolve().parent.parent
CATEGORIES = ["characters", "clothing", "animation", "weapons", "vehicles", "buildings",
              "environments", "materials", "audio", "effects", "tools"]


# --------------------------------------------------------------------------- config


def load_config(path: Path | str) -> dict:
    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    ids = [s["id"] for s in cfg.get("sources", [])]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise SystemExit(f"duplicate source ids in sources.yml: {sorted(dupes)}")
    for s in cfg.get("sources", []):
        if s.get("category") not in CATEGORIES:
            raise SystemExit(f"source {s['id']}: category must be one of {CATEGORIES}")
    return cfg


def resolve_repo(arg: str | None) -> str:
    repo = arg or os.environ.get("GITHUB_REPOSITORY") or ""
    if not repo and shutil.which("gh"):
        res = _gh("repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner")
        repo = res.stdout.strip() if res.returncode == 0 else ""
    return repo


def make_policy(cfg: dict, repo: str) -> Policy:
    pol = cfg.get("policy") or {}
    part = int(pol.get("part_size_mb", 1500))
    if not 50 <= part <= 1900:
        raise SystemExit("policy.part_size_mb must be between 50 and 1900 (GitHub's limit is 2 GiB per file)")
    ua = f"game-asset-library/{__version__}" + (f" (+https://github.com/{repo})" if repo else "")
    return Policy(allowed_licenses={normalize_license(x) for x in pol.get("allowed_licenses", ["cc0"])},
                  part_size_mb=part, default_delay_s=float(pol.get("delay_s", 0.5)), user_agent=ua)


def _csv(value: str | None) -> set[str]:
    return {x.strip() for x in (value or "").split(",") if x.strip()}


def select(cfg: dict, only: str | None = None, categories: str | None = None, available_only: bool = False) -> list[dict]:
    wanted, cats = _csv(only), _csv(categories)
    known = {s["id"] for s in cfg["sources"]}
    if wanted - known:
        raise SystemExit(f"unknown source id(s): {sorted(wanted - known)}")
    if cats - set(CATEGORIES):
        raise SystemExit(f"unknown categories: {sorted(cats - set(CATEGORIES))}")
    out = []
    for s in cfg["sources"]:
        if wanted and s["id"] not in wanted:
            continue
        if cats and s["category"] not in cats:
            continue
        if s.get("disabled") and not wanted:
            continue
        missing = [e for e in s.get("requires_env", []) if not os.environ.get(e)]
        if available_only and missing:
            print(f"notice: skipping {s['id']} (secret {', '.join(missing)} not set)", file=sys.stderr)
            continue
        out.append(s)
    return out


# --------------------------------------------------------------------------- running one source


def run_source(src: dict, policy: Policy, repo: str, *, dry_run=False, full=False, refresh=False,
               work: Path, dry_dir: Path) -> int:
    """0 = ok, 1 = some items failed, 2 = source could not run."""
    sid = src["id"]
    grouped = bool(os.environ.get("GITHUB_ACTIONS"))
    if grouped:
        print(f"::group::{sid}", flush=True)
    workdir = Path(work) / sid
    ctx = None
    try:
        lic = src["license"]
        if lic != "per-item" and normalize_license(lic) not in policy.allowed_licenses:
            _annotate("error", f"{sid}: licence {lic!r} is not in policy.allowed_licenses (sources.yml)")
            return 2
        missing = [e for e in src.get("requires_env", []) if not os.environ.get(e)]
        if missing:
            _annotate("error", f"{sid}: missing secret(s) {', '.join(missing)}")
            return 2
        have_gh = shutil.which("gh") is not None
        if not dry_run:
            if not (repo and have_gh):
                _annotate("error", f"{sid}: a real run needs the gh CLI and --repo/GITHUB_REPOSITORY")
                return 2
            if src.get("private_only") and not repo_is_private(repo) and not os.environ.get("ASSETLIB_ALLOW_PUBLIC"):
                _annotate("error", f"{sid}: this source must only be stored in a PRIVATE repository "
                                   f"({repo} is public). Make the repo private or set ASSETLIB_ALLOW_PUBLIC=1.")
                return 2
        release = Release(repo, src["category"]) if (repo and have_gh) else None
        if release and not dry_run:
            release.ensure()
        shutil.rmtree(workdir, ignore_errors=True)
        http = Http(policy.user_agent, delay=float(src.get("delay", policy.default_delay_s)))
        ctx = Context(src, policy, http, workdir, release=release, dry_run=dry_run, full=full,
                      refresh=refresh, out_dir=dry_dir)
        get_handler(src["type"])(ctx)
        ctx.finish()
        return 1 if ctx.failures else 0
    except SetupError as exc:
        _annotate("error", f"{sid}: {exc}")
        _salvage(ctx)
        return 2
    except Exception as exc:  # noqa: BLE001 - report, keep other sources going
        _annotate("error", f"{sid}: {type(exc).__name__}: {exc}")
        _salvage(ctx)
        return 2
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        if grouped:
            print("::endgroup::", flush=True)


def _salvage(ctx) -> None:
    """Upload whatever was already downloaded so a crash doesn't throw the progress away."""
    if ctx is not None and not ctx.dry_run:
        try:
            ctx.flush()
        except Exception as exc:  # noqa: BLE001
            _annotate("warning", f"{ctx.id}: could not save partial progress: {exc}")


# --------------------------------------------------------------------------- commands


def cmd_list(args) -> int:
    cfg = load_config(args.sources)
    chosen = select(cfg, args.only, args.category, args.available_only)
    if args.format == "github-matrix":
        print("matrix=" + json.dumps({"include": [{"source": s["id"]} for s in chosen]}))
        print(f"count={len(chosen)}")
    elif args.format == "json":
        print(json.dumps([{k: s[k] for k in ("id", "category", "type", "license")} for s in chosen], indent=1))
    else:
        for s in chosen:
            flags = " ".join(f for f in (("placeholder" if s.get("placeholder") else ""),
                                         ("private-only" if s.get("private_only") else ""),
                                         ("needs " + ",".join(s["requires_env"]) if s.get("requires_env") else "")) if f)
            print(f"{s['category']:<13}{s['id']:<30}{s['type']:<15}{s['license']:<10}{flags}")
    return 0


def cmd_fetch(args) -> int:
    cfg = load_config(args.sources)
    repo = resolve_repo(args.repo)
    policy = make_policy(cfg, repo)
    code = 0
    for src in select(cfg, args.only, args.category):
        code = max(code, run_source(src, policy, repo, dry_run=args.dry_run, full=args.full, refresh=args.refresh,
                                    work=Path(args.work), dry_dir=Path(args.dry_run_dir)))
    return code


def _adhoc(args, src: dict) -> int:
    cfg = load_config(args.sources)
    repo = resolve_repo(args.repo)
    policy = make_policy(cfg, repo)
    if args.accept_license:
        policy.allowed_licenses.add(normalize_license(args.license))
    src["license"] = args.license
    return run_source(src, policy, repo, dry_run=args.dry_run, full=True, refresh=args.refresh,
                      work=Path(args.work), dry_dir=Path(args.dry_run_dir))


def _adhoc_base(args) -> dict:
    return {"id": args.id, "category": args.category, "private_only": True,
            "params": {"title": args.title, "author": args.author, "source_url": args.source_url,
                       "unzip": args.unzip}}


def cmd_fetch_url(args) -> int:
    urls = [u for u in re.split(r"[\s,]+", args.urls or "") if u]
    bad = [u for u in urls if not u.startswith("https://")]
    if bad or not urls:
        raise SystemExit(f"need one or more https:// URLs (got {bad or 'none'})")
    src = {**_adhoc_base(args), "type": "url_list"}
    src["params"]["urls"] = urls
    return _adhoc(args, src)


def cmd_add(args) -> int:
    src = {**_adhoc_base(args), "type": "local_files"}
    src["params"]["paths"] = [str(Path(p).resolve()) for p in args.paths]
    return _adhoc(args, src)


def cmd_pull(args) -> int:
    repo = resolve_repo(args.repo)
    cats = sorted(_csv(args.category)) or CATEGORIES
    dest = Path(args.dest)
    got = 0
    for cat in cats:
        zdir = dest / "_zips" / cat
        res = _gh("release", "download", f"assets-{cat}", "--repo", repo, "-p", "*.zip", "-D", str(zdir), "--clobber")
        if res.returncode != 0:
            print(f"{cat}: nothing to pull ({res.stderr.strip()[:120]})")
            continue
        for z in sorted(zdir.glob("*.zip")):
            safe_extract(z, dest)
            got += 1
        if not args.keep_zips:
            shutil.rmtree(zdir, ignore_errors=True)
        print(f"{cat}: extracted into {dest / cat}")
    return 0 if got else 1


def cmd_catalog(args) -> int:
    repo = resolve_repo(args.repo)
    with tempfile.TemporaryDirectory() as tmp:
        found = catalog_mod.download_manifests(repo, CATEGORIES, Path(tmp))
        out = catalog_mod.render(catalog_mod.load_manifests(Path(tmp)), repo)
    if not found:
        print("no manifests found yet; run a fetch first")
        return 1
    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    files = {"CATALOG.md": out["catalog_md"], "CREDITS.md": out["credits_md"], "catalog.json": out["json"]}
    for name, text in files.items():
        (outdir / name).write_text(text, encoding="utf-8")
    if args.upload:
        tag = "assets-index"
        if _gh("release", "view", tag, "--repo", repo).returncode != 0:
            _gh("release", "create", tag, "--repo", repo, "--latest=false", "--title", "Asset index",
                "--notes", "CATALOG.md, CREDITS.md and catalog.json for the whole library.")
        res = _gh("release", "upload", tag, *(str(outdir / n) for n in files), "--clobber", "--repo", repo)
        if res.returncode != 0:
            raise SystemExit(f"upload failed: {res.stderr.strip()[:300]}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(out["catalog_md"] + "\n")
    print(f"wrote {', '.join(files)} to {outdir}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fetch_assets", description=__doc__)
    p.add_argument("--sources", default=str(ROOT / "sources.yml"))
    p.add_argument("--repo", help="owner/name (default: $GITHUB_REPOSITORY or the current gh repo)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("list", help="show / select sources")
    s.add_argument("--only"), s.add_argument("--category")
    s.add_argument("--available-only", action="store_true", help="drop sources whose secrets are missing")
    s.add_argument("--format", choices=["text", "json", "github-matrix"], default="text")
    s.set_defaults(fn=cmd_list)

    def common(sp):
        sp.add_argument("--dry-run", action="store_true", help="list what would be downloaded; store nothing")
        sp.add_argument("--refresh", action="store_true", help="re-download items already stored")
        sp.add_argument("--work", default="work"), sp.add_argument("--dry-run-dir", default="dry-run")

    s = sub.add_parser("fetch", help="download sources into releases")
    s.add_argument("--only"), s.add_argument("--category")
    s.add_argument("--full", action="store_true", help="ignore max_items caps (can be very large)")
    common(s)
    s.set_defaults(fn=cmd_fetch)

    def adhoc(sp):
        sp.add_argument("--id", required=True), sp.add_argument("--category", required=True, choices=CATEGORIES)
        sp.add_argument("--license", required=True, help="licence name, e.g. cc0, cc-by, mit, or free text")
        sp.add_argument("--accept-license", action="store_true", help="store even if not in policy.allowed_licenses")
        sp.add_argument("--title", default=""), sp.add_argument("--author", default="")
        sp.add_argument("--source-url", default="")
        sp.add_argument("--unzip", action="store_true")
        common(sp)

    s = sub.add_parser("fetch-url", help="download direct https URLs into one item")
    adhoc(s)
    s.add_argument("--urls", required=True, help="space/comma separated https URLs")
    s.set_defaults(fn=cmd_fetch_url)

    s = sub.add_parser("add", help="upload local files/folders (e.g. things you had to download by hand)")
    adhoc(s)
    s.add_argument("paths", nargs="+")
    s.set_defaults(fn=cmd_add)

    s = sub.add_parser("pull", help="download + extract the library from the releases onto this machine")
    s.add_argument("--category"), s.add_argument("--dest", default="library")
    s.add_argument("--keep-zips", action="store_true")
    s.set_defaults(fn=cmd_pull)

    s = sub.add_parser("catalog", help="rebuild CATALOG.md / CREDITS.md from the manifests")
    s.add_argument("--out", default="catalog-out"), s.add_argument("--upload", action="store_true")
    s.set_defaults(fn=cmd_catalog)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
