"""Small sounds made with arithmetic, so there is nothing to license and nothing to download."""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

SR = 48000
_rng = np.random.default_rng(7)


def band(x, low, high):
    return sosfilt(butter(4, [low, high], "bandpass", fs=SR, output="sos"), x).astype(np.float32)


def level(x, db=-19.0):
    """Sets the loudness of the loudest third, so a pause does not make a quiet line look louder than it is."""
    n = SR // 20
    if len(x) < n:
        return x
    power = np.array([np.mean(x[i:i + n] ** 2) for i in range(0, len(x) - n + 1, n)]) + 1e-12
    return x * 10 ** ((db - 10 * np.log10(np.mean(np.sort(power)[-max(1, len(power) // 3):]))) / 20)


def _time(seconds):
    n = int(seconds * SR)
    return n, np.arange(n) / SR


def whoosh():
    n, _ = _time(.42)
    x, k, out = _rng.normal(0, 1, n), np.linspace(-1, 1, n), np.zeros(n)
    for low, high, centre in ((250, 700, -.35), (700, 1900, 0), (1900, 5200, .3)):
        out += band(x, low, high) * np.exp(-((k - centre) / .38) ** 2)
    return out * np.exp(-(k / .6) ** 4) * .10


def thud():
    n, t = _time(.5)
    return (np.sin(2 * np.pi * (95 - 60 * t) * t) * np.exp(-t / .09) * .8 + band(_rng.normal(0, 1, n), 300, 3800) * np.exp(-t / .045) * .5) * .5


def boom():
    n, t = _time(1.6)
    return (np.sin(2 * np.pi * (62 - 14 * t) * t) * np.exp(-t / .42) + band(_rng.normal(0, 1, n), 60, 900) * np.exp(-t / .16) * .8) * .6


def click():
    n, t = _time(.16)
    return (np.sin(2 * np.pi * 170 * t) * np.exp(-t / .018) * .7 + band(_rng.normal(0, 1, n), 1200, 6500) * np.exp(-t / .007) * .9) * .5


def bells():
    n, _ = _time(1.3)
    x = np.zeros(n)
    for k in range(11):
        i = int(k * SR / 9)
        m = min(n - i, int(.22 * SR))
        if m <= 0:
            break
        q = np.arange(m) / SR
        x[i:i + m] += sum(np.sin(2 * np.pi * f * q + p) for f, p in ((5200, 0), (6350, 1), (7480, 2), (8900, 3))) * np.exp(-q / .05) * (1 if k % 3 == 0 else .55)
    return x * .05 * np.linspace(1, .15, n)


def ding():
    _, t = _time(.7)
    x = np.sin(2 * np.pi * 988 * t) * np.exp(-t / .10)
    late = t >= .11
    x[late] += np.sin(2 * np.pi * 1319 * (t[late] - .11)) * np.exp(-(t[late] - .11) / .20)
    return x * .16


def ring():
    n, t = _time(1.0)
    high = np.sin(2 * np.pi * 22 * t) > 0
    x = np.where(high, np.sin(2 * np.pi * 1180 * t) + .35 * np.sin(2 * np.pi * 2360 * t), np.sin(2 * np.pi * 940 * t) + .35 * np.sin(2 * np.pi * 1880 * t)) * .2
    x[-480:] *= np.linspace(1, 0, 480)
    return x


def buzz():
    n, t = _time(.55)
    return (np.tanh(3 * np.sin(2 * np.pi * 155 * t)) * .5 + band(_rng.normal(0, 1, n), 300, 1500) * .15) * .4 * np.minimum(1, np.minimum(t, .55 - t) / .02)


def riser():
    n, t = _time(1.4)
    return band(_rng.normal(0, 1, n), 500, 7000) * (t / 1.4) ** 2.4 * .16


SOUNDS = {f.__name__: f for f in (whoosh, thud, boom, click, bells, ding, ring, buzz, riser)}


def phone(x):
    """A voice on a telephone line."""
    return np.tanh(level(band(x, 380, 3200), -20) * 2.2) / 2.0


def tape(x):
    """A voice on an old tape machine: narrow, slightly unsteady, but every word stays clear."""
    n = len(x)
    t = np.arange(n) / SR
    wobble = t + .0006 * np.sin(2 * np.pi * .9 * t) + .00012 * np.sin(2 * np.pi * 7 * t)
    return np.tanh(level(band(np.interp(wobble * SR, np.arange(n), x), 200, 6200), -18) * 1.25) / 1.2


VOICES = {"phone": phone, "tape": tape}


def smooth(x, seconds):
    w = np.hanning(max(3, int(seconds * SR)))
    return fftconvolve(x, w / w.sum(), "same")
