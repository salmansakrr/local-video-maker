"""What moves a picture: keys, effects, crossings, and copies of a take that were turned round, steadied or cut out."""
from __future__ import annotations

import subprocess
from pathlib import Path

import cv2
import numpy as np

ENTER = .36          # seconds a crossing takes, unless the clip says otherwise
ENTRANCES = ("dissolve", "black", "white", "push", "up", "wipe", "iris", "zoom")
EFFECTS = ("shake", "split", "vhs", "dream", "old", "blur")
BLENDS = ("screen", "multiply", "overlay", "lighten", "darken")
HOW = {"back": "Backwards", "steady": "Steadied", "cut": "Without the background"}


def ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def soft(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def between(keys: list[list[float]], t: float) -> list[float]:
    """Where something is at a moment: [seconds, value, value, ...], gently on the way from one key to the next."""
    keys = sorted(keys)
    if t <= keys[0][0]:
        return keys[0][1:]
    for a, b in zip(keys, keys[1:]):
        if t < b[0]:
            k = soft((t - a[0]) / max(1e-6, b[0] - a[0]))
            return [x + (y - x) * k for x, y in zip(a[1:], b[1:])]
    return keys[-1][1:]


def enter(how: str, before: np.ndarray, f: np.ndarray, k: float) -> np.ndarray:
    """One picture of the way from one clip into the next. k runs from 0 to 1."""
    H, W = f.shape[:2]
    if how == "dissolve":
        return cv2.addWeighted(f, k, before, 1 - k, 0)
    if how == "black":
        return cv2.convertScaleAbs(before, alpha=1 - 2 * k) if k < .5 else cv2.convertScaleAbs(f, alpha=2 * k - 1)
    if how == "white":
        return cv2.addWeighted(f, k, np.full_like(f, 255), 1 - k, 0)
    if how == "push":
        x = min(W, round(W * ease(k)))
        return np.concatenate([before[:, x:], f[:, :x]], 1)
    if how == "up":
        y = min(H, round(H * ease(k)))
        return np.concatenate([before[y:], f[:y]], 0)
    if how == "wipe":
        x = min(W, round(W * ease(k)))
        return np.concatenate([f[:, :x], before[:, x:]], 1)
    if how == "iris":
        mask = np.zeros((H, W), np.uint8)
        cv2.circle(mask, (W // 2, H // 2), max(0, round((1 - ease(k)) * np.hypot(W, H) / 2)), 255, -1, cv2.LINE_AA)
        return cv2.copyTo(before, mask, f.copy())
    z = 1 + .3 * (1 - ease(k))
    m = np.float32([[z, 0, W / 2 * (1 - z)], [0, z, H / 2 * (1 - z)]])
    return cv2.addWeighted(cv2.warpAffine(f, m, (W, H), borderMode=cv2.BORDER_REPLICATE), min(1, k * 2), before, max(0, 1 - k * 2), 0)


def _sideways(f: np.ndarray, d: float) -> np.ndarray:
    return cv2.warpAffine(f, np.float32([[1, 0, d], [0, 1, 0]]), (f.shape[1], f.shape[0]), borderMode=cv2.BORDER_REPLICATE)


def effect(name: str, f: np.ndarray, q: float, power: float, unit: float) -> np.ndarray:
    """One picture with an effect on it, `q` seconds into the clip. The page makes the same sums."""
    H, W = f.shape[:2]
    if name == "shake":
        x, y, z = (np.sin(q * 37) + np.sin(q * 53.7)) * 11 * unit * power, (np.sin(q * 41.3) + np.sin(q * 29.1)) * 11 * unit * power, 1 + .05 * power
        return cv2.warpAffine(f, np.float32([[z, 0, W / 2 * (1 - z) + x], [0, z, H / 2 * (1 - z) + y]]), (W, H), borderMode=cv2.BORDER_REPLICATE)
    if name in ("split", "vhs"):
        d = 12 * unit * power * (.65 + .35 * np.sin(q * 9))
        b, g, r = cv2.split(f)
        f = cv2.merge([_sideways(b, -d), g, _sideways(r, d)])
        if name == "vhs":
            f = f.copy()
            line = max(2, round(4 * unit))
            for k in range(line // 2):
                f[k::line] = (f[k::line] * (1 - .3 * power)).astype(np.uint8)
            y, high = int((q * .23 % 1.2 - .1) * H), round(70 * unit)          # the band that wanders down an old tape
            band = f[max(0, y):max(0, y + high)]
            if len(band):
                band[:] = cv2.addWeighted(band, 1, np.full_like(band, 255), .14 * power, 0)
        return f
    if name == "dream":
        glow = cv2.GaussianBlur(f, (0, 0), 20 * unit).astype(np.float32) * (.65 * power)
        return (255 - (255 - f.astype(np.float32)) * (255 - glow) / 255).astype(np.uint8)
    if name == "old":
        n = int(q * 12)
        chance = [np.sin(n * a) * 43758.5453 % 1 for a in (12.9898, 78.233, 39.425)]
        f = cv2.convertScaleAbs(f, alpha=1 + (chance[0] - .5) * .22 * power)
        if chance[1] < .55:
            x, wide = round(chance[2] * W), max(1, round(2 * unit))
            f[:, x:x + wide] = cv2.addWeighted(f[:, x:x + wide], 1 - .45 * power, np.full_like(f[:, x:x + wide], 235), .45 * power, 0)
        return f
    if name == "blur":
        return cv2.GaussianBlur(f, (0, 0), max(.1, 16 * unit * power))
    return f


def blend(under: np.ndarray, over: np.ndarray, how: str) -> np.ndarray:
    """Two pictures, 0 to 255, mixed the way browsers do it."""
    if how == "screen":
        return 255 - (255 - under) * (255 - over) / 255
    if how == "multiply":
        return under * over / 255
    if how == "overlay":
        return np.where(under < 127.5, 2 * under * over / 255, 255 - 2 * (255 - under) * (255 - over) / 255)
    if how == "lighten":
        return np.maximum(under, over)
    if how == "darken":
        return np.minimum(under, over)
    return over


def turned(image: np.ndarray, degrees: float) -> np.ndarray:
    """A picture turned round its middle, on a sheet big enough for it."""
    if abs(degrees) < .05:
        return image
    h, w = image.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), -degrees, 1)
    c, s = abs(m[0, 0]), abs(m[0, 1])
    W, H = int(np.ceil(h * s + w * c)), int(np.ceil(h * c + w * s))
    m[0, 2] += W / 2 - w / 2
    m[1, 2] += H / 2 - h / 2
    return cv2.warpAffine(image, m, (W, H), flags=cv2.INTER_LINEAR)


def rounded(image: np.ndarray, k: float) -> np.ndarray:
    """Round corners; 1 makes a circle of a square."""
    if k <= 0:
        return image
    h, w = image.shape[:2]
    mask, r = np.zeros((h, w), np.uint8), max(1, int(min(h, w) / 2 * min(1, k)))
    for x, y in ((r, r), (w - 1 - r, r), (r, h - 1 - r), (w - 1 - r, h - 1 - r)):
        cv2.circle(mask, (x, y), r, 255, -1, cv2.LINE_AA)
    cv2.rectangle(mask, (r, 0), (w - 1 - r, h - 1), 255, -1)
    cv2.rectangle(mask, (0, r), (w - 1, h - 1 - r), 255, -1)
    image = image.copy()
    image[..., 3] = (image[..., 3].astype(np.uint16) * mask // 255).astype(np.uint8)
    return image


class Reader:
    """Pictures of a video in order, by the second, whatever its speed. A cut-out keeps what can be seen through."""

    def __init__(self, path: str, begin: float = 0) -> None:
        from .hear import FFMPEG
        self.cap, self.pipe, self.at, self.now = None, None, -1, None
        cap = cv2.VideoCapture(path)
        self.rate, self.w, self.h = cap.get(cv2.CAP_PROP_FPS) or 24, int(cap.get(3)), int(cap.get(4))
        self.first = max(0, int(begin * self.rate + .01))
        if path.endswith(".webm"):
            cap.release()
            self.pipe = subprocess.Popen([FFMPEG, "-v", "error", "-c:v", "libvpx-vp9", "-ss", str(self.first / self.rate), "-i", path, "-f", "rawvideo", "-pix_fmt", "bgra", "-"], stdout=subprocess.PIPE)
        else:
            self.cap = cap
            if self.first:
                cap.set(cv2.CAP_PROP_POS_FRAMES, self.first)

    def _next(self) -> np.ndarray | None:
        if self.cap:
            return self.cap.read()[1]
        raw = self.pipe.stdout.read(self.w * self.h * 4)
        return np.frombuffer(raw, np.uint8).reshape(self.h, self.w, 4) if len(raw) == self.w * self.h * 4 else None

    def get(self, second: float) -> np.ndarray | None:
        while self.at < int(second * self.rate + .01) - self.first:
            f = self._next()
            self.now, self.at = self.now if f is None else f, self.at + 1
        return self.now

    def close(self) -> None:
        if self.cap:
            self.cap.release()
        if self.pipe:
            self.pipe.stdout.close()
            self.pipe.kill()
            self.pipe.wait()


def copy(source: Path, target: Path, how: str, colour: str = "") -> None:
    """A changed copy of a take: played backwards, held steady, or without its green background."""
    from .hear import FFMPEG
    from .project import ReelError
    part = target.with_name("_" + target.name)
    sound, picture = ["-c:a", "aac", "-b:a", "192k"], ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p"]

    def run(*args: str, cwd=None):
        return subprocess.run([FFMPEG, "-y", "-v", "error", "-protocol_whitelist", "file,pipe", "-i", str(source), *args], capture_output=True, text=True, errors="replace", cwd=cwd)
    if how == "back":
        done = run("-vf", "reverse", "-af", "areverse", *picture, *sound, str(part))
    elif how == "steady":
        note = part.with_suffix(".trf")
        done = run("-vf", f"vidstabdetect=shakiness=6:accuracy=12:result={note.name}", "-f", "null", "-", cwd=str(part.parent))
        if done.returncode:          # this ffmpeg was made without it
            done = run("-vf", "deshake=rx=32:ry=32:edge=mirror", *picture, *sound, str(part))
        else:
            done = run("-vf", f"vidstabtransform=input={note.name}:smoothing=20:optzoom=1:interpol=bicubic,unsharp=5:5:.5:3:3:.2", *picture, *sound, str(part), cwd=str(part.parent))
        note.unlink(missing_ok=True)
    elif how == "cut":
        colour = colour or background(source)
        blue = int(colour[5:7], 16) > int(colour[3:5], 16)
        done = run("-vf", f"chromakey=0x{colour[1:]}:0.13:0.07,despill=type={'blue' if blue else 'green'},format=yuva420p", "-c:v", "libvpx-vp9", "-auto-alt-ref", "0", "-b:v", "0", "-crf", "24", "-row-mt", "1", "-cpu-used", "5", "-deadline", "realtime", "-c:a", "libopus", str(part))
    else:
        raise ReelError("That cannot be done to a video.")
    if done.returncode or not part.exists():
        part.unlink(missing_ok=True)
        raise ReelError("That did not work on this video. " + done.stderr.strip()[-160:])
    part.replace(target)


def background(source: Path) -> str:
    """The colour behind somebody: what most of the top corners and edges are."""
    from .project import ReelError
    r = Reader(str(source))
    f = r.get(.2)
    r.close()
    if f is None:
        raise ReelError("That video could not be read.")
    h, w = f.shape[:2]
    edge = np.concatenate([f[:h // 3, :w // 10].reshape(-1, 3), f[:h // 3, -w // 10:].reshape(-1, 3), f[:h // 16].reshape(-1, 3)])
    b, g, r_ = np.median(edge, 0).astype(int)
    if max(g, b) < 60 or max(g, b) < r_ * 1.25:
        raise ReelError("No green or blue screen was found behind the person.")
    return f"#{r_:02x}{g:02x}{b:02x}"
