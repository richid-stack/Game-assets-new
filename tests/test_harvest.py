import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "pipeline"))
import harvest as H
from PIL import Image, ImageDraw
import random

def test_dhash_and_hamming():
    a = Image.new("RGB", (64, 64)); d = ImageDraw.Draw(a)
    for x in range(64): d.line([(x, 0), (x, 63)], fill=(x * 4 % 256,) * 3)
    b = a.copy()
    assert H.hamming(H.dhash(a), H.dhash(b)) == 0
    c = a.transpose(Image.FLIP_LEFT_RIGHT)
    assert H.hamming(H.dhash(a), H.dhash(c)) > 8

def test_sharpness_orders_blur():
    random.seed(1)
    noisy = Image.effect_noise((256, 256), 80).convert("RGB")
    flat = Image.new("RGB", (256, 256), (120, 120, 120))
    assert H.sharpness(noisy) > H.sharpness(flat)

def test_query_file_valid():
    import json
    q = json.load(open(pathlib.Path(__file__).resolve().parent.parent / "pipeline" / "queries.json"))
    assert len(q) >= 20 and all(isinstance(v, list) and v for v in q.values())
