import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "pipeline"))
import sketchfab_hands as H  # noqa: E402


def model(uid, name, faces=20000, anim=0, likes=10, tags=(), lic="cc0"):
    return {"uid": uid, "name": name, "faceCount": faces, "vertexCount": faces // 2, "animationCount": anim, "likeCount": likes,
            "tags": [{"name": t} for t in tags], "license": {"slug": lic}, "user": {"displayName": "Ada"},
            "viewerUrl": f"https://sketchfab.com/3d-models/{uid}",
            "thumbnails": {"images": [{"url": "https://x/small.jpg", "width": 200}, {"url": "https://x/mid.jpg", "width": 480},
                                      {"url": "https://x/big.jpg", "width": 1920}]}}


A, B, C = "a" * 32, "b" * 32, "c" * 32


def test_rigged_hand_ranks_above_plain_glove_and_heavy():
    rigged = model(A, "Realistic hand", tags=["rigged"], anim=1)
    plain = model(B, "Hand", tags=[])
    glove = model(C, "Cartoon glove", tags=[])
    assert H.score(rigged) > H.score(plain) > H.score(glove)
    assert H.rig_hint(rigged) and not H.rig_hint(plain)


def test_thumbnail_closest_to_400_wide():
    assert H.thumb_url(model(A, "Hand")) == "https://x/mid.jpg"
    assert H.thumb_url({"uid": A}) == ""


def test_licence_slug_reads_dicts_strings_and_falls_back_to_the_search_filter():
    assert H.licence_slug({"license": {"slug": "by"}}) == "by"
    assert H.licence_slug({"license": "CC0"}) == "cc0"
    assert H.licence_slug({}, "by-sa") == "by-sa"


def test_search_merges_duplicates_and_survives_a_failed_query(monkeypatch):
    calls = []

    def fake_get(url, token=None, raw=False, maxmb=90):
        calls.append(url)
        if "q=bad" in url:
            raise OSError("boom")
        return {"results": [model(A, "Hand rigged", tags=["rigged"]), model(B, "Hand")]}

    monkeypatch.setattr(H, "get", fake_get)
    out = H.search(["hand", "bad"], 24, pause=0)
    assert [c["uid"] for c in out] == [A, B]
    assert out[0]["queries"] == ["hand"]
    assert any("license=by-sa" in u for u in calls) and not any("license=by-nc" in u for u in calls)


def test_download_refuses_other_licences_and_keeps_attribution(monkeypatch, tmp_path):
    def fake_get(url, token=None, raw=False, maxmb=90):
        if raw:
            return b"glb-bytes"
        if url.endswith(f"/models/{A}"):
            return model(A, "Hand", lic="by")
        if url.endswith(f"/models/{B}"):
            return model(B, "NC hand", lic="by-nc")
        if url.endswith("/download"):
            return {"glb": {"url": "https://files.example/model.glb"}}
        raise AssertionError(url)

    monkeypatch.setattr(H, "get", fake_get)
    monkeypatch.setattr(H.time, "sleep", lambda s: None)
    done, skipped = H.download([A, B], "tok", str(tmp_path))
    assert len(done) == 1 and "by-nc" in skipped[0]
    assert (tmp_path / "hands" / A / "model.glb").read_bytes() == b"glb-bytes"
    assert "CC-BY" in (tmp_path / "hands" / A / "ATTRIBUTION.txt").read_text()
    assert json.loads((tmp_path / "hands" / A / "info.json").read_text())["license"] == "by"
    assert not (tmp_path / "hands" / B).exists()


def test_token_goes_only_to_the_api_host(monkeypatch):
    seen = {}

    class R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return b"{}"

    def fake_open(req, timeout=0):
        seen[req.full_url] = dict(req.header_items())
        return R()

    monkeypatch.setattr(H.urllib.request, "urlopen", fake_open)
    H.get("https://api.sketchfab.com/v3/x", "secret")
    H.get("https://files.example/model.glb", "secret", raw=True)
    assert seen["https://api.sketchfab.com/v3/x"].get("Authorization") == "Token secret"
    assert "Authorization" not in seen["https://files.example/model.glb"]


def test_main_rejects_bad_ids_and_missing_token(monkeypatch, tmp_path):
    monkeypatch.delenv("SKETCHFAB_TOKEN", raising=False)
    assert H.main(["--mode", "download", "--uids", "not-an-id", "--out", str(tmp_path)]) == 2
    assert H.main(["--mode", "download", "--uids", A, "--out", str(tmp_path)]) == 2
    assert "SKETCHFAB_TOKEN" in (tmp_path / "download_report.md").read_text()


def test_clean_token_drops_paste_leftovers():
    assert H.clean_token("  abc123\n") == "abc123"
    assert H.clean_token('"Token abc123"') == "abc123"
    assert H.clean_token("") is None and H.clean_token(None) is None


def test_search_retries_without_a_rejected_token(monkeypatch):
    tokens = []

    def fake_get(url, token=None, raw=False, maxmb=90):
        tokens.append(token)
        if token:
            raise H.urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
        return {"results": [model(A, "Hand")]}

    monkeypatch.setattr(H, "get", fake_get)
    out = H.search(["hand"], 24, token="bad", pause=0)
    assert [c["uid"] for c in out] == [A]
    assert tokens[:2] == ["bad", None]


def test_check_token_never_prints_the_value(monkeypatch):
    def fake_get(url, token=None, raw=False, maxmb=90):
        raise H.urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr(H, "get", fake_get)
    msg = H.check_token("0123456789abcdef0123456789abcdef")
    assert "401" in msg and "32 characters" in msg and "0123456789abcdef" not in msg
    assert "not set" in H.check_token(None)


def test_search_result_labels_map_to_slugs_and_the_filter_decides():
    assert H.licence_slug({"license": {"label": "CC Attribution"}}) == "by"
    assert H.licence_slug({"license": {"label": "CC Attribution-ShareAlike"}}) == "by-sa"
    assert H.licence_slug({"license": {"label": "CC Attribution-NonCommercial"}}) not in H.ALLOWED
    m = model(A, "Hand")
    m["license"] = {"label": "CC Attribution"}
    assert H.summarize(m, "by", "hand")["license"] == "by"


def test_thumb_list_adds_hand_named_models_beyond_the_top():
    cands = [{"name": f"thing {i}"} for i in range(30)] + [{"name": "Female Hand Pair"}, {"name": "dragon"}]
    assert [c["name"] for c in H.thumb_list(cands, 24)][-1] == "Female Hand Pair"
    assert len(H.thumb_list(cands, 24)) == 25
