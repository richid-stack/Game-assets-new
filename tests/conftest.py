import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from assetlib.core import Context, HttpError, Policy  # noqa: E402


class FakeHttp:
    """Stands in for core.Http. routes maps URL prefixes to values (or callables(url, params))."""

    def __init__(self, routes=None, files=None, robots=True):
        self.routes = routes or {}
        self.files = files or {}
        self.robots = robots
        self.downloads = []
        self.json_calls = []

    def _find(self, url):
        for key in sorted(self.routes, key=len, reverse=True):
            if url.startswith(key):
                val = self.routes[key]
                return val
        raise HttpError(f"no fake route for {url}", status=404)

    def get_json(self, url, params=None, headers=None):
        self.json_calls.append((url, params, headers))
        val = self._find(url)
        return val(url, params) if callable(val) else val

    def get_text(self, url, params=None, headers=None):
        val = self._find(url)
        return val(url, params) if callable(val) else val

    def download(self, url, dest, *, md5=None, headers=None):
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = self.files.get(url, b"data:" + url.encode())
        if md5 and hashlib.md5(data).hexdigest() != md5:
            raise HttpError("md5 mismatch", retryable=True)
        dest.write_bytes(data)
        self.downloads.append(url)
        return len(data)

    def robots_allows(self, url):
        return self.robots


class FakeRelease:
    """Local-directory stand-in for core.Release."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.uploaded = []

    def ensure(self):
        pass

    def get_manifest(self, source_id):
        p = self.folder / f"{source_id}.manifest.json"
        return json.loads(p.read_text()) if p.exists() else None

    def upload(self, paths):
        for p in paths:
            shutil.copy2(p, self.folder / Path(p).name)
            self.uploaded.append(Path(p).name)


@pytest.fixture
def policy():
    return Policy(allowed_licenses={"cc0", "cc-by", "mit"}, part_size_mb=1500)


@pytest.fixture
def make_ctx(tmp_path, policy):
    def build(src, http=None, release=None, **kw):
        src = {"license": "cc0", "category": "materials", "type": "x", **src}
        return Context(src, policy, http or FakeHttp(), tmp_path / "work" / src["id"], release=release, **kw)
    return build
