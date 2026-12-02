"""Asset collections that live in a git repository (Rocketbox avatars, CC0 kits, ...).

Uses a blobless sparse clone and checks out one item at a time, so even a multi-GB repo never
has to sit on the runner's disk in full. Git LFS files are fetched by git's normal smudge filter.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

LICENSE_NAMES = ("license", "licence", "copying", "notice", "attribution")


def _git(*args: str, cwd: Path | None = None) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    res = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env)
    if res.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])} failed: {res.stderr.strip()[:300]}")
    return res.stdout


def list_dirs(clone: Path, path: str, depth: int) -> list[str]:
    """Directories `depth` levels below `path` (depth 0 = the path itself), read from the tree objects."""
    level = [path.strip("/")]
    for _ in range(depth):
        nxt: list[str] = []
        for p in level:
            out = _git("ls-tree", "-d", "--name-only", "HEAD", f"{p}/", cwd=clone)
            nxt += [line.strip() for line in out.splitlines() if line.strip()]
        level = nxt
    return level


def run(ctx):
    p = ctx.params
    repo = p["repo"]
    clone = ctx.workdir / "clone"
    _git("clone", "--depth", "1", "--filter=blob:none", "--sparse", f"https://github.com/{repo}.git", str(clone))
    commit = _git("rev-parse", "HEAD", cwd=clone).strip()
    legal = [f for f in sorted(os.listdir(clone))
             if (clone / f).is_file() and f.lower().startswith(LICENSE_NAMES)]
    depth = int(p.get("item_depth", 1))
    targets = [d for path in p["paths"] for d in list_dirs(clone, path, depth)]
    if not targets:
        ctx.fail(repo, f"no directories found under {p['paths']} at depth {depth}")
        return
    cap = ctx.cap()
    for taken, target in enumerate(targets):
        if cap is not None and taken >= cap:
            break
        item_id = f"{repo.split('/')[1]}/{target}"
        if ctx.have(item_id):
            continue
        with ctx.item(item_id, title=target, author=p.get("author", repo.split("/")[0]), license=ctx.src["license"],
                      url=f"https://github.com/{repo}/tree/{commit}/{target}", commit=commit) as it:
            if ctx.dry_run:
                it.planned.append({"url": f"git:{repo}/{target}", "rel": target, "size": None, "unzip": False})
                continue
            _git("sparse-checkout", "set", target, cwd=clone)
            root = clone / target
            if not root.is_dir():
                raise ValueError("path missing after checkout")
            for f in sorted(root.rglob("*")):
                if f.is_file() and ".git" not in f.relative_to(root).parts:
                    it.add_file(f, str(f.relative_to(root)))
            for name in legal:
                it.add_file(clone / name, f"_upstream/{name}")
