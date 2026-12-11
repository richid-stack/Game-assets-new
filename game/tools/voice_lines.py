"""Finds every line the game speaks aloud, by reading the GDScript sources.

A line is a (speaker, text) pair. The game and the voice generator both name a line's audio file from
the same two values, so they only agree if the key is built the same way:

    key = <speaker lower case, spaces -> "_"> + "_" + first 8 hex digits of md5(text as UTF-8)

(GDScript: speaker.to_lower().replace(" ", "_") + "_" + text.md5_text().substr(0, 8))

Where lines live:
  prologue.gd, launch.gd   _say("WHO", "text", secs)      crew and control, subtitled
  launch.gd                _count("Ten.")                  Launch Control, one number of a countdown
                           _log("VOSS  stamp", "text", secs)   Voss speaking into the suit recorder
  planets.gd               "log_xxx": "text"               Voss's recorder logs on a planet
  main.gd                  _say("text", secs)              a recorder log written in code
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

GAME = Path(__file__).resolve().parent.parent

_STR = r'"((?:[^"\\]|\\.)*)"'
_SAY_WHO = re.compile(r'_say\(\s*"([A-Z][A-Z ]*)"\s*,\s*' + _STR)
_LOG_VOSS = re.compile(r'_log\(\s*"VOSS[^"]*"(?:\s*\+\s*[^,]+?)?\s*,\s*' + _STR)
_COUNT = re.compile(r'_count\(\s*' + _STR + r'\s*\)')       # launch.gd: one number of a countdown
_SAY_PLAIN = re.compile(r'_say\(\s*' + _STR + r'\s*,')
_PLANET_LOG = re.compile(r'"log_[a-z_]+"\s*:\s*' + _STR)


def key(speaker: str, text: str) -> str:
    return speaker.lower().replace(" ", "_") + "_" + hashlib.md5(text.encode("utf-8")).hexdigest()[:8]


def _clean(s: str) -> str:
    if "\\" in s:
        raise ValueError(f"spoken text must not contain escapes: {s!r}")
    return s


def collect(game_dir: Path = GAME) -> list[dict]:
    """Every spoken line, once, in the order the sources list them."""
    found: dict[tuple[str, str], dict] = {}

    def add(speaker: str, text: str, source: str) -> None:
        text = _clean(text)
        found.setdefault((speaker, text), {"speaker": speaker, "text": text, "source": source,
                                           "key": key(speaker, text)})

    for name in ("prologue.gd", "launch.gd"):
        src = (game_dir / name).read_text(encoding="utf-8")
        for m in _SAY_WHO.finditer(src):
            add(m.group(1), m.group(2), name)
        for m in _LOG_VOSS.finditer(src):
            add("VOSS", m.group(1), name)
        if name == "launch.gd":
            for m in _COUNT.finditer(src):
                add("LAUNCH CONTROL", m.group(1), name)
    src = (game_dir / "planets.gd").read_text(encoding="utf-8")
    for m in _PLANET_LOG.finditer(src):
        add("VOSS", m.group(1), "planets.gd")
    src = (game_dir / "main.gd").read_text(encoding="utf-8")
    for m in _SAY_PLAIN.finditer(src):
        add("VOSS", m.group(1), "main.gd")
    return list(found.values())


if __name__ == "__main__":
    import json
    import sys
    lines = collect()
    json.dump(lines, sys.stdout, indent=1, ensure_ascii=False)
