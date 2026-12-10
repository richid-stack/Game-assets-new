#!/usr/bin/env python3
"""Synthesises the game's own sound effects (no recordings involved, so they can live in the public repo).

Run:  python3 game/tools/make_sounds.py        (needs numpy, scipy, ffmpeg with libvorbis)
Writes game/audio/<slot>.ogg.  Slots that have several variations are named <slot>_1.ogg, <slot>_2.ogg ...

The private build can replace any slot with real recordings by putting files of the same name in
res://private/audio/ -- see audio.gd.
"""
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np
from scipy import signal

SR = 44100
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "audio")


def rng(seed):
    return np.random.default_rng(seed)


def noise(n, r):
    return r.standard_normal(n)


def sos(kind, fc, order=4):
    return signal.butter(order, fc, btype=kind, fs=SR, output="sos")


def lp(x, fc, order=4):
    return signal.sosfilt(sos("low", min(fc, SR / 2 - 100), order), x)


def hp(x, fc, order=4):
    return signal.sosfilt(sos("high", fc, order), x)


def bp(x, lo, hi, order=3):
    return signal.sosfilt(sos("band", [lo, min(hi, SR / 2 - 100)], order), x)


def t_axis(n):
    return np.arange(n) / SR


def env_exp(n, tau, attack=0.0005):
    t = t_axis(n)
    e = np.exp(-t / tau)
    if attack > 0:
        e *= np.minimum(1.0, t / attack)
    return e


def sec(s):
    return int(s * SR)


def ring(freq, tau, n, phase=0.0, sweep=0.0):
    """A damped sinusoid: the sound of a small piece of metal being struck."""
    t = t_axis(n)
    f = freq * (1.0 + sweep * t)
    return np.sin(2 * np.pi * np.cumsum(f) / SR + phase) * np.exp(-t / tau)


def mix_at(dst, src, t0, gain=1.0):
    i = sec(t0)
    j = min(len(dst), i + len(src))
    if j > i:
        dst[i:j] += src[: j - i] * gain


def reverb(x, r, tail=0.5, wet=0.3, fc=2500):
    n = sec(tail)
    ir = noise(n, r) * env_exp(n, tail / 5.0, 0.002)
    ir = lp(ir, fc, 2)
    ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
    wetsig = signal.fftconvolve(x, ir)[: len(x) + n]
    out = np.zeros(len(wetsig))
    out[: len(x)] += x
    out += wetsig * wet
    return out


def loop_seamless(x, fade):
    """Make x loop without a click: crossfade its tail into its head."""
    f = sec(fade)
    head, tail = x[:f].copy(), x[-f:].copy()
    w = np.linspace(0, 1, f)
    y = x[:-f].copy()
    y[:f] = head * w + tail * (1 - w)
    return y


def norm(x, peak=0.9):
    m = np.max(np.abs(x)) + 1e-9
    return x / m * peak


def fade_edges(x, ms=4):
    n = sec(ms / 1000)
    x = x.copy()
    x[:n] *= np.linspace(0, 1, n)
    x[-n:] *= np.linspace(1, 0, n)
    return x


# --------------------------------------------------------------------------------------------------------
def gunshot(seed):
    r = rng(seed)
    n = sec(0.9)
    crack = hp(noise(n, r), 1800) * env_exp(n, 0.004)
    body = bp(noise(n, r), 250, 3000) * env_exp(n, 0.035)
    t = t_axis(n)
    boom_f = 160 * np.exp(-t / 0.05) + 48
    boom = np.sin(2 * np.pi * np.cumsum(boom_f) / SR) * env_exp(n, 0.09)
    rumble = lp(noise(n, r), 220) * env_exp(n, 0.13) * 3.0
    x = crack * 0.9 + body * 1.2 + boom * 1.1 + rumble
    x = np.tanh(x * 1.6)
    x = reverb(x, r, tail=0.7, wet=0.35, fc=3000)
    return fade_edges(norm(x, 0.95), 2)


def dry_click():
    r = rng(5)
    n = sec(0.12)
    x = np.zeros(n)
    mix_at(x, ring(2600, 0.004, sec(0.05)) * 0.5 + hp(noise(sec(0.05), r), 2500) * env_exp(sec(0.05), 0.002) * 0.4, 0.0)
    mix_at(x, ring(1700, 0.006, sec(0.06)) * 0.4, 0.045)
    return norm(x, 0.7)


def reload_seq():
    r = rng(11)
    n = sec(1.9)
    x = np.zeros(n)

    def click(freq, loud=1.0, tau=0.006):
        m = sec(0.08)
        return (ring(freq, tau, m) * 0.7 + hp(noise(m, r), 2000) * env_exp(m, 0.002) * 0.5) * loud

    def scrape(dur, lo, hi, loud=0.4):
        m = sec(dur)
        e = np.sin(np.linspace(0, np.pi, m)) ** 0.7
        return bp(noise(m, r), lo, hi) * e * loud

    mix_at(x, click(1900, 0.8), 0.15)                       # magazine release
    mix_at(x, scrape(0.18, 600, 3500), 0.2)                 # mag sliding out
    mix_at(x, ring(220, 0.03, sec(0.15)) * 0.4, 0.45)       # mag dropped / handled
    mix_at(x, scrape(0.22, 700, 3000, 0.35), 0.85)          # new mag in
    mix_at(x, click(1500, 1.0), 1.12)  # seat
    mix_at(x, ring(110, 0.04, sec(0.1)) * 0.5, 1.12)
    mix_at(x, scrape(0.16, 800, 4000, 0.55), 1.42)          # slide back
    mix_at(x, click(2200, 1.1), 1.6)  # slide forward
    mix_at(x, ring(140, 0.05, sec(0.12)) * 0.6, 1.6)
    return norm(x, 0.8)


def step_gravel(seed):
    r = rng(seed)
    n = sec(0.32)
    x = np.zeros(n)
    # the crunch: a burst of grains, each a tiny filtered click
    for _ in range(r.integers(14, 22)):
        t0 = abs(r.normal(0.03, 0.045))
        g = sec(r.uniform(0.004, 0.012))
        grain = bp(noise(g + 64, r), r.uniform(900, 2200), r.uniform(3500, 7000))[:g] * np.hanning(g)
        mix_at(x, grain, t0, r.uniform(0.3, 1.0))
    # the weight: a dull thud
    thud = lp(noise(n, r), 140) * env_exp(n, 0.045) * 2.2
    x += thud
    return fade_edges(norm(x, 0.7), 3)


def wind_loop():
    r = rng(21)
    dur = 12.0
    n = sec(dur + 1.5)
    base = noise(n, r)
    t = t_axis(n)
    # slow gusts: whole numbers of cycles over the loop so it repeats cleanly
    gust = 0.55 + 0.30 * np.sin(2 * np.pi * t / dur * 1 + 1.0) + 0.15 * np.sin(2 * np.pi * t / dur * 3 + 2.0)
    low = lp(base, 160) * 2.2
    mid = bp(base, 180, 900) * 1.2
    hiss = bp(noise(n, r), 1200, 3800) * 0.18
    # whistle around rock: a faint narrow band that drifts
    whistle = bp(noise(n, r), 760, 840, 2) * (0.5 + 0.5 * np.sin(2 * np.pi * t / dur * 2)) * 1.5
    x = (low + mid * gust + hiss * gust ** 2 + whistle * 0.35) * gust
    x = loop_seamless(x, 1.5)
    return norm(x, 0.6)


def drone_loop():
    r = rng(33)
    dur = 16.0
    n = sec(dur + 2)
    t = t_axis(n)
    x = np.zeros(n)
    for f, a in [(41.2, 1.0), (61.9, 0.6), (82.4, 0.5), (123.5, 0.28), (164.8, 0.12)]:
        for d in (-0.4, 0.0, 0.5):
            x += a * np.sin(2 * np.pi * (f + d) * t + r.uniform(0, 6.28)) / 3.0
    swell = 0.6 + 0.4 * np.sin(2 * np.pi * t / dur * 2 - 1.2)
    x = lp(x, 400) * swell
    x = loop_seamless(x, 2.0)
    return norm(x, 0.5)


def breath(kind, seed):
    """One breath through a helmet seal. kind is 'in' or 'out'."""
    r = rng(seed)
    dur = 1.05 if kind == "in" else 1.35
    n = sec(dur)
    t = np.linspace(0, 1, n)
    if kind == "in":
        e = np.sin(np.pi * t ** 0.8) ** 1.5 * (0.35 + 0.65 * t)
    else:
        e = np.sin(np.pi * t ** 1.2) ** 1.5 * (1.0 - 0.45 * t)
    x = bp(noise(n, r), 280, 2400, 2) + 0.7 * bp(noise(n, r), 1800, 5200, 2) * 0.4
    # the seal and the plastic of the visor make it hollow
    x += 0.8 * signal.sosfilt(signal.butter(2, [640, 760], "band", fs=SR, output="sos"), noise(n, r)) * 1.6
    x *= e
    if kind == "in":
        click = ring(1500, 0.004, sec(0.04)) * 0.25    # inlet valve
        mix_at(x, click, 0.0)
    return fade_edges(norm(x, 0.55), 6)


def heartbeat():
    r = rng(44)
    n = sec(0.95)
    x = np.zeros(n)

    def thump(f, loud, dur=0.16):
        m = sec(dur)
        t = t_axis(m)
        fr = f * np.exp(-t / 0.05) + f * 0.5
        s = np.sin(2 * np.pi * np.cumsum(fr) / SR) * env_exp(m, 0.045)
        s += lp(noise(m, r), 150) * env_exp(m, 0.03) * 0.8
        return s * loud

    mix_at(x, thump(78, 1.0), 0.0)
    mix_at(x, thump(64, 0.72), 0.22)
    return fade_edges(norm(x, 0.85), 3)


def flesh_hit(seed):
    r = rng(seed)
    n = sec(0.45)
    x = lp(noise(n, r), 700) * env_exp(n, 0.05) * 1.4
    x += bp(noise(n, r), 1500, 4500) * env_exp(n, 0.012) * 0.6
    t = t_axis(n)
    x += np.sin(2 * np.pi * np.cumsum(110 * np.exp(-t / 0.04) + 60) / SR) * env_exp(n, 0.07) * 0.9
    return fade_edges(norm(x, 0.8), 2)


def rock_hit(seed):
    r = rng(seed)
    n = sec(0.7)
    x = hp(noise(n, r), 2500) * env_exp(n, 0.004) * 0.8
    x += lp(noise(n, r), 900) * env_exp(n, 0.03) * 0.5
    t = t_axis(n)
    # the ricochet: a thin whine falling in pitch
    f0 = r.uniform(3200, 4800)
    x += np.sin(2 * np.pi * np.cumsum(f0 * np.exp(-t / 0.25) + 600) / SR) * env_exp(n, 0.16) * 0.22
    for _ in range(r.integers(5, 10)):                 # scattered grit
        g = sec(0.006)
        mix_at(x, bp(noise(g + 64, r), 1500, 6000)[:g] * np.hanning(g), r.uniform(0.03, 0.4), r.uniform(0.1, 0.35))
    return fade_edges(norm(reverb(x, r, 0.4, 0.2), 0.8), 2)


def suit_tear():
    r = rng(55)
    n = sec(1.0)
    t = np.linspace(0, 1, n)
    base = noise(n, r)
    rip = bp(base, 1400, 7000) * np.sin(np.pi * np.minimum(1, t * 3)) * np.exp(-t * 3.2)
    # fabric tearing is a fast flutter
    flutter = 0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 70 * t + 6 * np.sin(2 * np.pi * 9 * t)))
    rip *= 0.45 + 0.55 * flutter
    hiss = hp(noise(n, r), 3000) * (1 - np.exp(-t * 18)) * np.exp(-t * 1.6) * 0.4
    thud = lp(noise(n, r), 180) * env_exp(n, 0.05) * 1.8
    x = rip + hiss + thud
    return fade_edges(norm(x, 0.85), 3)


def leak_loop():
    r = rng(66)
    dur = 4.0
    n = sec(dur + 0.6)
    t = t_axis(n)
    x = bp(noise(n, r), 2500, 9000) * (0.75 + 0.25 * np.sin(2 * np.pi * t / dur * 3))
    x += lp(noise(n, r), 400) * 0.1
    x = loop_seamless(x, 0.6)
    return norm(x, 0.5)


def refill_loop():
    r = rng(77)
    dur = 3.0
    n = sec(dur + 0.5)
    t = t_axis(n)
    x = bp(noise(n, r), 900, 4200) * (0.8 + 0.2 * np.sin(2 * np.pi * t / dur * 5))
    x += np.sin(2 * np.pi * 118 * t) * 0.08
    x = loop_seamless(x, 0.5)
    return norm(x, 0.5)


def alarm():
    n = sec(0.9)
    x = np.zeros(n)
    for i in range(2):
        m = sec(0.14)
        t = t_axis(m)
        tone = np.sin(2 * np.pi * 880 * t) + 0.3 * np.sin(2 * np.pi * 1760 * t)
        mix_at(x, tone * np.hanning(m), i * 0.22)
    return norm(x, 0.35)


def tinnitus():
    dur = 3.2
    n = sec(dur)
    t = t_axis(n)
    x = np.sin(2 * np.pi * 4200 * t) * 0.6 + np.sin(2 * np.pi * 6900 * t) * 0.25
    x *= np.exp(-t / 1.2) * np.minimum(1.0, t / 0.05)
    return norm(x, 0.35)


def zombie_groan(seed):
    r = rng(seed)
    dur = r.uniform(1.4, 2.1)
    n = sec(dur)
    t = t_axis(n)
    p = t / dur
    f0 = r.uniform(62, 88) * (1.15 - 0.45 * p) * (1 + 0.015 * np.sin(2 * np.pi * 5.5 * t))
    phase = 2 * np.pi * np.cumsum(f0) / SR
    # a rough, rattling voice: sawtooth through two vowel-like resonances
    saw = signal.sawtooth(phase)
    voice = signal.sosfilt(signal.butter(2, [380, 620], "band", fs=SR, output="sos"), saw) * 2.0
    voice += signal.sosfilt(signal.butter(2, [950, 1500], "band", fs=SR, output="sos"), saw) * 1.2
    fry = 0.55 + 0.45 * np.sign(np.sin(2 * np.pi * r.uniform(17, 24) * t))
    air = bp(noise(n, r), 400, 3500, 2) * 0.35
    env = np.sin(np.pi * p ** 0.7) ** 1.3
    x = (voice * fry + air) * env
    x = lp(x, 3000)
    return fade_edges(norm(x, 0.8), 8)


def zombie_rasp(seed):
    """A short, wet, breathy hiss: what a Left does when it lunges."""
    r = rng(seed)
    n = sec(0.7)
    p = np.linspace(0, 1, n)
    x = bp(noise(n, r), 600, 4200, 2) * np.sin(np.pi * p ** 0.6) ** 1.5
    t = t_axis(n)
    x += lp(signal.sawtooth(2 * np.pi * np.cumsum(95 - 30 * p) / SR), 700) * 0.18 * np.sin(np.pi * p)
    return fade_edges(norm(x, 0.75), 6)


def gear_rattle(seed):
    r = rng(seed)
    n = sec(0.35)
    x = np.zeros(n)
    for _ in range(r.integers(3, 6)):
        mix_at(x, ring(r.uniform(1200, 3200), r.uniform(0.004, 0.012), sec(0.08)), abs(r.normal(0.04, 0.08)), r.uniform(0.2, 0.8))
    return fade_edges(norm(x, 0.45), 2)


def drop_thud():
    r = rng(99)
    n = sec(0.5)
    x = lp(noise(n, r), 160) * env_exp(n, 0.07) * 2.0
    x += hp(noise(n, r), 1500) * env_exp(n, 0.01) * 0.2
    return fade_edges(norm(x, 0.8), 2)




# --- chapter two: the launch -------------------------------------------------------------------------------------
def rumble_loop():
    """Engines heard through the structure: a deep roar, a crackle on top, a slow beat."""
    r = rng(71)
    dur = 10.0
    n = sec(dur + 1.5)
    t = t_axis(n)
    base = noise(n, r)
    low = lp(base, 90) * 5.0
    mid = bp(noise(n, r), 120, 700) * 1.6
    crackle = hp(noise(n, r), 1500) * 0.35 * (np.abs(noise(n, r)) > 1.6)
    crackle = lp(crackle, 5000) * 2.0
    beat = 0.75 + 0.25 * np.sin(2 * np.pi * t / dur * 7) * np.sin(2 * np.pi * t / dur * 2 + 0.6)
    structure = np.sin(2 * np.pi * 31.0 * t) * 0.4 + np.sin(2 * np.pi * 47.5 * t + 1.1) * 0.25
    x = (low + mid + structure) * beat + crackle
    x = loop_seamless(x, 1.5)
    return norm(x, 0.8)


def cabin_hum_loop():
    """Fans and pumps inside the capsule."""
    r = rng(73)
    dur = 10.0
    n = sec(dur + 1.0)
    t = t_axis(n)
    x = np.zeros(n)
    for f, a in [(100.0, 0.5), (200.0, 0.3), (50.0, 0.4), (317.0, 0.08)]:
        # whole cycles over the loop so it repeats cleanly
        f = round(f * dur) / dur
        x += a * np.sin(2 * np.pi * f * t + r.uniform(0, 6.28))
    air = bp(noise(n, r), 800, 4200) * 0.18
    x = x * 0.5 + air * (0.7 + 0.3 * np.sin(2 * np.pi * t / dur * 3))
    x = loop_seamless(x, 1.0)
    return norm(x, 0.5)


def ignition():
    """Main engine start: a few pops, then the roar climbs."""
    r = rng(75)
    dur = 5.0
    n = sec(dur)
    t = t_axis(n)
    x = np.zeros(n)
    for t0, g in [(0.0, 0.6), (0.35, 0.8), (0.7, 1.0)]:
        pop = lp(noise(sec(0.25), r), 300) * env_exp(sec(0.25), 0.07, 0.004)
        mix_at(x, pop * 3.0, t0, g)
    rise = np.clip((t - 0.4) / 3.5, 0.0, 1.0) ** 1.6
    roar = (lp(noise(n, r), 120) * 5.0 + bp(noise(n, r), 150, 900) * 1.5 + hp(noise(n, r), 1800) * 0.18) * rise
    x += roar
    x *= np.minimum(1.0, (dur - t) / 0.4)
    return fade_edges(norm(x, 0.85), 5)


def clack():
    """A latch or a harness buckle."""
    r = rng(77)
    n = sec(0.35)
    x = ring(1900, 0.012, n) * 0.8 + ring(740, 0.03, n) * 0.6 + ring(3100, 0.006, n) * 0.4
    x += hp(noise(n, r), 2500) * env_exp(n, 0.004, 0.0002) * 0.6
    x = reverb(x, r, 0.25, 0.2, 3000)
    return fade_edges(norm(x, 0.7), 2)


def pyro_bang():
    """Separation bolts: a hard crack, a ring in the metal and a short rumble."""
    r = rng(79)
    n = sec(2.4)
    x = np.zeros(n)
    crack = hp(noise(n, r), 800) * env_exp(n, 0.02, 0.0002) * 2.0
    thump = lp(noise(n, r), 140) * env_exp(n, 0.25, 0.001) * 4.0
    x += crack + thump
    x += ring(420, 0.5, n) * 0.5 + ring(1130, 0.25, n) * 0.3 + ring(2650, 0.12, n) * 0.2
    x = reverb(x, r, 0.9, 0.35, 2200)
    return fade_edges(norm(x, 0.9), 3)


def creak(seed):
    """A big metal thing bearing its own weight."""
    r = rng(seed)
    dur = 1.1
    n = sec(dur)
    t = t_axis(n)
    f = 95.0 + 40.0 * np.sin(2 * np.pi * (0.9 + 0.3 * r.random()) * t) + 70.0 * t
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = (np.sin(ph) + 0.5 * np.sin(2.01 * ph) + 0.3 * np.sin(3.02 * ph)) * (np.sin(np.pi * t / dur) ** 2)
    stick = (np.abs(np.sin(2 * np.pi * 23.0 * t)) > 0.97) * noise(n, r) * 0.5
    x = bp(x + stick, 120, 1800)
    return fade_edges(norm(x, 0.5), 8)


def radio_click():
    """The squelch at either end of a transmission."""
    r = rng(81)
    n = sec(0.16)
    x = hp(noise(n, r), 1200) * env_exp(n, 0.03, 0.0005) * 1.2
    x += ring(1500, 0.02, n) * 0.4
    return fade_edges(norm(lp(x, 6000), 0.5), 2)


def beacon_loop():
    """The carrier tone: narrow, steady, a slow pulse in it, nothing you could decode."""
    r = rng(83)
    dur = 12.0
    n = sec(dur + 1.0)
    t = t_axis(n)
    f = round(612.0 * dur) / dur
    x = np.sin(2 * np.pi * f * t) * 0.6 + np.sin(2 * np.pi * f * 1.5 * t + 0.4) * 0.12
    # eleven slow pulses, all the same, evenly spaced: it is a machine
    pulse = 0.55 + 0.45 * np.clip(np.sin(2 * np.pi * t / dur * 11) * 3.0, -1, 1) * 0.5 + 0.0
    x = x * pulse + bp(noise(n, r), 560, 680, 2) * 0.05
    x = loop_seamless(x, 1.0)
    return norm(x, 0.5)

# --------------------------------------------------------------------------------------------------------
def save(name, x, quality=4):
    os.makedirs(OUT, exist_ok=True)
    x = np.clip(x, -1.0, 1.0)
    pcm = (x * 32767).astype("<i2")
    with tempfile.TemporaryDirectory() as d:
        wav = os.path.join(d, name + ".wav")
        with wave.open(wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())
        dst = os.path.join(OUT, name + ".ogg")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-c:a", "libvorbis", "-q:a", str(quality), dst], check=True)
    rms = float(np.sqrt(np.mean(x ** 2)))
    print("%-18s %5.2fs  peak %.2f  rms %.3f  %6d bytes" % (name, len(x) / SR, float(np.max(np.abs(x))), rms, os.path.getsize(dst)))


def main():
    for i in range(3):
        save("gunshot_%d" % (i + 1), gunshot(100 + i))
    save("dry_click", dry_click())
    save("reload", reload_seq())
    for i in range(4):
        save("step_%d" % (i + 1), step_gravel(200 + i))
    save("wind_loop", wind_loop())
    save("drone_loop", drone_loop())
    for i in range(2):
        save("breath_in_%d" % (i + 1), breath("in", 300 + i))
        save("breath_out_%d" % (i + 1), breath("out", 310 + i))
    save("heartbeat", heartbeat())
    for i in range(2):
        save("flesh_hit_%d" % (i + 1), flesh_hit(400 + i))
        save("rock_hit_%d" % (i + 1), rock_hit(410 + i))
    save("suit_tear", suit_tear())
    save("leak_loop", leak_loop())
    save("refill_loop", refill_loop())
    save("alarm", alarm())
    save("tinnitus", tinnitus())
    for i in range(3):
        save("zombie_groan_%d" % (i + 1), zombie_groan(500 + i))
    for i in range(2):
        save("zombie_rasp_%d" % (i + 1), zombie_rasp(520 + i))
    for i in range(2):
        save("gear_%d" % (i + 1), gear_rattle(600 + i))
    save("drop_thud", drop_thud())
    save("rumble_loop", rumble_loop())
    save("cabin_hum_loop", cabin_hum_loop())
    save("ignition", ignition())
    save("clack", clack())
    save("pyro_bang", pyro_bang())
    for i in range(2):
        save("creak_%d" % (i + 1), creak(90 + i))
    save("radio_click", radio_click())
    save("beacon_loop", beacon_loop())


if __name__ == "__main__":
    sys.exit(main())
