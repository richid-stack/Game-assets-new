"""The game's spoken dialogue and its voice files must agree.

tools/voice_lines.py finds every line the game speaks; tools/make_voices.py turns each into an audio file
and a row of game/voice_index.gd. If somebody edits a line of dialogue and does not run the tool again, the
line is silent in the game (the subtitle still shows): this test says so.
"""
import re
import sys
from pathlib import Path

import pytest

GAME = Path(__file__).resolve().parent.parent / "game"
sys.path.insert(0, str(GAME / "tools"))

import voice_lines  # noqa: E402


@pytest.fixture(scope="module")
def lines():
    return voice_lines.collect(GAME)


def test_finds_the_dialogue(lines):
    speakers = {l["speaker"] for l in lines}
    # crew, ground staff, control and Voss all speak
    assert {"VOSS", "LINDQVIST", "LAUNCH CONTROL", "NAIR", "OBI"} <= speakers
    assert len(lines) > 50


def test_keys_are_unique_and_safe(lines):
    keys = [l["key"] for l in lines]
    assert len(keys) == len(set(keys))
    assert all(re.fullmatch(r"[a-z_]+_[0-9a-f]{8}", k) for k in keys)


def test_key_matches_the_documented_example():
    # voice.gd builds the same key: speaker.to_lower().replace(" ", "_") + "_" + text.md5_text().substr(0, 8)
    assert voice_lines.key("LAUNCH CONTROL", "Ten.").startswith("launch_control_")
    assert voice_lines.key("VOSS", "x") == "voss_9dd4e461"


def test_every_speaker_has_a_voice(lines):
    import make_voices
    missing = {l["speaker"] for l in lines} - set(make_voices.CAST)
    assert not missing, f"no voice cast for {sorted(missing)}"


def test_every_line_has_its_audio(lines):
    index = (GAME / "voice_index.gd").read_text(encoding="utf-8")
    indexed = set(re.findall(r'^\t"([a-z_0-9]+)":', index, re.M))
    stale = [l["text"] for l in lines if l["key"] not in indexed or not (GAME / "audio" / "voice" / (l["key"] + ".ogg")).exists()]
    assert not stale, "run game/tools/make_voices.py (see its docstring); no voice for: " + "; ".join(stale[:5])


def test_no_orphan_audio(lines):
    keys = {l["key"] for l in lines}
    orphans = [f.name for f in (GAME / "audio" / "voice").glob("*.ogg") if f.stem not in keys]
    assert not orphans, f"voice files for dialogue that no longer exists: {orphans[:5]}"


def test_audio_files_are_ogg_and_small(lines):
    for l in lines:
        data = (GAME / "audio" / "voice" / (l["key"] + ".ogg")).read_bytes()
        assert data[:4] == b"OggS"
        assert len(data) < 150_000
