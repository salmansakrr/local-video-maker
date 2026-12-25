"""Small sounds made with arithmetic, so there is nothing to license and nothing to download."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import uniform_filter
from scipy.signal import butter, fftconvolve, istft, sosfilt, stft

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


def _pitch(x, k):
    """Higher or lower without getting faster: the sound is stretched in short overlapping pieces, then played at another speed."""
    if len(x) < 4096:
        return x
    size, hop = 2048, 512
    x = np.pad(x, (0, size))
    window, wide = np.hanning(size), int(len(x) * k) + size
    out, total = np.zeros(wide), np.zeros(wide)
    before = None
    for i in range(0, wide - size, hop):          # each piece is moved a little so it meets the one before it in step
        at = min(max(0, int(i / k)), len(x) - size)
        if before is not None:
            near = range(max(-at, -256), min(257, len(x) - size - at), 8)
            at += max(near, key=lambda d: float(np.dot(x[at + d:at + d + hop], before)), default=0)
        out[i:i + size] += x[at:at + size] * window
        total[i:i + size] += window
        before = x[min(at + hop, len(x) - hop):][:hop]
    out = out / np.maximum(total, .1)
    n = len(x) - size
    return np.interp(np.arange(n) * k, np.arange(len(out)), out).astype(np.float32)


def deep(x):
    return level(_pitch(x, .8))


def high(x):
    return level(_pitch(x, 1.3))


def robot(x):
    t = np.arange(len(x)) / SR
    return level(np.tanh((x * np.sin(2 * np.pi * 55 * t) * 1.4 + x * .35) * 1.6).astype(np.float32))


def echo(x):
    out = x.copy()
    for n, loud in ((.24, .42), (.48, .2), (.72, .09)):
        i = int(n * SR)
        if len(x) > i:
            out[i:] += x[:-i] * loud
    return out


def hall(x):
    n = int(1.5 * SR)
    tail = np.random.default_rng(5).normal(0, 1, n) * np.exp(-np.arange(n) / SR / .32)
    wet = fftconvolve(x, band(tail, 180, 5200))[:len(x)]
    return level(x + wet * (.45 * (np.abs(x).max() + 1e-9) / (np.abs(wet).max() + 1e-9))).astype(np.float32)


def clear(x):
    """Closer to the ear: less boom, more of what makes words clear, and the quiet parts lifted."""
    x = sosfilt(butter(2, 95, "highpass", fs=SR, output="sos"), x) + band(x, 2600, 7000) * .5
    loud = smooth(np.abs(x), .04) + 1e-4
    return level((x * np.clip((.12 / loud) ** .4, .5, 2.2)).astype(np.float32))


VOICES = {f.__name__: f for f in (clear, phone, tape, echo, hall, deep, high, robot)}


def clean(x):
    """Takes the steady noise out of a voice: fans, hiss, hum. What is there in the quietest moments is taken off everywhere."""
    if len(x) < SR // 2:
        return x
    x = sosfilt(butter(2, 75, "highpass", fs=SR, output="sos"), x).astype(np.float32)
    _, _, z = stft(x, SR, nperseg=2048, noverlap=1536)
    size = np.abs(z)
    noise = np.percentile(size, 12, axis=1, keepdims=True) * 2.2
    keep = np.clip((size - noise) / (size + 1e-9), .06, 1)
    keep = uniform_filter(keep, (3, 5))
    _, y = istft(z * keep, SR, nperseg=2048, noverlap=1536)
    return y[:len(x)].astype(np.float32)


def beats(x, rate):
    """The seconds a tune can be tapped along to. The pulse is found in how suddenly the sound grows, then followed through the tune."""
    step = rate // 100
    if len(x) < rate * 3:
        return []
    _, _, z = stft(x, rate, nperseg=1024, noverlap=1024 - step)
    loud = np.log1p(np.abs(z) * 100)
    rise = np.maximum(0, np.diff(loud, axis=1)).sum(0)
    rise = np.maximum(0, rise - uniform_filter(rise, 60))
    if rise.max() < 1e-6:
        return []
    rise = rise / rise.std()
    lags = np.arange(35, 101)          # 60 to 171 beats a minute
    same = np.array([np.mean(rise[lag:] * rise[:-lag]) for lag in lags]) * np.exp(-.5 * (np.log2(lags / 52) / .9) ** 2)
    pulse = int(lags[same.argmax()])
    score, back = rise.copy(), np.full(len(rise), -1)
    for i in range(pulse // 2, len(rise)):
        a, b = max(0, i - 2 * pulse), i - pulse // 2
        if b <= a:
            continue
        gap = i - np.arange(a, b)
        s = score[a:b] - 60 * np.log(gap / pulse) ** 2
        k = int(s.argmax())
        if s[k] > 0:
            score[i], back[i] = rise[i] + s[k], a + k
    i, out = len(rise) - pulse + int(score[-pulse:].argmax()), []
    while i >= 0:
        out.append(i)
        i = int(back[i])
    return [round((i + 1) * step / rate, 2) for i in reversed(out)]


def smooth(x, seconds):
    w = np.hanning(max(3, int(seconds * SR)))
    return fftconvolve(x, w / w.sum(), "same")
