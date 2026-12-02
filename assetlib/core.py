"""Shared plumbing: licence policy, HTTP, staging, part packing and GitHub Releases upload.

How a run works
---------------
A *handler* (assetlib/handlers/*.py) walks one source and, for every asset, does::

    with ctx.item("brick_wall_001", license="cc0", title=..., author=..., url=...) as it:
        it.fetch(url, "brick_wall_001_diff_2k.jpg", md5=...)

The context stages the files, and once enough items have piled up it zips them into
``<source>.part-NNN.zip`` (kept under GitHub's 2 GiB release-asset limit), uploads the zip
plus an updated ``<source>.manifest.json`` to the category's release, and deletes the local
copies. That keeps disk use small and means an interrupted run keeps its progress: the next
run reads the manifest and skips everything already stored.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib import robotparser
from urllib.parse import urlparse

import requests

# GitHub release assets are capped at 2 GiB each; stay comfortably under.
GITHUB_ASSET_LIMIT = 1900 * 1024 * 1024
# Already-compressed formats are stored, everything else is deflated.
STORED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".ogg", ".mp3", ".zip", ".exr", ".glb", ".mp4", ".7z", ".gz"}


class SetupError(Exception):
    """Fatal problem for this source (missing secret, release access, bad git, ...)."""


class Skip(Exception):
    """Raised inside ctx.item() to skip an asset on purpose (e.g. licence not allowed)."""


class HttpError(Exception):
    def __init__(self, msg: str, status: int | None = None, retryable: bool = False, retry_after: float | None = None):
        super().__init__(msg)
        self.status = status
        self.retryable = retryable
        self.retry_after = retry_after


# --------------------------------------------------------------------------- licences

# Order matters: restrictive licences are tested before the permissive ones they contain.
_LICENSE_RULES = [
    (r"by-nc|non-?commercial|\bnc\b", "cc-by-nc"),
    (r"by-nd|no-?deriv", "cc-by-nd"),
    (r"by-sa|share-?alike", "cc-by-sa"),
    (r"sampling", "sampling-plus"),
    (r"publicdomain/zero|\bcc0\b|creative commons 0|cc-zero|\bzero\b", "cc0"),
    (r"public.?domain", "public-domain"),
    (r"\bmit\b", "mit"),
    (r"apache", "apache-2.0"),
    (r"\bbsd\b", "bsd"),
    (r"creativecommons\.org/licenses/by/|\bcc[- ]?by\b|^by$|attribution", "cc-by"),
]

# Licences where the user must credit the author / keep the notice.
NOTICE_LICENSES = {"cc-by", "mit", "apache-2.0", "bsd"}
# Licences that need nothing at all.
FREE_LICENSES = {"cc0", "public-domain"}


def normalize_license(raw: Any) -> str:
    """Map the many spellings (SPDX ids, URLs, Sketchfab slugs, ...) to one short name.

    Unknown strings come back lower-cased and unchanged, so they never match the allow-list.
    """
    s = str(raw or "").strip().lower()
    for pattern, name in _LICENSE_RULES:
        if re.search(pattern, s):
            return name
    return s or "unknown"


@dataclass
class Policy:
    allowed_licenses: set
    part_size_mb: int = 1500
    default_delay_s: float = 0.5
    user_agent: str = "game-asset-library/1.0"


# --------------------------------------------------------------------------- small helpers


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-") or "item"


def safe_rel(path: str) -> str:
    """Sanitise a relative path: no '..', no absolute roots, no characters Windows dislikes."""
    parts = []
    for part in str(path).replace("\\", "/").split("/"):
        part = re.sub(r"[^\w.\- +()\[\]]", "_", part.strip()).rstrip(". ")
        if part in ("", ".", ".."):
            continue
        parts.append(part[:120])
    return "/".join(parts) or "_"


def _safe_extract_7z(archive: Path, dest: Path, max_bytes: int) -> list[tuple[Path, str]]:
    """Extract a .7z into dest (via a scratch dir), sanitising every path and refusing absurd expansion."""
    import py7zr
    out: list[tuple[Path, str]] = []
    scratch = dest / f".extract-{archive.stem[:20]}"
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        with py7zr.SevenZipFile(archive) as z:
            if sum(f.uncompressed for f in z.list() if not f.is_directory) > max_bytes:
                raise ValueError(f"{archive.name} would expand beyond {max_bytes // 1024**3} GiB")
            z.extractall(path=scratch)
        for src in sorted(scratch.rglob("*")):
            if src.is_file() and not src.is_symlink():
                rel = safe_rel(str(src.relative_to(scratch)))
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), target)
                out.append((target, rel))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return out


def safe_extract(zip_path: Path, dest: Path, max_bytes: int = 8 * 1024**3) -> list[tuple[Path, str]]:
    """Extract a zip or 7z into dest, refusing path escapes and absurd expansion. Returns (path, rel) pairs."""
    if zip_path.suffix.lower() == ".7z":
        return _safe_extract_7z(zip_path, dest, max_bytes)
    out: list[tuple[Path, str]] = []
    with zipfile.ZipFile(zip_path) as z:
        if sum(i.file_size for i in z.infolist()) > max_bytes:
            raise ValueError(f"{zip_path.name} would expand beyond {max_bytes // 1024**3} GiB")
        for info in z.infolist():
            if info.is_dir():
                continue
            rel = safe_rel(info.filename)
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            out.append((target, rel))
    return out


def _annotate(level: str, msg: str) -> None:
    """Print a GitHub Actions annotation when running in Actions, a plain line otherwise."""
    if os.environ.get("GITHUB_ACTIONS"):
        msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print(f"::{level}::{msg}", flush=True)
    else:
        print(f"{level}: {msg}", flush=True)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- HTTP


def _retry_after(resp) -> float | None:
    try:
        return float(resp.headers.get("Retry-After", ""))
    except (TypeError, ValueError):
        return None


class Http:
    """requests wrapper: per-host throttle, retries with backoff, md5-checked streaming downloads."""

    def __init__(self, user_agent: str, delay: float = 0.5, retries: int = 4,
                 timeout: tuple = (20, 120), sleep: Callable[[float], None] = time.sleep):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = user_agent
        self.ua_token = user_agent.split("/")[0].split()[0]
        self.delay = delay
        self.retries = retries
        self.timeout = timeout
        self._sleep = sleep
        self._last: dict[str, float] = {}
        self._robots: dict[str, robotparser.RobotFileParser] = {}

    def _throttle(self, url: str) -> None:
        host = urlparse(url).netloc
        wait = self._last.get(host, 0.0) + self.delay - time.monotonic()
        if wait > 0:
            self._sleep(wait)
        self._last[host] = time.monotonic()

    def request(self, method: str, url: str, **kw):
        last: Exception | None = None
        for attempt in range(self.retries):
            self._throttle(url)
            try:
                resp = self.session.request(method, url, timeout=self.timeout, **kw)
            except requests.RequestException as exc:
                last = exc
                self._sleep(2 ** attempt * 2)
                continue
            if resp.status_code in (429, 500, 502, 503, 504):
                last = HttpError(f"{resp.status_code} from {url}", status=resp.status_code)
                wait = _retry_after(resp) or 2 ** attempt * 2
                resp.close()
                self._sleep(min(wait, 120))
                continue
            return resp
        raise HttpError(f"giving up on {url}: {last}", retryable=True)

    def get_json(self, url: str, params: dict | None = None, headers: dict | None = None):
        resp = self.request("GET", url, params=params, headers=headers)
        if resp.status_code >= 400:
            raise HttpError(f"{resp.status_code} for {url}", status=resp.status_code)
        return resp.json()

    def get_text(self, url: str, params: dict | None = None, headers: dict | None = None) -> str:
        resp = self.request("GET", url, params=params, headers=headers)
        if resp.status_code >= 400:
            raise HttpError(f"{resp.status_code} for {url}", status=resp.status_code)
        return resp.text

    def download(self, url: str, dest: Path, *, md5: str | None = None, headers: dict | None = None) -> int:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        last: Exception | None = None
        for attempt in range(self.retries):
            self._throttle(url)
            try:
                with self.session.get(url, stream=True, timeout=self.timeout, headers=headers) as resp:
                    if resp.status_code in (429, 500, 502, 503, 504):
                        raise HttpError(f"{resp.status_code} from {url}", status=resp.status_code,
                                        retryable=True, retry_after=_retry_after(resp))
                    if resp.status_code >= 400:
                        raise HttpError(f"{resp.status_code} for {url}", status=resp.status_code)
                    digest, written = hashlib.md5(), 0
                    with open(tmp, "wb") as fh:
                        for chunk in resp.iter_content(1 << 20):
                            fh.write(chunk)
                            digest.update(chunk)
                            written += len(chunk)
                    expected = resp.headers.get("Content-Length")
                    if expected and not resp.headers.get("Content-Encoding") and int(expected) != written:
                        raise HttpError(f"short read {written}/{expected} bytes from {url}", retryable=True)
                if md5 and digest.hexdigest().lower() != md5.lower():
                    raise HttpError(f"md5 mismatch for {url}", retryable=True)
                os.replace(tmp, dest)
                return written
            except HttpError as exc:
                last = exc
                tmp.unlink(missing_ok=True)
                if not exc.retryable:
                    raise
                self._sleep(min(exc.retry_after or 2 ** attempt * 2, 120))
            except (requests.RequestException, OSError) as exc:
                last = exc
                tmp.unlink(missing_ok=True)
                self._sleep(2 ** attempt * 2)
        raise HttpError(f"giving up on {url}: {last}", retryable=True)

    def robots_allows(self, url: str) -> bool:
        """Honour robots.txt for scraped (non-API) hosts. Unreachable robots.txt => be conservative."""
        parts = urlparse(url)
        base = f"{parts.scheme}://{parts.netloc}"
        rp = self._robots.get(base)
        if rp is None:
            rp = robotparser.RobotFileParser()
            try:
                resp = self.request("GET", base + "/robots.txt")
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                    rp.modified()
                elif 400 <= resp.status_code < 500:
                    rp.allow_all = True
                else:
                    rp.disallow_all = True
            except HttpError:
                rp.disallow_all = True
            self._robots[base] = rp
        return rp.can_fetch(self.ua_token, url)


# --------------------------------------------------------------------------- GitHub releases


def _gh(*args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["gh", *args], capture_output=True, text=True)
    except FileNotFoundError:
        return subprocess.CompletedProcess(["gh", *args], 127, "", "gh is not installed")


class Release:
    """One GitHub release per category (tag ``assets-<category>``) holding zips + manifests."""

    def __init__(self, repo: str, category: str):
        self.repo = repo
        self.category = category
        self.tag = f"assets-{category}"

    def ensure(self) -> None:
        if _gh("release", "view", self.tag, "--repo", self.repo).returncode == 0:
            return
        created = _gh("release", "create", self.tag, "--repo", self.repo, "--latest=false",
                      "--title", f"Assets: {self.category}",
                      "--notes", f"Zipped {self.category} assets. See CATALOG.md in the repo for the contents and licences.")
        if created.returncode != 0 and _gh("release", "view", self.tag, "--repo", self.repo).returncode != 0:
            raise SetupError(f"could not create release {self.tag}: {created.stderr.strip()[:400]}")

    def get_manifest(self, source_id: str) -> dict | None:
        name = f"{source_id}.manifest.json"
        with tempfile.TemporaryDirectory() as tmp:
            res = _gh("release", "download", self.tag, "--repo", self.repo, "-p", name, "-D", tmp, "--clobber")
            target = Path(tmp) / name
            if res.returncode == 0 and target.exists():
                return json.loads(target.read_text(encoding="utf-8"))
            err = res.stderr.lower()
            # "no assets match ..." : release has assets, none named like this one.
            # "no assets to download": release exists but is empty (what ensure() just created on a first run).
            # Either way there is no manifest yet, so start fresh instead of failing.
            if "not found" in err or "no assets" in err:
                return None
            raise SetupError(f"could not read {name} from {self.tag}: {res.stderr.strip()[:400]}")

    def upload(self, paths: list[Path]) -> None:
        res = None
        for attempt in range(3):
            res = _gh("release", "upload", self.tag, *map(str, paths), "--clobber", "--repo", self.repo)
            if res.returncode == 0:
                return
            time.sleep(5 * (attempt + 1))
        raise SetupError(f"upload to {self.tag} failed: {res.stderr.strip()[:400]}")


def repo_is_private(repo: str) -> bool:
    res = _gh("repo", "view", repo, "--json", "isPrivate", "-q", ".isPrivate")
    return res.returncode == 0 and res.stdout.strip() == "true"


# --------------------------------------------------------------------------- items + context


class Item:
    """One asset (a texture set, a model, an avatar...) being assembled. Created by ctx.item()."""

    def __init__(self, ctx: "Context", item_id: str, meta: dict, group: str | None = None, flat: bool = False):
        self.ctx = ctx
        self.id = item_id
        self.meta = dict(meta)
        self.group = group      # optional sub-folder inside the source (e.g. "guns")
        self.flat = flat        # True: files go straight into <group>/ with no per-item folder
        self.files: list[tuple[Path, str, bool]] = []  # (path, relpath in item, owned-by-stage)
        self.planned: list[dict] = []
        self.dir = ctx.stage / safe_rel(item_id)

    def fetch(self, url: str, rel: str, *, size: int | None = None, md5: str | None = None,
              headers: dict | None = None, unzip: bool = False) -> None:
        rel = safe_rel(rel)
        if self.ctx.dry_run:
            self.planned.append({"url": url, "rel": rel, "size": size, "unzip": unzip})
            return
        dest = self.dir / rel
        self.ctx.http.download(url, dest, md5=md5, headers=headers)
        if unzip:
            for path, r in safe_extract(dest, self.dir):
                self.files.append((path, r, True))
            dest.unlink(missing_ok=True)
        else:
            self.files.append((dest, rel, True))

    def add_file(self, src: Path | str, rel: str, *, copy: bool = True) -> None:
        src = Path(src)
        rel = safe_rel(rel)
        if self.ctx.dry_run:
            self.planned.append({"url": str(src), "rel": rel, "size": src.stat().st_size, "unzip": False})
            return
        if copy:
            dest = self.dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            self.files.append((dest, rel, True))
        else:
            self.files.append((src, rel, False))

    def add_text(self, rel: str, text: str) -> None:
        """Add a small generated file (e.g. an ATTRIBUTION.txt) to the item."""
        rel = safe_rel(rel)
        if self.ctx.dry_run:
            self.planned.append({"url": "(generated)", "rel": rel, "size": len(text.encode("utf-8")), "unzip": False})
            return
        dest = self.dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        self.files.append((dest, rel, True))

    def cleanup(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    @property
    def nbytes(self) -> int:
        return sum(p.stat().st_size for p, _, _ in self.files)


class Context:
    def __init__(self, source: dict, policy: Policy, http: Any, workdir: Path, *, release: Any = None,
                 dry_run: bool = False, full: bool = False, refresh: bool = False, out_dir: Path | None = None):
        self.src = source
        self.id = source["id"]
        self.category = source["category"]
        self.params = source.get("params") or {}
        self.policy = policy
        self.http = http
        self.release = release
        self.dry_run, self.full, self.refresh = dry_run, full, refresh
        self.workdir = Path(workdir)
        self.stage = self.workdir / "stage"
        self.out = self.workdir / "out"
        self.stage.mkdir(parents=True, exist_ok=True)
        self.out.mkdir(parents=True, exist_ok=True)
        self.dry_run_dir = Path(out_dir or "dry-run")
        self.part_limit = policy.part_size_mb * 1024 * 1024
        self.failures: list[tuple[str, str]] = []
        self.skipped = 0      # already in the release
        self.rejected = 0     # skipped on purpose (licence, filters)
        self.new_items = 0
        self.planned: list[dict] = []
        self._ready: list[Item] = []
        self._ready_bytes = 0
        self.manifest = self._load_manifest()

    # ---- manifest

    def _load_manifest(self) -> dict:
        data = None
        local = self.out / f"{self.id}.manifest.json"
        if self.release is not None:
            data = self.release.get_manifest(self.id)
        elif local.exists():
            data = json.loads(local.read_text(encoding="utf-8"))
        data = data or {"parts": [], "items": {}}
        lic = self.src["license"]
        data.update(source=self.id, category=self.category,
                    license=lic if lic == "per-item" else normalize_license(lic),
                    placeholder=bool(self.src.get("placeholder")), type=self.src.get("type"))
        for key in ("credit", "note"):
            if self.src.get(key):
                data[key] = self.src[key]
        return data

    # ---- helpers for handlers

    def cap(self, params: dict | None = None) -> int | None:
        """max_items from the source params, unless --full was requested."""
        if self.full:
            return None
        return (params if params is not None else self.params).get("max_items")

    def have(self, item_id: str) -> bool:
        if item_id in self.manifest["items"] and not self.refresh:
            self.skipped += 1
            return True
        return False

    def license_ok(self, lic: Any) -> bool:
        return normalize_license(lic) in self.policy.allowed_licenses

    def require_env(self, name: str) -> str:
        value = os.environ.get(name, "")
        if not value:
            raise SetupError(f"environment variable {name} is not set")
        return value

    def note(self, msg: str) -> None:
        print(f"[{self.id}] {msg}", flush=True)

    def warn(self, msg: str) -> None:
        _annotate("warning", f"{self.id}: {msg}")

    def fail(self, item_id: str, err: Any) -> None:
        self.failures.append((item_id, str(err)))
        _annotate("error", f"{self.id}: {item_id}: {err}")

    @contextmanager
    def item(self, item_id: str, *, group: str | None = None, flat: bool = False, **meta):
        it = Item(self, item_id, meta, group=group, flat=flat)
        try:
            yield it
            self._commit(it)
        except Skip as why:
            it.cleanup()
            self.rejected += 1
            self.note(f"skipped {item_id}: {why}")
        except SetupError:
            it.cleanup()
            raise
        except Exception as exc:  # one bad asset must not sink the whole source
            it.cleanup()
            self.fail(item_id, f"{type(exc).__name__}: {exc}")

    # ---- packing

    def _commit(self, it: Item) -> None:
        if self.dry_run:
            if not it.planned:
                self.fail(it.id, "no files selected")
                return
            self.planned.append({"item": it.id, "files": it.planned, "meta": it.meta})
            self.new_items += 1
            return
        if not it.files:
            self.fail(it.id, "no files selected")
            return
        size = it.nbytes
        if size > GITHUB_ASSET_LIMIT:
            raise ValueError(f"item is {size // 1024**2} MiB, over the release-asset limit; use a smaller item_depth")
        if self._ready and self._ready_bytes + size > self.part_limit:
            self.flush()
        self._ready.append(it)
        self._ready_bytes += size
        self.new_items += 1

    def _source_text(self) -> str:
        lic = self.manifest["license"]
        return (
            f"Source: {self.id}\nCategory: {self.category}\nLicense: {lic}\n"
            f"Placeholder/stylised: {'yes' if self.manifest['placeholder'] else 'no'}\n"
            f"Fetched: {_now()}\n"
            "Originals are stored untouched. Check each item's licence in the manifest before shipping.\n"
        )

    def flush(self) -> None:
        if not self._ready:
            return
        numbers = [int(m.group(1)) for p in self.manifest["parts"] if (m := re.search(r"part-(\d+)", p["name"]))]
        name = f"{self.id}.part-{max(numbers or [0]) + 1:03d}.zip"
        zpath = self.out / name
        prefix = f"{self.category}/{self.id}"
        with zipfile.ZipFile(zpath, "w", allowZip64=True) as z:
            z.writestr(f"{prefix}/SOURCE.txt", self._source_text())
            for it in self._ready:
                base = prefix + (f"/{safe_rel(it.group)}" if it.group else "")
                if not it.flat:
                    base += f"/{safe_rel(it.id)}"
                for path, rel, _ in it.files:
                    kind = zipfile.ZIP_STORED if path.suffix.lower() in STORED_EXTS else zipfile.ZIP_DEFLATED
                    z.write(path, f"{base}/{rel}", compress_type=kind)
        size = zpath.stat().st_size
        if size > 2 * 1024**3 - 1:
            raise ValueError(f"{name} is {size} bytes, over the GitHub release-asset limit")
        for it in self._ready:
            entry = {k: v for k, v in it.meta.items() if v not in (None, "")}
            entry["license"] = normalize_license(entry.get("license", self.src["license"]))
            entry.update(part=name, files=len(it.files), bytes=it.nbytes)
            if it.group:
                entry["group"] = it.group
            self.manifest["items"][it.id] = entry
        self.manifest["parts"].append({"name": name, "size": size, "items": len(self._ready)})
        self.manifest["updated"] = _now()
        mpath = self.out / f"{self.id}.manifest.json"
        mpath.write_text(json.dumps(self.manifest, indent=1, sort_keys=True), encoding="utf-8")
        if self.release is not None:
            self.release.upload([zpath])
            self.release.upload([mpath])
            zpath.unlink(missing_ok=True)
        self.note(f"stored {name}: {len(self._ready)} items, {size / 1024**2:.0f} MiB")
        for it in self._ready:
            it.cleanup()
        self._ready, self._ready_bytes = [], 0

    # ---- wrap-up

    def finish(self) -> None:
        if self.dry_run:
            self._write_dry_run()
        else:
            self.flush()
        self._write_summary()

    def _write_dry_run(self) -> None:
        files = [f for entry in self.planned for f in entry["files"]]
        known = sum(f["size"] or 0 for f in files)
        unknown = sum(1 for f in files if not f["size"])
        report = {"source": self.id, "category": self.category, "would_download_items": len(self.planned),
                  "already_in_release": self.skipped, "files": len(files), "known_bytes": known,
                  "files_with_unknown_size": unknown, "failures": self.failures, "items": self.planned}
        self.dry_run_dir.mkdir(parents=True, exist_ok=True)
        (self.dry_run_dir / f"{self.id}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        self.note(f"DRY RUN: {len(self.planned)} items / {len(files)} files / ~{known / 1024**2:.0f} MiB known "
                  f"({unknown} files of unknown size); {self.skipped} already stored; {len(self.failures)} problems")
        for entry in self.planned[:15]:
            print(f"    {entry['item']}: {len(entry['files'])} files", flush=True)
        if len(self.planned) > 15:
            print(f"    ... and {len(self.planned) - 15} more (see dry-run/{self.id}.json)", flush=True)

    def _write_summary(self) -> None:
        path = os.environ.get("GITHUB_STEP_SUMMARY")
        if not path:
            return
        mode = "dry run" if self.dry_run else "fetched"
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"### {self.id} ({mode})\n\n"
                     f"- new items: **{len(self.planned) if self.dry_run else self.new_items}**\n"
                     f"- already stored: {self.skipped}\n- skipped on purpose (licence/filters): {self.rejected}\n"
                     f"- failures: **{len(self.failures)}**\n\n")
            for item_id, err in self.failures[:20]:
                fh.write(f"  - `{item_id}`: {err}\n")
            fh.write("\n")
