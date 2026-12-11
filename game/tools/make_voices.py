"""Speaks every line of the game's dialogue with a text-to-speech model and writes the audio files.

    python3 make_voices.py --model kokoro-v1.0.onnx --voices voices-v1.0.bin

Needs `pip install kokoro-onnx soundfile numpy` and ffmpeg. The model files come from
https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0 (Kokoro-82M, Apache-2.0).
It writes, for each line found by voice_lines.py:

    game/audio/voice/<key>.ogg    the spoken line (mono, 24 kHz Vorbis)
    game/voice_index.gd           duration and a mouth-movement envelope of every line

The game loads a line by the same key (see voice.gd). A line with no file is simply not spoken, so editing
dialogue never breaks the game; run this again afterwards (tests/test_voice_lines.py says when to).

Each speaker has a voice in CAST. LAUNCH CONTROL is also run through a radio filter, the one voice in the
game that does not come from inside the room. Everything is levelled to the same loudness so that the game
only has to place the voices in its mix.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import voice_lines  # noqa: E402

GAME = Path(__file__).resolve().parent.parent
OUT_DIR = GAME / "audio" / "voice"
INDEX = GAME / "voice_index.gd"

# speaker -> Kokoro voice, speaking speed, whether it comes over the radio
CAST = {
    "VOSS":           {"voice": "af_heart",   "speed": 0.93},   # the player, into the suit recorder
    "LINDQVIST":      {"voice": "bf_emma",    "speed": 0.95},   # commander, composed
    "ABARA":          {"voice": "am_onyx",    "speed": 0.95},   # pilot, deep and steady
    "HOLLIS":         {"voice": "am_puck",    "speed": 1.00},   # navigator, talks more than he needs to
    "MENDES":         {"voice": "af_sarah",   "speed": 0.97},   # flight surgeon, dry
    "OBI":            {"voice": "bm_george",  "speed": 0.93},   # mission specialist, unhurried
    "NAIR":           {"voice": "af_aoede",   "speed": 1.02},   # pad lead, brisk
    "PARK":           {"voice": "af_kore",    "speed": 0.98},   # closeout technician
    "LAUNCH CONTROL": {"voice": "am_fenrir",  "speed": 1.02, "radio": True},
}

# What the text-to-speech engine would otherwise get wrong. Applied in order to the text it speaks.
SAYS = [
    (r"\bMERIDIAN\b", "Meridian"),
    (r"\bHALCYON\b", "Halcyon"),
    (r"\bmax-Q\b", "max Q"),
    (r"oh-nine-oh-two", "oh nine oh two"),
    (r"\bTessera-4\b", "Tessera four"),
    (r"\bg\b", "gee"),
    (r"\bM-E-R-I-D-I-A-N\b", "M. E. R. I. D. I. A. N."),     # spelled out for the paint crew, one letter at a time
]

SR = 24000
ENV_RATE = 25          # mouth-movement samples per second


def spoken(text: str) -> str:
    for pat, rep in SAYS:
        text = re.sub(pat, rep, text)
    return text


def rms_db(x: np.ndarray) -> float:
    return 20.0 * np.log10(max(float(np.sqrt(np.mean(np.square(x)))), 1e-9))


def level(x: np.ndarray, target_db: float = -21.0, peak_db: float = -2.0) -> np.ndarray:
    """Same average loudness for every line, without clipping."""
    g = 10.0 ** ((target_db - rms_db(x)) / 20.0)
    y = x * g
    peak = float(np.max(np.abs(y))) + 1e-9
    limit = 10.0 ** (peak_db / 20.0)
    return y if peak <= limit else y * (limit / peak)


def ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def radio(x: np.ndarray) -> np.ndarray:
    """A voice from a headset speaker: narrow band, squashed, with a little hiss under it."""
    import soundfile as sf
    with tempfile.TemporaryDirectory() as d:
        a, b = Path(d) / "a.wav", Path(d) / "b.wav"
        sf.write(a, x, SR)
        ffmpeg(["-i", str(a), "-af",
                "highpass=f=420,lowpass=f=3000,acompressor=threshold=-26dB:ratio=7:attack=4:release=70:makeup=4,"
                "asoftclip=type=tanh:threshold=0.55",
                str(b)])
        y, _ = sf.read(b)
    rng = np.random.default_rng(4)
    hiss = rng.normal(0.0, 1.0, len(y))
    # band-limit the hiss to the same telephone band, then put it about 36 dB under the voice
    spec = np.fft.rfft(hiss)
    freq = np.fft.rfftfreq(len(hiss), 1.0 / SR)
    spec[(freq < 400) | (freq > 3200)] = 0.0
    hiss = np.fft.irfft(spec, len(hiss))
    hiss *= (10.0 ** ((rms_db(y) - 36.0) / 20.0)) / (np.sqrt(np.mean(hiss ** 2)) + 1e-9)
    return y + hiss


def envelope(x: np.ndarray) -> str:
    """How open the mouth is, 25 times a second, one hex digit each (0 closed, f wide)."""
    n = int(SR / ENV_RATE)
    frames = len(x) // n
    e = np.array([np.sqrt(np.mean(np.square(x[i * n:(i + 1) * n]))) for i in range(frames)]) if frames else np.zeros(1)
    top = float(np.percentile(e, 95)) + 1e-9
    e = np.clip(e / top, 0.0, 1.0) ** 0.8
    e[e < 0.12] = 0.0            # breath and room noise do not move the jaw
    return "".join("0123456789abcdef"[int(round(v * 15.0))] for v in e)


def f0_median(x: np.ndarray) -> float:
    """A rough pitch estimate, to check that the cast does not sound alike."""
    n = int(0.04 * SR)
    lags = range(int(SR / 400), int(SR / 70))
    vals = []
    for i in range(0, len(x) - 2 * n, n):
        w = x[i:i + n]
        if rms_db(w) < -34:
            continue
        w = w - np.mean(w)
        ac = np.correlate(w, w, "full")[n - 1:]
        best = max(lags, key=lambda k: ac[k])
        if ac[best] > 0.4 * ac[0]:
            vals.append(SR / best)
    return float(np.median(vals)) if vals else 0.0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--voices", required=True)
    ap.add_argument("--only", help="only this speaker")
    ap.add_argument("--report", action="store_true", help="print pitch and level per speaker")
    args = ap.parse_args()

    import soundfile as sf
    from kokoro_onnx import Kokoro
    tts = Kokoro(args.model, args.voices)

    lines = voice_lines.collect()
    missing = sorted({l["speaker"] for l in lines} - set(CAST))
    if missing:
        sys.exit(f"no voice cast for: {', '.join(missing)}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    index: dict[str, tuple[float, str]] = {}
    pitch: dict[str, list[float]] = {}
    for n, l in enumerate(lines, 1):
        cast = CAST[l["speaker"]]
        if args.only and l["speaker"] != args.only:
            continue
        samples, sr = tts.create(spoken(l["text"]), voice=cast["voice"], speed=cast["speed"], lang="en-us")
        assert sr == SR, sr
        x = np.asarray(samples, dtype=np.float64)
        # a breath of room before and after, so lines do not start or stop on a click
        x = np.concatenate([np.zeros(int(0.06 * SR)), x, np.zeros(int(0.18 * SR))])
        x = level(x)
        env = envelope(x)
        if cast.get("radio"):
            x = level(radio(x), -19.0)
        pitch.setdefault(l["speaker"], []).append(f0_median(x))
        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "l.wav"
            sf.write(wav, x, SR)
            ffmpeg(["-i", str(wav), "-ac", "1", "-c:a", "libvorbis", "-q:a", "3", str(OUT_DIR / (l["key"] + ".ogg"))])
        index[l["key"]] = (round(len(x) / SR, 2), env)
        print(f"[{n:2d}/{len(lines)}] {l['speaker']:15s} {len(x) / SR:5.1f}s  {l['text'][:60]}", flush=True)

    if args.only:
        return 0
    # lines that no longer exist
    keep = {l["key"] + ".ogg" for l in lines}
    for f in OUT_DIR.glob("*.ogg"):
        if f.name not in keep:
            f.unlink()
    out = ["## Generated by tools/make_voices.py from the game's dialogue. Do not edit.",
           "## key -> [length in seconds, mouth envelope at %d per second, one hex digit each]" % ENV_RATE,
           "const LINES := {"]
    for k, (dur, env) in index.items():
        out.append(f'\t"{k}": [{dur}, "{env}"],')
    out.append("}")
    INDEX.write_text("\n".join(out) + "\n", encoding="utf-8")
    if args.report:
        for sp, v in pitch.items():
            print(f"{sp:15s} {CAST[sp]['voice']:11s} median pitch {np.median(v):5.0f} Hz")
    total = sum(d for d, _ in index.values())
    print(f"{len(index)} lines, {total:.0f} s of speech, {sum(f.stat().st_size for f in OUT_DIR.glob('*.ogg')) / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
