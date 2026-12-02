import zipfile

import pytest

from assetlib.core import Skip, normalize_license, safe_extract, safe_rel
from conftest import FakeRelease


@pytest.mark.parametrize("raw,want", [
    ("CC0", "cc0"), ("Creative Commons 0", "cc0"),
    ("http://creativecommons.org/publicdomain/zero/1.0/", "cc0"),
    ("https://creativecommons.org/licenses/by/4.0/", "cc-by"),
    ("CC Attribution", "cc-by"), ("by", "cc-by"), ("CC-BY-4.0", "cc-by"),
    ("https://creativecommons.org/licenses/by-nc/3.0/", "cc-by-nc"),
    ("Attribution NonCommercial", "cc-by-nc"),
    ("CC Attribution-NoDerivs", "cc-by-nd"),
    ("https://creativecommons.org/licenses/by-sa/4.0/", "cc-by-sa"),
    ("MIT", "mit"), ("Apache-2.0", "apache-2.0"), ("BSD-3-Clause", "bsd"),
    ("Sampling+", "sampling-plus"), ("NOASSERTION", "noassertion"), (None, "unknown"),
])
def test_normalize_license(raw, want):
    assert normalize_license(raw) == want


def test_safe_rel_blocks_escapes():
    assert safe_rel("../../etc/passwd") == "etc/passwd"
    assert safe_rel("/abs/path.txt") == "abs/path.txt"
    assert safe_rel("a\\b\\c.png") == "a/b/c.png"
    assert ".." not in safe_rel("x/../../y")


def test_safe_extract_flattens_zip_slip(tmp_path):
    z = tmp_path / "evil.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../../outside.txt", "x")
        zf.writestr("ok/inner.txt", "y")
    dest = tmp_path / "out"
    safe_extract(z, dest)
    assert (dest / "outside.txt").exists() and (dest / "ok/inner.txt").exists()
    assert not (tmp_path / "outside.txt").exists()


def test_flush_packs_manifest_and_resumes(make_ctx, tmp_path):
    rel = FakeRelease(tmp_path / "release")
    ctx = make_ctx({"id": "src", "params": {}}, release=rel)
    for n in ("a", "b"):
        with ctx.item(n, title=n, license="cc0") as it:
            it.fetch(f"https://x/{n}.bin", f"{n}.bin")
    ctx.finish()
    assert sorted(rel.uploaded) == ["src.manifest.json", "src.part-001.zip"]
    names = zipfile.ZipFile(rel.folder / "src.part-001.zip").namelist()
    assert "materials/src/a/a.bin" in names and "materials/src/SOURCE.txt" in names

    # second run: everything already stored -> nothing downloaded
    ctx2 = make_ctx({"id": "src", "params": {}}, release=rel)
    assert ctx2.have("a") and ctx2.have("b") and not ctx2.have("c")
    with ctx2.item("c", license="cc0") as it:
        it.fetch("https://x/c.bin", "c.bin")
    ctx2.finish()
    assert any(p["name"].endswith("part-002.zip") for p in rel.get_manifest("src")["parts"])
    assert set(rel.get_manifest("src")["items"]) == {"a", "b", "c"}


def test_parts_split_when_limit_reached(make_ctx, tmp_path):
    rel = FakeRelease(tmp_path / "release")
    ctx = make_ctx({"id": "big", "params": {}}, release=rel)
    ctx.part_limit = 20  # bytes
    for n in ("a", "b", "c"):
        with ctx.item(n, license="cc0") as it:
            it.fetch(f"https://x/{n}", f"{n}.bin")  # each ~16 bytes of fake data
    ctx.finish()
    assert len(rel.get_manifest("big")["parts"]) == 3


def test_flat_group_layout(make_ctx, tmp_path):
    rel = FakeRelease(tmp_path / "release")
    ctx = make_ctx({"id": "snd", "category": "audio", "params": {}}, release=rel)
    with ctx.item("fs-1", group="gunshots", flat=True, license="cc0", title="Bang") as it:
        it.fetch("https://x/1.ogg", "1_bang.ogg")
    ctx.finish()
    assert "audio/snd/gunshots/1_bang.ogg" in zipfile.ZipFile(rel.folder / "snd.part-001.zip").namelist()
    assert rel.get_manifest("snd")["items"]["fs-1"]["group"] == "gunshots"


def test_failures_and_skips_do_not_abort(make_ctx):
    ctx = make_ctx({"id": "s", "params": {}})
    with ctx.item("bad") as it:
        raise RuntimeError("boom")
    with ctx.item("nolic") as it:
        raise Skip("licence")
    with ctx.item("empty"):
        pass  # no files selected
    assert [f[0] for f in ctx.failures] == ["bad", "empty"] and ctx.rejected == 1


def test_dry_run_downloads_nothing(make_ctx, tmp_path):
    from conftest import FakeHttp
    http = FakeHttp()
    ctx = make_ctx({"id": "d", "params": {}}, http=http, dry_run=True, out_dir=tmp_path / "dry")
    with ctx.item("x", license="cc0") as it:
        it.fetch("https://x/f.bin", "f.bin", size=1234)
    ctx.finish()
    assert http.downloads == [] and (tmp_path / "dry" / "d.json").exists()


def test_cap_ignored_with_full(make_ctx):
    assert make_ctx({"id": "a", "params": {"max_items": 3}}).cap() == 3
    assert make_ctx({"id": "b", "params": {"max_items": 3}}, full=True).cap() is None


@pytest.mark.parametrize("stderr", [
    "no assets to download",                      # brand-new, empty release (first run)
    "no assets match the file pattern",           # release has assets, but not this manifest
    "release not found",
])
def test_release_get_manifest_missing_means_none(monkeypatch, stderr):
    import subprocess

    from assetlib import core

    monkeypatch.setattr(core, "_gh", lambda *a: subprocess.CompletedProcess(a, 1, "", stderr))
    assert core.Release("o/r", "materials").get_manifest("src") is None


def test_release_get_manifest_real_errors_still_raise(monkeypatch):
    import subprocess

    from assetlib import core

    monkeypatch.setattr(core, "_gh", lambda *a: subprocess.CompletedProcess(a, 1, "", "HTTP 401: bad credentials"))
    with pytest.raises(core.SetupError):
        core.Release("o/r", "materials").get_manifest("src")


def test_safe_extract_7z_sanitises_paths_and_extracts(tmp_path):
    import py7zr

    from assetlib import core

    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.wav").write_bytes(b"RIFF")
    arc = tmp_path / "pack.7z"
    with py7zr.SevenZipFile(arc, "w") as z:
        z.write(tmp_path / "src" / "a.wav", "sub/a.wav")
    dest = tmp_path / "out"
    dest.mkdir()
    got = core.safe_extract(arc, dest)
    assert [rel for _, rel in got] == ["sub/a.wav"]
    assert (dest / "sub" / "a.wav").read_bytes() == b"RIFF"
    assert not any(p.name.startswith(".extract") for p in dest.iterdir())
