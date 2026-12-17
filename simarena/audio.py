"""Synthesised soundtrack: impact sounds placed on the real collision events,
a light beat underneath, and a winner sting."""
import math
import random
import wave

import numpy as np

SR = 44100


def _env(n, decay):
    return np.exp(-np.arange(n) / (decay * SR))


def _tone(freq, dur, decay, partials=((1.0, 1.0),)):
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = sum(a * np.sin(2 * np.pi * freq * m * t) for m, a in partials)
    return out * _env(n, decay)


def _impact(kind, rng):
    if kind == "marble":   # glassy clack
        f = rng.uniform(2600, 4000)
        s = _tone(f, 0.06, 0.010, ((1, 1.0), (1.52, 0.6), (2.31, 0.3)))
        s[:120] += np.array([rng.uniform(-1, 1) for _ in range(120)]) * np.linspace(1, 0, 120) * 0.8
        return s * 0.55
    if kind == "peg":      # metal ping
        f = rng.choice([1568, 1760, 1976, 2093, 2349, 2637])
        return _tone(f, 0.22, 0.045, ((1, 1.0), (2.76, 0.35), (5.4, 0.12))) * 0.42
    if kind == "gate":     # release: low thump plus a short rising whoosh
        n = int(0.35 * SR)
        t = np.arange(n) / SR
        thump = np.sin(2 * np.pi * np.cumsum(140 * np.exp(-t / 0.05) + 50) / SR) * _env(n, 0.07)
        noise = np.random.default_rng(7).uniform(-1, 1, n)
        whoosh = np.convolve(noise, np.ones(24) / 24, mode="same") * np.sin(np.pi * t / 0.35) ** 2
        return thump * 0.9 + whoosh * 0.9
    if kind == "bumper":   # boing
        n = int(0.2 * SR)
        t = np.arange(n) / SR
        f = 260 + 380 * (1 - np.exp(-t / 0.04))
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.06) * 0.8
    if kind == "out":      # eliminated: quick falling "pew"
        n = int(0.28 * SR)
        t = np.arange(n) / SR
        f = 180 + 900 * np.exp(-t / 0.07)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.09) * 0.75
    if kind == "flip":     # a tile changes owner: soft pentatonic pluck
        f = rng.choice([523.25, 587.33, 659.25, 783.99, 880.0, 1046.5, 1174.66])
        return _tone(f, 0.12, 0.03, ((1, 1.0), (2, 0.3), (3, 0.1))) * 0.5
    if kind == "tick":     # countdown
        return _tone(1318.5, 0.12, 0.03, ((1, 1.0), (2, 0.5))) * 0.9
    if kind == "buzzer":   # time is up
        n = int(0.7 * SR)
        t = np.arange(n) / SR
        s = np.sign(np.sin(2 * np.pi * 196 * t)) * 0.5 + np.sin(2 * np.pi * 98 * t) * 0.5
        return s * np.minimum(1, (0.7 - t) / 0.15) * 0.7
    f = rng.uniform(380, 520) if kind == "wall" else rng.uniform(520, 820)   # knock
    return _tone(f, 0.09, 0.02, ((1, 1.0), (2.1, 0.4))) * 0.6


def _beat(duration, bpm=124, roots=(110.0, 87.31, 130.81, 98.0)):   # A, F, C, G
    n = int(duration * SR)
    out = np.zeros(n)
    beat = 60 / bpm
    kick_n = int(0.22 * SR)
    kt = np.arange(kick_n) / SR
    kick = np.sin(2 * np.pi * np.cumsum(45 + 90 * np.exp(-kt / 0.03)) / SR) * _env(kick_n, 0.08)
    rng = np.random.default_rng(1)
    hat = rng.uniform(-1, 1, int(0.04 * SR))
    hat = np.diff(hat, prepend=0) * _env(len(hat), 0.008) * 0.35
    step = 0
    t = 0.0
    while t < duration:
        i = int(t * SR)
        if step % 2 == 0:
            out[i:i + kick_n] += kick[:n - i] * 0.9
        else:
            out[i:i + len(hat)] += hat[:n - i]
        root = roots[(step // 16) % 4]
        note = root * (2 if step % 4 == 3 else 1)
        bass = _tone(note, beat * 0.45, 0.12, ((1, 1.0), (2, 0.35), (3, 0.15))) * 0.4
        out[i:i + len(bass)] += bass[:n - i]
        arp = _tone(root * 4 * [1, 1.189, 1.498, 2][step % 4], 0.2, 0.05) * 0.10
        out[i:i + len(arp)] += arp[:n - i]
        t += beat / 2
        step += 1
    return out


def build_audio(bundle, path, duration, music=True):
    sim = bundle["sim"]
    half_w = bundle.get("course", {}).get("half_w", 2.6)
    thin = bundle.get("audio_thin", 60)          # at most this many identical hits per second
    level = bundle.get("audio_gain", 1.0)
    rng = random.Random(sim["seed"])
    n = int(duration * SR) + SR
    left, right = np.zeros(n), np.zeros(n)
    cam, fps, view_h = bundle["cam"], sim["fps"], bundle["view"]["view_h"]
    last_t = {}
    for t, imp, kind, x, y in sim["events"]:
        if t >= duration:
            continue
        cy = cam[min(int(t * fps), len(cam) - 1)]
        near = max(0.0, 1 - abs(y - cy) / (view_h * 0.75))   # quieter off-screen
        if near <= 0:
            continue
        slot = (kind, int(t * thin))         # thin out near-simultaneous identical hits
        if slot in last_t:
            continue
        last_t[slot] = 1
        gain = min(1.0, imp / 5.0) ** 0.7 * near
        if kind in ("marble", "peg", "soft", "wall", "flip"):
            gain *= level
        if gain < 0.04:
            continue
        s = _impact(kind, rng) * gain
        i = int(t * SR)
        pan = max(-1.0, min(1.0, x / half_w)) * 0.6
        left[i:i + len(s)] += s * (1 - pan) / 2 * 1.4
        right[i:i + len(s)] += s * (1 + pan) / 2 * 1.4

    if music:
        mus = bundle.get("music") or {}
        m = _beat(duration, mus.get("bpm", 124), mus.get("roots", (110.0, 87.31, 130.81, 98.0))) * 0.20
        left[:len(m)] += m
        right[:len(m)] += m

    # winner sting: rising bell arpeggio
    t_win = bundle["stats"]["t_win"]
    for k, f in enumerate([1046.5, 1318.5, 1568.0, 2093.0, 2637.0]):
        s = _tone(f, 1.2, 0.35, ((1, 1.0), (2.0, 0.3), (3.01, 0.1))) * 0.30
        i = int((t_win + 0.07 * k) * SR)
        if i < n:
            left[i:i + len(s)] += s[:n - i]
            right[i:i + len(s)] += s[:n - i]

    n_out = int(duration * SR)
    stereo = np.stack([left[:n_out], right[:n_out]], axis=1)
    stereo = np.tanh(stereo * 1.1)                       # soft limiter
    fade = int(0.12 * SR)
    stereo[-fade:] *= np.linspace(1, 0, fade)[:, None]
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((stereo * 32000).astype(np.int16).tobytes())
