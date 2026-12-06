import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "pipeline"))
import manifest as m

def item(**kw):
    d = dict(id="a", kind="photo", source="Wikimedia Commons", source_url="https://x/y", licence="CC BY 4.0", author="Ama", title="Kiosk", category="kiosk")
    d.update(kw); return d

def test_licence_buckets():
    assert m.bucket("CC0 1.0") == "public"
    assert m.bucket("CC BY 4.0") == "public"
    assert m.bucket("CC BY-SA 3.0") == "private"
    assert m.bucket("CC BY-NC 2.0") == "reject"
    assert m.bucket("CC BY-ND 2.0") == "reject"
    assert m.bucket("Public domain") == "public"
    assert m.bucket("") == "reject" or m.bucket("") == "private"
    assert m.bucket("Pexels License") == "public"

def test_validate_and_duplicates():
    assert m.validate(item()) == []
    assert m.validate(item(author="")) == ["missing author"]
    assert m.check([item(), item()]) == ["item 1: duplicate id a"]

def test_credits_only_public():
    items = [item(), item(id="b", licence="CC BY-SA 4.0", title="Secret"), item(id="c", licence="CC0", title="Wall")]
    md = m.credits_md(items)
    assert "Kiosk" in md and "Wall" in md and "Secret" not in md
    assert "by Ama" in md
