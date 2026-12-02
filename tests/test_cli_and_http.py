import json
from pathlib import Path

import pytest
import requests
import yaml

from assetlib import catalog, cli
from assetlib.core import Http, HttpError

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- sources.yml / workflows


def test_sources_yml_is_valid():
    cfg = cli.load_config(ROOT / "sources.yml")
    from assetlib.handlers import TYPES
    pol = cli.make_policy(cfg, "o/r")
    for s in cfg["sources"]:
        assert s["type"] in TYPES, s["id"]
        assert s["license"] == "per-item" or cli.normalize_license(s["license"]) in pol.allowed_licenses, s["id"]
        for env in s.get("requires_env", []):
            assert env in ("SKETCHFAB_TOKEN", "FREESOUND_API_KEY")
        if s["type"] in ("sketchfab", "freesound"):
            assert s.get("private_only") and s.get("requires_env"), s["id"]
        if s["type"] in ("ambientcg", "sketchfab", "freesound"):
            assert s["params"]["searches"], s["id"]


def test_select_filters(monkeypatch):
    cfg = cli.load_config(ROOT / "sources.yml")
    monkeypatch.delenv("SKETCHFAB_TOKEN", raising=False)
    monkeypatch.delenv("FREESOUND_API_KEY", raising=False)
    avail = {s["id"] for s in cli.select(cfg, available_only=True)}
    assert "polyhaven-hdris" in avail and "sketchfab-weapons" not in avail and "freesound-combat" not in avail
    # Kenney packs come from a git mirror (kenney.nl itself forbids automated fetching in robots.txt)
    assert "kenney-city" in avail
    ids = [s["id"] for s in cli.select(cfg, categories="effects")]
    assert "kenney-effects" in ids and all(s["category"] == "effects" for s in cli.select(cfg, categories="effects"))
    with pytest.raises(SystemExit):
        cli.select(cfg, only="nope")


def test_workflows_parse_and_use_safe_patterns():
    for wf in (ROOT / ".github/workflows").glob("*.yml"):
        doc = yaml.safe_load(wf.read_text())
        assert doc["jobs"], wf.name
        text = wf.read_text()
        # user-controlled inputs must reach shell only through env vars
        for line in text.splitlines():
            if line.strip().startswith(("python ", "run:")) and "${{" in line:
                pytest.fail(f"{wf.name}: expression inside run line: {line}")


def test_matrix_output(capsys, monkeypatch):
    monkeypatch.delenv("SKETCHFAB_TOKEN", raising=False)
    cli.main(["--sources", str(ROOT / "sources.yml"), "list", "--available-only", "--category", "effects",
              "--format", "github-matrix"])
    out = capsys.readouterr().out.splitlines()
    include = json.loads(out[0].removeprefix("matrix="))["include"]
    assert {"source": "kenney-effects"} in include and out[1] == f"count={len(include)}"


def test_adhoc_requires_allowed_or_accepted_license(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = tmp_path / "pack.fbx"
    f.write_text("x")
    argv = ["--sources", str(ROOT / "sources.yml"), "add", "--category", "animation", "--id", "rokoko",
            "--license", "rokoko-free-license", "--dry-run", str(f)]
    assert cli.main(argv) == 2                       # not allowed, not accepted
    assert cli.main(argv + ["--accept-license"]) == 0
    assert json.loads((tmp_path / "dry-run/rokoko.json").read_text())["would_download_items"] == 1


# ---------------------------------------------------------------- HTTP


class Resp:
    def __init__(self, status=200, body=b"", headers=None):
        self.status_code, self.headers, self._body = status, headers or {}, body

    def iter_content(self, n):
        yield self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def close(self):
        pass


def test_download_retries_checks_md5_and_cleans_up(tmp_path, monkeypatch):
    import hashlib
    http = Http("t/1", delay=0, sleep=lambda s: None)
    body = b"hello"
    seq = [Resp(503), Resp(200, b"corrupt"), Resp(200, body)]
    monkeypatch.setattr(http.session, "get", lambda *a, **k: seq.pop(0))
    dest = tmp_path / "d" / "f.bin"
    http.download("https://x/f", dest, md5=hashlib.md5(body).hexdigest())
    assert dest.read_bytes() == body and not list(dest.parent.glob("*.part"))


def test_download_gives_up_on_404_without_retry(tmp_path, monkeypatch):
    http = Http("t/1", delay=0, sleep=lambda s: None)
    calls = []
    monkeypatch.setattr(http.session, "get", lambda *a, **k: calls.append(1) or Resp(404))
    with pytest.raises(HttpError):
        http.download("https://x/f", tmp_path / "f")
    assert len(calls) == 1


def test_robots_unreachable_is_conservative(monkeypatch):
    http = Http("game-asset-library/1", delay=0, sleep=lambda s: None)
    monkeypatch.setattr(http.session, "request", lambda *a, **k: Resp(200, headers={}) if False else (_ for _ in ()).throw(requests.ConnectionError("x")))
    assert http.robots_allows("https://example.org/a") is False


def test_robots_rules(monkeypatch):
    http = Http("game-asset-library/1", delay=0, sleep=lambda s: None)

    class R(Resp):
        text = "User-agent: *\nDisallow: /private\n"
    monkeypatch.setattr(http.session, "request", lambda *a, **k: R(200))
    assert http.robots_allows("https://example.org/ok") and not http.robots_allows("https://example.org/private/x")


# ---------------------------------------------------------------- catalog


def test_catalog_render():
    m = [{"source": "sf", "category": "weapons", "license": "per-item", "placeholder": False, "parts": [{"name": "p", "size": 2 * 1024**2}],
          "items": {"sf-1": {"title": "Pistol", "author": "Ann", "license": "cc-by", "url": "https://s/1"},
                    "sf-2": {"title": "Odd", "license": "cc-by-nc"}}},
         {"source": "ph", "category": "materials", "license": "cc0", "placeholder": True, "credit": "Powered by Poly Haven",
          "parts": [{"name": "p", "size": 1024**2}], "items": {"a": {"license": "cc0"}}}]
    out = catalog.render(m, "o/r")
    assert "| sf | 2 |" in out["catalog_md"] and "Total: 3 items" in out["catalog_md"]
    assert "Pistol — Ann — cc-by — https://s/1" in out["credits_md"] and "Powered by Poly Haven" in out["credits_md"]
    assert "sf/sf-2: cc-by-nc" in out["credits_md"]       # flagged for manual review


def test_no_source_scrapes_kenney_nl_directly():
    cfg = cli.load_config(ROOT / "sources.yml")
    assert all(s["type"] != "kenney" for s in cfg["sources"]), "kenney.nl robots.txt forbids automated fetching"
