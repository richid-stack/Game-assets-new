import json
import subprocess
import zipfile
from pathlib import Path

from assetlib.handlers import freesound, git_repo, github_release, kenney, makehuman, polyhaven, sketchfab
from assetlib.handlers import ambientcg, url_list
from conftest import FakeHttp, FakeRelease


def stored(ctx):
    ctx.finish()
    return ctx.manifest["items"]


# ---------------------------------------------------------------- Poly Haven

PH_ASSETS = {
    "street_01": {"name": "Street", "categories": ["urban"], "tags": ["night"], "authors": {"Greg Zaal": "All"}, "download_count": 50},
    "forest_02": {"name": "Forest", "categories": ["nature"], "tags": [], "authors": {"A": "All"}, "download_count": 90},
    "alley_03": {"name": "Alley", "categories": ["urban"], "tags": [], "authors": {"B": "All"}, "download_count": 10},
}
PH_HDRI_FILES = {"hdri": {"1k": {"hdr": {"url": "https://dl/street_1k.hdr", "size": 5, "md5": ""}},
                          "2k": {"hdr": {"url": "https://dl/street_2k.hdr", "size": 9}},
                          "4k": {"hdr": {"url": "https://dl/street_4k.hdr", "size": 20}}}}


def test_polyhaven_hdris_filters_caps_and_picks_resolution(make_ctx):
    http = FakeHttp({"https://api.polyhaven.com/assets": PH_ASSETS, "https://api.polyhaven.com/files/": PH_HDRI_FILES})
    ctx = make_ctx({"id": "ph", "params": {"asset_type": "hdris", "resolution": "2k", "match": ["urban"], "max_items": 1}}, http=http)
    polyhaven.run(ctx)
    items = stored(ctx)
    assert list(items) == ["street_01"]            # most downloaded urban asset only
    assert http.downloads == ["https://dl/street_2k.hdr"]
    assert items["street_01"]["author"] == "Greg Zaal" and items["street_01"]["license"] == "cc0"


def test_polyhaven_pick_res():
    assert polyhaven.pick_res(["1k", "4k", "2k"], "2k") == "2k"
    assert polyhaven.pick_res(["4k", "8k"], "2k") == "4k"
    assert polyhaven.pick_res(["1k", "2k"], "8k") == "2k"


def test_polyhaven_model_downloads_include_files(make_ctx):
    files = {"gltf": {"1k": {"gltf": {"url": "https://dl/barrel/barrel_01_1k.gltf", "size": 3, "include": {
        "textures/barrel_diff_1k.jpg": {"url": "https://dl/barrel/tex/diff.jpg", "size": 2},
        "barrel_01.bin": {"url": "https://dl/barrel/barrel_01.bin", "size": 2}}}}}}
    http = FakeHttp({"https://api.polyhaven.com/assets": {"barrel_01": {"name": "Barrel", "categories": ["props"], "authors": {}}},
                     "https://api.polyhaven.com/files/": files})
    ctx = make_ctx({"id": "phm", "params": {"asset_type": "models", "resolution": "2k", "formats": ["gltf"]}}, http=http)
    polyhaven.run(ctx)
    assert len(http.downloads) == 3
    stored(ctx)
    z = zipfile.ZipFile(ctx.out / "phm.part-001.zip")
    assert "materials/phm/barrel_01/gltf/textures/barrel_diff_1k.jpg" in z.namelist()


def test_polyhaven_model_without_requested_format_is_skipped_not_failed(make_ctx):
    http = FakeHttp({"https://api.polyhaven.com/assets": {"book_set": {"name": "Book set", "categories": ["props"], "authors": {}}},
                     "https://api.polyhaven.com/files/": {"blend": {"1k": {"blend": {"url": "https://dl/book.blend", "size": 3}}}}})
    ctx = make_ctx({"id": "phm2", "params": {"asset_type": "models", "resolution": "2k", "formats": ["gltf"]}}, http=http)
    polyhaven.run(ctx)
    assert ctx.failures == [] and ctx.rejected == 1 and http.downloads == []


def test_polyhaven_texture_prefers_jpg(make_ctx):
    files = {"Diffuse": {"2k": {"jpg": {"url": "https://dl/d.jpg"}, "png": {"url": "https://dl/d.png"}}},
             "Rough": {"1k": {"png": {"url": "https://dl/r.png"}}}}
    http = FakeHttp({"https://api.polyhaven.com/assets": {"brick": {"name": "Brick", "categories": ["brick"]}},
                     "https://api.polyhaven.com/files/": files})
    ctx = make_ctx({"id": "pht", "params": {"asset_type": "textures", "resolution": "2k"}}, http=http)
    polyhaven.run(ctx)
    assert sorted(http.downloads) == ["https://dl/d.jpg", "https://dl/r.png"]


# ---------------------------------------------------------------- ambientCG


def _ambient_page(url, params):
    assets = [{"assetId": f"Brick{n:03d}", "downloadFolders": {"default": {"downloadFiletypeCategories": {"zip": {"downloads": [
        {"attribute": "1K-JPG", "fileName": f"Brick{n:03d}_1K-JPG.zip", "downloadLink": f"https://amb/1k/{n}"},
        {"attribute": "2K-JPG", "fileName": f"Brick{n:03d}_2K-JPG.zip", "downloadLink": f"https://amb/2k/{n}"}]}}}}}
        for n in range(1, 4)]
    return {"foundAssets": assets[params["offset"]:params["offset"] + params["limit"]], "numberOfResults": 3}


def test_ambientcg_picks_attribute_and_unzips(make_ctx):
    inner = Path("/tmp") / "x"
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Brick001_2K-JPG_Color.jpg", "c")
    http = FakeHttp({"https://ambientcg.com/api/v2/full_json": _ambient_page}, files={"https://amb/2k/1": buf.getvalue()})
    ctx = make_ctx({"id": "amb", "params": {"searches": [{"type": "Material", "q": "brick", "max_items": 1}]}}, http=http)
    ambientcg.run(ctx)
    stored(ctx)
    assert http.downloads == ["https://amb/2k/1"]
    assert "materials/amb/Brick001/Brick001_2K-JPG_Color.jpg" in zipfile.ZipFile(ctx.out / "amb.part-001.zip").namelist()


def test_ambientcg_reports_available_attributes_when_none_match(make_ctx):
    http = FakeHttp({"https://ambientcg.com/api/v2/full_json": _ambient_page})
    ctx = make_ctx({"id": "amb", "params": {"searches": [{"type": "Material", "attributes": ["8K-PNG"], "max_items": 1}]}}, http=http)
    ambientcg.run(ctx)
    assert "1K-JPG" in ctx.failures[0][1]


# ---------------------------------------------------------------- Kenney

def test_kenney_finds_zip_link(make_ctx):
    html = '<a href="/x.html">x</a><a href="https://kenney.nl/media/pages/assets/car-kit/abc-123/kenney_car-kit.zip">Download</a>'
    http = FakeHttp({"https://kenney.nl/assets/car-kit": html})
    ctx = make_ctx({"id": "k", "params": {"packs": ["car-kit"], "unzip": False}}, http=http)
    kenney.run(ctx)
    assert http.downloads == ["https://kenney.nl/media/pages/assets/car-kit/abc-123/kenney_car-kit.zip"]


def test_kenney_respects_robots_and_missing_link(make_ctx):
    ctx = make_ctx({"id": "k", "params": {"packs": ["car-kit"]}}, http=FakeHttp({"https://kenney.nl/": "<html></html>"}, robots=False))
    kenney.run(ctx)
    assert "robots" in ctx.failures[0][1]
    ctx = make_ctx({"id": "k2", "params": {"packs": ["car-kit"]}}, http=FakeHttp({"https://kenney.nl/": "<html></html>"}))
    kenney.run(ctx)
    assert "no .zip link" in ctx.failures[0][1]


# ---------------------------------------------------------------- MakeHuman

MH_INDEX = """<a href="https://static.makehumancommunity.org/assets/assetpacks/poses05.html">p</a>
<a href="https://static.makehumancommunity.org/assets/assetpacks/hair02.html">h</a>
<a href="https://static.makehumancommunity.org/assets/assetpacks/animal01.html">a</a>
<a href="https://static.makehumancommunity.org/assets/assetpacks/faq.html">faq</a>
<a href="https://static.makehumancommunity.org/news/index.html">n</a>"""


def test_makehuman_pack_names_and_licences(make_ctx):
    assert makehuman.pack_names(MH_INDEX) == ["poses05", "hair02", "animal01"]
    assert makehuman.pack_license("https://files.x.org/a/hair02_ccby.zip", "") == "cc-by"
    assert makehuman.pack_license("https://files.x.org/a/poses05_cc0.zip", "") == "cc0"
    assert makehuman.pack_license("https://files.x.org/a/odd.zip", "all CC-BY") == "cc-by"

    http = FakeHttp({
        makehuman.INDEX + "poses05.html": '<a href="https://files2.makehumancommunity.org/asset_packs/poses05/poses05_cc0.zip">m2</a>'
                                          '<a href="https://files.makehumancommunity.org/asset_packs/poses05/poses05_cc0.zip">m1</a>',
        makehuman.INDEX + "hair02.html": '<a href="https://files.makehumancommunity.org/asset_packs/hair02/hair02_ccby.zip">m1</a>',
        makehuman.INDEX: MH_INDEX})
    ctx = make_ctx({"id": "mh", "license": "per-item", "params": {"exclude": "animal.*"}}, http=http)
    makehuman.run(ctx)
    items = stored(ctx)
    assert set(items) == {"poses05", "hair02"} and items["hair02"]["license"] == "cc-by"
    assert http.downloads[0].startswith("https://files.makehumancommunity.org")  # primary mirror


def test_makehuman_license_policy(make_ctx, policy):
    policy.allowed_licenses = {"cc0"}
    http = FakeHttp({makehuman.INDEX + "hair02.html": '<a href="https://files.makehumancommunity.org/h/hair02_ccby.zip">x</a>',
                     makehuman.INDEX: '<a href="https://static.makehumancommunity.org/assets/assetpacks/hair02.html">h</a>'})
    ctx = make_ctx({"id": "mh", "license": "per-item", "params": {}}, http=http)
    makehuman.run(ctx)
    assert ctx.rejected == 1 and http.downloads == []


# ---------------------------------------------------------------- GitHub releases


def test_github_release_picks_stable_and_checks_licence(make_ctx):
    releases = [
        {"tag_name": "4.6-dev1", "prerelease": True, "assets": []},
        {"tag_name": "4.5-stable", "html_url": "https://gh/rel", "zipball_url": "https://gh/zip", "assets": [
            {"name": "Godot_v4.5-stable_win64.exe.zip", "browser_download_url": "https://gh/win", "size": 1},
            {"name": "Godot_v4.5-stable_mono_win64.zip", "browser_download_url": "https://gh/mono", "size": 1},
            {"name": "SHA512-SUMS.txt", "browser_download_url": "https://gh/sums", "size": 1}]}]
    http = FakeHttp({"https://api.github.com/repos/o/godot-builds/releases": releases,
                     "https://api.github.com/repos/o/godot-builds": {"license": {"spdx_id": "MIT"}}})
    spec = {"repo": "o/godot-builds", "tag_regex": "-stable$", "asset_regex": [r"^Godot_v[\d.]+-stable_win64\.exe\.zip$"]}
    ctx = make_ctx({"id": "g", "license": "mit", "params": {"repos": [spec]}}, http=http)
    github_release.run(ctx)
    items = stored(ctx)
    assert list(items) == ["godot-builds@4.5-stable"] and http.downloads == ["https://gh/win"]

    http2 = FakeHttp({"https://api.github.com/repos/o/godot-builds/releases": releases,
                      "https://api.github.com/repos/o/godot-builds": {"license": {"spdx_id": "GPL-3.0"}}})
    ctx2 = make_ctx({"id": "g2", "license": "mit", "params": {"repos": [spec]}}, http=http2)
    github_release.run(ctx2)
    assert ctx2.rejected == 1 and http2.downloads == []


# ---------------------------------------------------------------- git repo


def test_git_repo_items_and_license_files(make_ctx, tmp_path, monkeypatch):
    origin = tmp_path / "origin"
    for rel in ("Assets/Avatars/Adults/A1/a.fbx", "Assets/Avatars/Adults/A2/b.fbx", "Assets/Avatars/Children/C1/c.fbx"):
        (origin / rel).parent.mkdir(parents=True, exist_ok=True)
        (origin / rel).write_text(rel)
    (origin / "LICENSE.md").write_text("MIT")
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
           "PATH": __import__("os").environ["PATH"], "HOME": str(tmp_path)}
    for cmd in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-qm", "x"]):
        subprocess.run(["git", *cmd], cwd=origin, check=True, env=env)
    subprocess.run(["git", "config", "uploadpack.allowFilter", "true"], cwd=origin, check=True)
    subprocess.run(["git", "config", "uploadpack.allowAnySHA1InWant", "true"], cwd=origin, check=True)

    real_git = git_repo._git

    def local_git(*args, cwd=None):  # redirect the GitHub URL to the local repo
        args = tuple(f"file://{origin}" if a.startswith("https://github.com/") else a for a in args)
        return real_git(*args, cwd=cwd)
    monkeypatch.setattr(git_repo, "_git", local_git)

    ctx = make_ctx({"id": "rb", "category": "characters", "license": "mit",
                    "params": {"repo": "microsoft/Microsoft-Rocketbox", "paths": ["Assets/Avatars"], "item_depth": 2}})
    git_repo.run(ctx)
    items = stored(ctx)
    assert set(items) == {f"Microsoft-Rocketbox/Assets/Avatars/{x}" for x in ("Adults/A1", "Adults/A2", "Children/C1")}
    names = zipfile.ZipFile(ctx.out / "rb.part-001.zip").namelist()
    assert "characters/rb/Microsoft-Rocketbox/Assets/Avatars/Adults/A1/a.fbx" in names
    assert any(n.endswith("A1/_upstream/LICENSE.md") for n in names)
    assert not any(n.endswith("A1/b.fbx") for n in names)


# ---------------------------------------------------------------- Sketchfab / Freesound


def test_sketchfab_downloads_glb_with_attribution(make_ctx, monkeypatch):
    monkeypatch.setenv("SKETCHFAB_TOKEN", "tok")
    search = {"results": [{"uid": "u1", "name": "Old Pistol", "user": {"displayName": "Ann"}, "license": {"slug": "by"},
                           "viewerUrl": "https://sketchfab.com/3d-models/u1"},
                          {"uid": "u2", "name": "Rifle", "user": {"username": "bob"}}]}
    http = FakeHttp({"https://api.sketchfab.com/v3/search": search,
                     "https://api.sketchfab.com/v3/models/u1/download": {"glb": {"url": "https://s3/u1.glb"}},
                     "https://api.sketchfab.com/v3/models/u2/download": {"gltf": {"url": "https://s3/u2.zip"}}})
    ctx = make_ctx({"id": "sf", "license": "per-item", "category": "weapons",
                    "params": {"searches": [{"q": "pistol", "licenses": ["by"], "max_items": 1}]}}, http=http)
    sketchfab.run(ctx)
    items = stored(ctx)
    assert list(items) == ["sf-u1"] and items["sf-u1"]["license"] == "cc-by"
    names = zipfile.ZipFile(ctx.out / "sf.part-001.zip").namelist()
    assert any(n.endswith("old-pistol.glb") for n in names) and any(n.endswith("ATTRIBUTION.txt") for n in names)
    assert http.json_calls[0][2] == {"Authorization": "Token tok"}


def test_freesound_filter_and_download(make_ctx, monkeypatch):
    monkeypatch.setenv("FREESOUND_API_KEY", "key")
    results = {"results": [
        {"id": 7, "name": "Gun Shot!", "license": "http://creativecommons.org/publicdomain/zero/1.0/", "username": "u",
         "previews": {"preview-hq-ogg": "https://fs/7.ogg"}},
        {"id": 8, "name": "NC thing", "license": "https://creativecommons.org/licenses/by-nc/3.0/", "username": "u",
         "previews": {"preview-hq-ogg": "https://fs/8.ogg"}}]}
    http = FakeHttp({"https://freesound.org/apiv2/search/": results})
    ctx = make_ctx({"id": "fs", "license": "per-item", "category": "audio",
                    "params": {"searches": [{"query": "gunshot", "group": "gunshots", "max_items": 5}]}}, http=http)
    freesound.run(ctx)
    items = stored(ctx)
    assert list(items) == ["fs-7"] and ctx.rejected == 1 and http.downloads == ["https://fs/7.ogg"]
    assert 'license:("Creative Commons 0" OR "Attribution")' in http.json_calls[0][1]["filter"]


def test_missing_secret_is_a_setup_error(make_ctx, monkeypatch):
    import pytest
    from assetlib.core import SetupError
    monkeypatch.delenv("FREESOUND_API_KEY", raising=False)
    with pytest.raises(SetupError):
        freesound.run(make_ctx({"id": "fs", "license": "per-item", "params": {}}))


# ---------------------------------------------------------------- ad-hoc URLs


def test_url_list(make_ctx):
    http = FakeHttp()
    ctx = make_ctx({"id": "rokoko", "category": "animation", "params": {"urls": ["https://h/files/Fight%201.fbx", "https://h/b.fbx"]}}, http=http)
    url_list.run(ctx)
    items = stored(ctx)
    assert items["rokoko"]["files"] == 2
