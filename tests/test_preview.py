import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import preview  # noqa: E402


def test_pick_evenly_spreads_over_whole_list():
    items = [f"a{i:03d}" for i in range(100)]
    got = preview.pick_evenly(items, 10)
    assert len(got) == 10 and got[0] == "a000" and got[-1] >= "a090"


def test_pick_evenly_small_list_returned_whole():
    assert preview.pick_evenly(["b", "a"], 5) == ["a", "b"]


def test_classify_prefers_models_then_audio_then_images():
    assert preview.classify(["x/a.glb", "x/a.png", "s.wav"])[0] == "models"
    assert preview.classify(["s.wav", "t.png"])[0] == "audio"
    assert preview.classify(["t_nor.png", "t_Color.jpg"]) == ("images", ["t_Color.jpg"])
    assert preview.classify(["readme.txt", "d/"]) == ("none", [])


def test_classify_glb_preferred_over_gltf():
    assert preview.classify(["a.gltf", "a.glb", "a.fbx"]) == ("models", ["a.glb"])
