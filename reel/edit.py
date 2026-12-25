"""The edit: shots in, one finished reel out. Moves, captions, labels, end card, voices, sounds and music.

What it follows is `edit` in reel.json:
  clips   {"shot": "1", "in": .3, "out": 3.8, "zoom": [1, 1.1], "center": [.5, .35], "captions": [["I said…", .5, 1.3]],
           "caption_y": .73, "label": "LAST CHRISTMAS", "voice": "tape", "mute": false, "look": "warm", "shake": [1.2]}
          {"card": {"lines": [...], "accent": "...", "small": [...], "button": "...", "note": "..."}, "seconds": 2.9, "snow": true}
          more for a clip: "speed" .25 to 4, "flip" true, "volume" 1, "bright"/"contrast"/"colour" 1, "fade_in"/"fade_out" seconds, "enter" how it comes in: dissolve, black, white, push, zoom
          {"picture": "house", "seconds": 3, "zoom": [1, 1.1]}   a still as a clip
  layers  {"text": "NINE MONTHS LATER", "from": [2, .3], "to": [2, 2], "x": .5, "y": .2, "size": 90, "color": "#ffffff", "back": "#121216"}
          {"picture": "logo", ..., "w": .4}   {"shot": "3", "in": 1.2, ..., "w": 1}   on top of the clips; "w" is the width, 1 fills the picture
  sounds  {"play": "bells", "at": [3, .2], "volume": .5}
  music   {"use": "sad", "from": 0, "to": [4, 0], "skip": 0, "volume": -28, "fade": [.4, .3]}   with "voice": true it is a recorded voice: louder, and music goes down under it
  export  {"size": 1080 or 720, "file": "best" or "small"}
Times inside a clip are seconds in the TAKE. A moment in the reel is a number of seconds, [clip number, seconds after it starts], or "end".
"""
from __future__ import annotations

import os
import re
import subprocess
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import config, effects, hear
from .effects import SR
from .project import SHAPES, ReelError, change, chosen, folder, inside, load, next_file

FPS = 24
_ramp = np.arange(256) / 255


def _curve(gamma: float, lift: float, gains=(1.0, 1.0, 1.0)) -> np.ndarray:
    base = (lift + (1 - lift) * _ramp ** gamma)[:, None] * np.array(gains)          # blue, green, red
    return np.clip(base * 255, 0, 255).astype(np.uint8).reshape(256, 1, 3)


LOOKS = {"none": None, "warm": _curve(.94, .008, (.97, 1.0, 1.02)), "bright": _curve(.84, .016), "cold": _curve(.95, .008, (1.04, 1.0, .97))}


# ---------------------------------------------------------------- first cut
def first_cut(name: str, say: Callable[[str], None] = lambda t: None) -> dict:
    """Listens to every chosen take and writes the whole edit: where each shot starts and stops, and every caption."""
    data, clips, notes = load(name), [], []
    for key, shot in data["shots"].items():
        if shot.get("voice_only"):
            continue
        path = chosen(name, "takes", key, shot.get("take"))
        if path is None:
            notes.append(f"Shot {key} has not been filmed.")
            continue
        say(f"Listening to {shot.get('title') or 'shot ' + key}")
        length = seconds_of(path)
        if shot.get("own"):
            clips += own_clips(key, path, length)
            continue
        clip = {"shot": key, "in": .15, "out": round(min(length - .1, 2.6), 2), "zoom": [1.0, 1.05], "center": [.5, .42], "captions": []}
        line = str(shot.get("say", "")).strip()
        if line:
            heard, voice = hear.words(path), hear.voiced(path)
            said = " ".join(w["word"] for w in heard)
            if hear.match(line, said) < .75:
                notes.append(f"Shot {key} should say '{line}' but '{said or 'nothing'}' was heard. Look at this take before using it.")
            placed = hear.place(line, heard, voice)
            clip["captions"] = hear.lines(placed)
            clip["in"] = round(max(0, placed[0]["from"] - .22), 2)
            clip["out"] = round(min(length - .04, placed[-1]["to"] + .55), 2)
        clip["caption_y"] = caption_place(path, (clip["in"] + clip["out"]) / 2)
        clips.append(clip)
    if not clips:
        raise ReelError("Nothing has been filmed yet, so there is nothing to cut.")

    def write(d):
        cards = [c for c in d["edit"]["clips"] if "card" in c]
        d["edit"]["clips"] = clips + cards
    change(name, write)
    return {"clips": len(clips), "notes": notes}


def own_clips(key: str, path: Path, length: float) -> list[dict]:
    """Something the person filmed: every stretch of talking becomes a clip, the silence between them is left out."""
    parts = hear.phrases(hear.words(path))
    if not parts:
        return [{"shot": key, "in": 0, "out": round(min(length, 6), 2), "captions": [], "look": "none"}]
    out, place = [], None
    for n, p in enumerate(parts):
        a = max(0, p[0]["from"] - .15, (parts[n - 1][-1]["to"] + p[0]["from"]) / 2 if n else 0)
        b = min(length, p[-1]["to"] + .28, (p[-1]["to"] + parts[n + 1][0]["from"]) / 2 if n + 1 < len(parts) else length)
        if b - a < .3:
            continue
        place = place or caption_place(path, (a + b) / 2)
        out.append({"shot": key, "in": round(a, 2), "out": round(b, 2), "captions": hear.lines(p), "caption_y": place, "look": "none", "zoom": [1.0, 1.0] if n % 2 == 0 else [1.12, 1.12], "center": [.5, .4]})
    return out


def seconds_of(path: Path) -> float:
    cap = cv2.VideoCapture(str(path))
    n, rate = cap.get(cv2.CAP_PROP_FRAME_COUNT), cap.get(cv2.CAP_PROP_FPS) or FPS
    cap.release()
    if n <= 0:
        raise ReelError(f"{path.name} could not be opened.")
    return n / rate


_faces = None


def faces(frame: np.ndarray) -> list[tuple[float, float, float, float]]:
    """Faces as parts of the picture: left, top, right, bottom."""
    global _faces
    if _faces is None:
        _faces = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    h, w = frame.shape[:2]
    k = 480 / max(h, w)
    grey = cv2.equalizeHist(cv2.cvtColor(cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY))
    gh, gw = grey.shape
    return [(x / gw, y / gh, (x + a) / gw, (y + b) / gh) for x, y, a, b in _faces.detectMultiScale(grey, 1.1, 7, minSize=(gw // 9, gw // 9))]


def caption_place(path: Path, when: float) -> float:
    """Low in the picture, but under the chin when a face is there and clear of the buttons apps draw at the bottom."""
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(when * FPS))
    ok, frame = cap.read()
    cap.release()
    chins = [b + .06 for _, _, _, b in faces(frame)] if ok else []
    return round(min(.80, max([.73, *[c for c in chins if c < .80]])), 3)


# ---------------------------------------------------------------- time
ENTRANCES = ("dissolve", "black", "white", "push", "zoom")
ENTER = .36          # seconds


def timeline(name: str, data: dict) -> tuple[list[dict], float]:
    """Every clip with its file, number of frames and place in the reel."""
    out, at = [], 0.0
    for n, c in enumerate(data["edit"]["clips"], 1):
        c = dict(c, number=n)
        c["speed"] = min(4.0, max(.25, float(c.get("speed") or 1)))
        if "card" in c:
            c["speed"], count = 1.0, round(float(c.get("seconds", 2.8)) * FPS)
        elif "picture" in c:
            path = chosen(name, "pictures", str(c["picture"]), c.get("pick") or data["pictures"].get(c["picture"], {}).get("pick"))
            if path is None:
                raise ReelError(f"Clip {n} shows the picture {c['picture']}, which has not been drawn yet.")
            c["speed"], c["still"], c["in"], c["out"] = 1.0, str(path), 0.0, max(.3, float(c.get("seconds", 3)))
            count = round(c["out"] * FPS)
        else:
            shot = data["shots"].get(c.get("shot"))
            if shot is None:
                raise ReelError(f"Clip {n} uses shot {c.get('shot')}, which does not exist.")
            path = chosen(name, "takes", c["shot"], c.get("take") or shot.get("take"))
            if path is None:
                raise ReelError(f"Shot {c['shot']} has not been filmed yet.")
            length = seconds_of(path)
            c["in"], c["out"] = max(0.0, float(c.get("in", 0))), min(length, float(c.get("out") or length))
            if c["out"] - c["in"] < .2:
                raise ReelError(f"Clip {n} is shorter than a fifth of a second.")
            c["file"], count = str(path), round((c["out"] - c["in"]) / c["speed"] * FPS)
        c["frames"], c["at"] = count, at
        if c.get("enter") in ENTRANCES and out:
            c["before"] = {k: v for k, v in out[-1].items() if k != "before"}
        at += count / FPS
        out.append(c)
    if not out:
        raise ReelError("The edit is empty. Run the first cut, or add clips.")
    return out, at


def moment(value, clips: list[dict], total: float) -> float:
    if value == "end":
        return total
    if isinstance(value, (list, tuple)):
        n = int(value[0])
        if not 1 <= n <= len(clips):
            raise ReelError(f"There is no clip number {n} to put a sound or music on.")
        return clips[n - 1]["at"] + float(value[1] if len(value) > 1 else 0)
    return float(value or 0)


# ---------------------------------------------------------------- picture
def ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def lay(frame: np.ndarray, layer: np.ndarray, x: float, y: float, alpha: float = 1.0) -> None:
    """Puts a small RGBA picture on the frame, in place. Only the part that is covered is touched."""
    x, y, (h, w), (H, W) = round(x), round(y), layer.shape[:2], frame.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if alpha <= 0 or x0 >= x1 or y0 >= y1:
        return
    part = layer[y0 - y:y1 - y, x0 - x:x1 - x]
    a = part[..., 3:].astype(np.float32) * (alpha / 255)
    under = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = (under + (part[..., 2::-1] - under) * a).astype(np.uint8)


def crop_empty(image: Image.Image) -> tuple[np.ndarray, int, int]:
    box = image.getbbox() or (0, 0, 1, 1)
    return np.asarray(image.crop(box)), box[0], box[1]


RIGHT_TO_LEFT = re.compile("[\u0590-\u08ff\ufb1d-\ufefc]")
OTHER_LETTERS = ("arialbd.ttf", "tahomabd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")


def font(size: float, text: str = "") -> ImageFont.FreeTypeFont:
    """Our own letters, or the computer's for Arabic and Hebrew, which ours do not have."""
    size = max(8, round(size))
    for name in OTHER_LETTERS if RIGHT_TO_LEFT.search(text) else ():
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.truetype(str(config.FONT), size)


def as_seen(text: str) -> str:
    """Letters in the order they are drawn. Arabic letters are joined and run from the right; everything else stays as it is."""
    if not RIGHT_TO_LEFT.search(text):
        return text
    import arabic_reshaper
    return " ".join(arabic_reshaper.reshape(w)[::-1] if RIGHT_TO_LEFT.search(w) else w for w in reversed(text.split()))


STYLES = ("plain", "light", "box", "one")          # plain; the spoken word lights up; it sits on a box; one word at a time


def caption_layer(text: str, W: int, unit: float, size: float, color: str, style: str = "plain", hot: int = -1, accent: str = "#ffd84d") -> tuple[np.ndarray, int, int]:
    """White letters with a soft dark edge. Long lines break in two rather than shrink out of reading size. `hot` is the word being said."""
    f, rows, now, back = font(size * unit, text), [], "", bool(RIGHT_TO_LEFT.search(text))
    for word in text.split():
        if now and f.getlength(as_seen(now + " " + word)) > W * .88:
            rows.append(now)
            now = word
        else:
            now = (now + " " + word).strip()
    rows.append(now)
    step, pad = round(size * unit * 1.18), round(40 * unit)
    image = Image.new("RGBA", (W, step * len(rows) + pad * 2), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    for n, row in enumerate(rows):
        pen.text((W / 2, pad + step * (n + .5) + 4 * unit), as_seen(row), font=f, fill=(0, 0, 0, 235), anchor="mm", stroke_width=round(9 * unit), stroke_fill=(0, 0, 0, 235))
    image = image.filter(ImageFilter.GaussianBlur(9 * unit))
    image.alpha_composite(image)
    pen = ImageDraw.Draw(image)
    count = 0
    for n, row in enumerate(rows):
        x, y = (W + (1 if back else -1) * f.getlength(as_seen(row))) / 2, pad + step * (n + .5)
        for word in row.split():
            on, seen = count == hot and style in ("light", "box"), as_seen(word)
            wide = f.getlength(seen)
            x -= wide if back else 0
            if on and style == "box":
                pen.rounded_rectangle((x - 8 * unit, y - step * .46, x + wide + 8 * unit, y + step * .46), 13 * unit, fill=accent)
            pen.text((x, y), seen, font=f, fill=(readable(accent) if style == "box" else accent) if on else color, anchor="lm")
            x += -f.getlength(" ") if back else f.getlength(word + " ")
            count += 1
    layer, x, y = crop_empty(image)
    return layer, x, y - image.height // 2


def readable(color: str) -> str:
    """Dark or white letters, whichever can be read on this colour."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#121216" if .3 * r + .59 * g + .11 * b > 140 else "#ffffff"


def caption_steps(c: dict, W: int, unit: float, style: dict) -> list[tuple]:
    """Every picture of every caption, with the seconds in the clip it is on screen."""
    look, size = style.get("style", "plain"), float(c.get("caption_size") or style.get("size", 80))
    look, color, accent, out = look if look in STYLES else "plain", style.get("color", "#ffffff"), style.get("accent", "#ffd84d"), []
    for cap in c.get("captions", []):
        text, a, b = cap[0], float(cap[1]) - c["in"], float(cap[2]) - c["in"]
        said, when = text.split(), [s - c["in"] for s in hear.starts(cap)]
        if look == "plain" or not said:
            out.append((caption_layer(text, W, unit, size, color), a, b, True))
            continue
        for n, word in enumerate(said):
            begin, end = (a if n == 0 else when[n]), (when[n + 1] if n + 1 < len(said) else b)
            layer = caption_layer(word, W, unit, size * 1.4, accent if n % 2 else color) if look == "one" else caption_layer(text, W, unit, size, color, look, n, accent)
            out.append((layer, begin, end, n == 0 or look == "one"))
    return out


def label_layer(text: str, unit: float) -> np.ndarray:
    f, text = font(56 * unit, text), as_seen(text)
    w, h = int(f.getlength(text) + 80 * unit), int(108 * unit)
    image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((0, 0, w - 1, h - 1), 24 * unit, fill=(255, 255, 255, 246))
    pen.text((w / 2, h / 2), text, font=f, fill=(18, 18, 22, 255), anchor="mm")
    return np.asarray(image)


def _noise(shape: tuple[int, int], seed: int) -> list[np.ndarray]:
    """A little film grain: six sheets, used in turn."""
    rng, (h, w) = np.random.default_rng(seed), shape
    return [cv2.resize(rng.normal(0, 3.0, (h // 2, w // 2)).astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR).astype(np.int8)[..., None].repeat(3, 2) for _ in range(6)]


def shot_frames(c: dict, W: int, H: int):
    cap = cv2.VideoCapture(c["file"]) if "file" in c else None
    if cap:
        cap.set(cv2.CAP_PROP_POS_FRAMES, round(c["in"] * FPS))
    tune = tuning(c)
    look, last, unit, speed, at = LOOKS.get(c.get("look", "none" if "still" in c else "warm")), None if cap else picture(c["still"]), min(W, H) / 1080, c.get("speed", 1.0), -1
    zoom = c.get("zoom") or [1.0, 1.0]
    if not isinstance(zoom, (list, tuple)):
        zoom = [zoom, zoom]
    cx, cy = c.get("center") or (.5, .45)
    for i in range(c["frames"]):
        while cap and at < int(i * speed + 1e-6):          # faster skips pictures, slower shows one twice
            ok, f = cap.read()
            last, at = (cv2.flip(f, 1) if c.get("flip") else f) if ok else last, at + 1
        if last is None:
            raise ReelError(f"{Path(c['file']).name} could not be read.")
        k, now = i / max(1, c["frames"] - 1), c["in"] + i / FPS * speed
        z = max(1.0, zoom[0] + (zoom[1] - zoom[0]) * k)
        h, w = last.shape[:2]
        ch = h / z
        cw = ch * W / H
        if cw > w:
            cw, ch = w, w * H / W
        x, y = np.clip(cx * w - cw / 2, 0, w - cw), np.clip(cy * h - ch / 2, 0, h - ch)
        jolt = sum(16 * unit * np.exp(-(now - s) / .05) * np.cos((now - s) * 90) for s in c.get("shake", []) if now >= s)
        m = np.float32([[W / cw, 0, -x * W / cw], [0, H / ch, -y * H / ch + jolt]])
        o = cv2.warpAffine(last, m, (W, H), flags=cv2.INTER_CUBIC if unit > .7 else cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
        o = cv2.addWeighted(o, 1.28, cv2.GaussianBlur(o, (0, 0), 1.8 * unit), -.28, 0)
        o = o if look is None else cv2.LUT(o, look)
        yield o if tune is None else tune(o)
    if cap:
        cap.release()


def tuning(c: dict) -> Callable[[np.ndarray], np.ndarray] | None:
    """Brightness, contrast and strength of colour, 1 is as it is. The same sums a browser makes, so the preview is right."""
    bright, contrast, colour = (float(c.get(k) or 1) for k in ("bright", "contrast", "colour"))
    if bright == contrast == colour == 1:
        return None
    table = np.clip((np.clip(np.arange(256) / 255 * bright, 0, 1) - .5) * contrast + .5, 0, 1)
    table, weight = (table * 255).round().astype(np.uint8), np.float32([.072, .715, .213])          # blue, green, red
    mix = np.eye(3, dtype=np.float32) * colour + np.tile(weight * (1 - colour), (3, 1))
    return lambda f: cv2.LUT(f, table) if colour == 1 else cv2.transform(cv2.LUT(f, table), mix)


def picture(path: str) -> np.ndarray:
    """A still, without its see-through parts."""
    image = Image.open(path).convert("RGB")
    return np.asarray(image)[..., ::-1].copy()


def last_frame(c: dict, W: int, H: int, here: Path) -> np.ndarray:
    """What was on screen just before a cut."""
    if "card" in c:
        *_, f = card_frames(c, W, H, here)
        return f
    z = c.get("zoom") or [1.0, 1.0]
    z = z[-1] if isinstance(z, (list, tuple)) else z
    return next(shot_frames({**c, "in": max(c["in"], c["out"] - 2 / FPS * c.get("speed", 1)), "frames": 1, "zoom": [z, z]}, W, H)).copy()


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
    z = 1 + .3 * (1 - ease(k))
    m = np.float32([[z, 0, W / 2 * (1 - z)], [0, z, H / 2 * (1 - z)]])
    return cv2.addWeighted(cv2.warpAffine(f, m, (W, H), borderMode=cv2.BORDER_REPLICATE), min(1, k * 2), before, max(0, 1 - k * 2), 0)


def text_layer(o: dict, W: int, unit: float) -> np.ndarray:
    """A title: as many lines as were typed, on a colour or with a soft dark edge."""
    size, rows, letters = float(o.get("size", 90)) * unit, [as_seen(r) for r in str(o["text"]).split("\n")], str(o["text"])
    f = font(size, letters)
    widest = max(f.getlength(r) for r in rows) or 1
    if widest > W * .94:          # never wider than the picture
        size *= W * .94 / widest
        f = font(size, letters)
    step, pad, back = round(size * 1.18), round((26 if o.get("back") else 40) * unit), o.get("back")
    w, h = int(max(f.getlength(r) for r in rows)) + pad * 2, step * len(rows) + pad * 2
    image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    if back:
        pen.rounded_rectangle((0, round(pad * .45), w - 1, h - 1 - round(pad * .45)), 20 * unit, fill=back)
    else:
        for n, row in enumerate(rows):
            pen.text((w / 2, pad + step * (n + .5) + 4 * unit), row, font=f, fill=(0, 0, 0, 220), anchor="mm", stroke_width=round(8 * unit), stroke_fill=(0, 0, 0, 220))
        image = image.filter(ImageFilter.GaussianBlur(9 * unit))
        image.alpha_composite(image)
        pen = ImageDraw.Draw(image)
    for n, row in enumerate(rows):
        pen.text((w / 2, pad + step * (n + .5)), row, font=f, fill=o.get("color", "#ffffff"), anchor="mm")
    return np.asarray(image)


def layers(name: str, data: dict, clips: list[dict], total: float) -> list[dict]:
    """Everything that lies on top of the clips, with the seconds it is there."""
    out = []
    for o in data["edit"].get("layers", []):
        o = dict(o, a=moment(o.get("from", 0), clips, total), b=moment(o.get("to", "end"), clips, total))
        if o.get("text"):
            pass
        elif o.get("picture"):
            path = chosen(name, "pictures", str(o["picture"]), data["pictures"].get(o["picture"], {}).get("pick"))
            if path is None:
                raise ReelError(f"The picture {o['picture']}, which lies on top, has not been drawn yet.")
            o["file"] = str(path)
        elif o.get("shot"):
            path = chosen(name, "takes", str(o["shot"]), data["shots"].get(o["shot"], {}).get("take"))
            if path is None:
                raise ReelError(f"The shot {o['shot']}, which lies on top, has not been filmed yet.")
            o["file"] = str(path)
        else:
            continue
        out.append(o)
    return out


class Layer:
    """One thing on top, ready to be laid on the pictures of one clip."""

    def __init__(self, o: dict, begin: float, W: int, H: int, unit: float) -> None:
        self.o, self.W, self.H, self.video, self.at, self.image = o, W, H, None, -1, None
        w = float(o.get("w", .4))
        self.full, self.w = w >= 1, max(8, round(W * w))
        if o.get("text"):
            self.image = text_layer(o, W, unit)
        elif o.get("picture"):
            image = Image.open(o["file"]).convert("RGBA")
            self.image = self.fit(np.asarray(image))
        else:
            self.video = cv2.VideoCapture(o["file"])
            self.first = round((float(o.get("in", 0)) + max(0.0, begin - o["a"])) * FPS)
            self.video.set(cv2.CAP_PROP_POS_FRAMES, self.first)

    def fit(self, image: np.ndarray) -> np.ndarray:
        h, w = image.shape[:2]
        if not self.full:
            return cv2.resize(image, (self.w, max(1, round(h * self.w / w))), interpolation=cv2.INTER_AREA)
        s = max(self.W / w, self.H / h)
        big = cv2.resize(image, (max(self.W, round(w * s)), max(self.H, round(h * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        y, x = (big.shape[0] - self.H) // 2, (big.shape[1] - self.W) // 2
        return big[y:y + self.H, x:x + self.W]

    def put(self, f: np.ndarray, t: float) -> None:
        if not self.o["a"] <= t + 1e-6 < self.o["b"]:
            return
        if self.video:
            while self.at < round((max(0.0, t - self.o["a"]) + float(self.o.get("in", 0))) * FPS) - self.first:
                ok, g = self.video.read()
                self.at += 1
                if ok:
                    self.image = self.fit(np.dstack([g[..., ::-1], np.full(g.shape[:2], 255, np.uint8)]))
            if self.image is None:
                return
        h, w = self.image.shape[:2]
        k = 1.0 if self.full else ease((t - self.o["a"]) / .16)
        x, y = (0, 0) if self.full else (self.W * float(self.o.get("x", .5)) - w / 2, self.H * float(self.o.get("y", .3)) - h / 2 + 18 * self.W / 1080 * (1 - k))
        lay(f, self.image, x, y, float(self.o.get("opacity", 1)) * min(1, .25 + k))


def hexed(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def card_frames(c: dict, W: int, H: int, here: Path):
    """The end card: a few short lines that arrive one after another, always readable by the first second."""
    card, unit = c["card"], min(W, H) / 1080
    back, text, accent = (hexed(card.get(k, d)) for k, d in (("back", "#0b0d12"), ("text", "#ffffff"), ("color", "#ffb000")))
    parts, y = [], 0.0

    def row(words: str, size: float, color, delay: float, gap: float, plate=None):
        nonlocal y
        letters, words = words, as_seen(words)
        f = font(size * unit, letters)
        while f.getlength(words) > W * .86 and size > 24:
            size -= 2
            f = font(size * unit, letters)
        w, h = int(f.getlength(words) + 4), int(size * unit * 1.3)
        if plate:
            w, h = w + int(96 * unit), int(size * unit * 2.2)
        image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        pen = ImageDraw.Draw(image)
        if plate:
            pen.rounded_rectangle((0, 0, w - 1, h - 1), 26 * unit, fill=(*plate, 255))
        pen.text((w / 2, h / 2), words, font=f, fill=(*color, 255), anchor="mm")
        parts.append((np.asarray(image), y, delay))
        y += h + gap * unit

    if card.get("logo"):
        path = inside(here, card["logo"])
        if path is None:
            raise ReelError("The logo of the end card must be a picture inside the reel's own folder.")
        logo = Image.open(path).convert("RGBA")
        logo.thumbnail((int(560 * unit), int(200 * unit)), Image.LANCZOS)
        parts.append((np.asarray(logo), y, 0))
        y += logo.height + 64 * unit
    for line in card.get("lines", []):
        row(line, 104, text, .0, 2)
    if card.get("accent"):
        row(card["accent"], 104, accent, .22, 34)
    for line in card.get("small", []):
        row(line, 46, text, .5, 0)
    if card.get("button"):
        y += 40 * unit
        dark = sum(accent) > 380
        row(card["button"], 50, (15, 15, 18) if dark else (255, 255, 255), .62, 22, plate=accent)
    if card.get("note"):
        row(card["note"], 28, tuple(int(a * .6 + b * .4) for a, b in zip(text, back)), .7, 0)
    top = (H * .94 - y) / 2
    glow = np.exp(-((np.arange(H) / H - .32) / .34) ** 2)[:, None, None] * 26
    base = np.clip(np.full((H, W, 3), back[::-1], np.float32) + glow * np.array(accent[::-1]) / 255, 0, 255).astype(np.uint8)
    flakes = np.random.default_rng(5).random((80, 4)) if c.get("snow") else []
    for i in range(c["frames"]):
        q, o = i / FPS, base.copy()
        for x, fy, v, r in flakes:
            px, py = (x * W + 40 * unit * np.sin(q * .8 + r * 9)) % W, (fy * H + q * (90 + 150 * v) * unit) % H
            if not (W * .07 < px < W * .93 and top - 20 < py < top + y + 20):          # never over the words
                cv2.circle(o, (int(px), int(py)), max(1, int((4 + 9 * r) * unit)), (200, 200, 200), -1, cv2.LINE_AA)
        for layer, py, delay in parts:
            k = ease((q - delay) / .35 + .02)
            lay(o, layer, (W - layer.shape[1]) / 2, top + py + (1 - k) * 40 * unit, k)
        yield o


def piece(job: tuple) -> int:
    """Makes one clip. Runs in its own process, so several are made side by side."""
    c, W, H, here, out, style, draft, top, small = job
    cv2.setNumThreads(1)
    unit, here = min(W, H) / 1080, Path(here)
    pipe = subprocess.Popen([hear.FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                             "-preset", "ultrafast" if draft else "fast", "-crf", "24" if draft else "21" if small else "15", "-pix_fmt", "yuv420p", "-threads", "2", out], stdin=subprocess.PIPE)
    grain = _noise((H, W), c["number"])
    caps = [] if "card" in c else [(layer, a / c["speed"], b / c["speed"], arrives) for layer, a, b, arrives in caption_steps(c, W, unit, style)]
    long, over = c["frames"] / FPS, [Layer(o, c["at"], W, H, unit) for o in top if o["a"] < c["at"] + c["frames"] / FPS and o["b"] > c["at"]]
    before = last_frame(c["before"], W, H, here) if "before" in c else None
    fade_in, fade_out = float(c.get("fade_in") or 0), float(c.get("fade_out") or 0)
    label = label_layer(c["label"], unit) if c.get("label") else None
    cy = float(c.get("caption_y") or style.get("y", .73)) * H
    try:
        for i, f in enumerate(card_frames(c, W, H, here) if "card" in c else shot_frames(c, W, H)):
            q = i / FPS
            if "card" not in c:
                f = cv2.add(f, grain[i % 6], dtype=cv2.CV_8U)
            if before is not None and q < ENTER:
                f = enter(c["enter"], before, f, q / ENTER)
            dim = min(1.0, q / fade_in if fade_in else 1.0, (long - q) / fade_out if fade_out else 1.0)
            if dim < 1:
                f = cv2.convertScaleAbs(f, alpha=max(0.0, dim))
            for o in over:
                f = f if f.flags.writeable else f.copy()
                o.put(f, c["at"] + q)
            if label is not None:
                lay(f, label, (W - label.shape[1]) / 2, H * float(c.get("label_y", .125)) - 24 * unit * (1 - ease(q / .14)), 1)
            for (layer, x, dy), a, b, arrives in caps:
                if a <= q + .02 < b:
                    lay(f, layer, x, cy + dy + (14 * unit * (1 - ease((q - a) / .12)) if arrives else 0))
            pipe.stdin.write(f.tobytes())
    finally:
        pipe.stdin.close()
        pipe.wait()
    if pipe.returncode:
        raise ReelError(f"Clip {c['number']} could not be saved.")
    return c["number"]


# ---------------------------------------------------------------- sound
def tempo(x: np.ndarray, speed: float) -> np.ndarray:
    """Faster or slower with the voice at its own height."""
    steps = []
    while speed < .5:
        steps, speed = steps + ["atempo=0.5"], speed / .5
    raw = subprocess.run([hear.FFMPEG, "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", ",".join([*steps, f"atempo={speed:.4f}"]), "-f", "f32le", "-"],
                         input=x.astype(np.float32).tobytes(), capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def mix(name: str, data: dict, clips: list[dict], total: float) -> np.ndarray:
    n = int(total * SR) + SR
    out, talk = np.zeros(n, np.float32), np.zeros(n, np.float32)

    def put(x, when, gain=1.0, voice=False):
        i = int(when * SR)
        x = np.asarray(x[max(0, -i):], np.float32) * gain
        i = max(0, i)
        x = x[:max(0, n - i)]
        out[i:i + len(x)] += x
        if voice:
            talk[i:i + len(x)] += np.abs(x)

    voices = {}
    for c in clips:
        if "file" not in c or c.get("mute"):
            continue
        x = voices.setdefault(c["file"], effects.level(hear.sound(c["file"])))
        y = x[int(c["in"] * SR):int(c["out"] * SR)].copy()
        if c.get("voice") in effects.VOICES and len(y):
            y = effects.VOICES[c["voice"]](y)
        for a, b in c.get("quiet", []):          # a noise the model added between the words
            y[max(0, int((a - c["in"]) * SR)):max(0, int((b - c["in"]) * SR))] *= .05
        if c["speed"] != 1 and len(y):
            y = tempo(y, c["speed"])
        y = y[:int(c["frames"] / FPS * SR)]
        for key, turn in (("fade_in", False), ("fade_out", True)):
            k = min(int(float(c.get(key) or 0) * SR), len(y))
            if k:
                ramp = np.linspace(0, 1, k)
                y[-k if turn else 0:None if turn else k] *= ramp[::-1] if turn else ramp
        edge = min(int(.03 * SR), len(y) // 2)
        if edge:
            y[:edge] *= np.linspace(0, 1, edge)
            y[-edge:] *= np.linspace(1, 0, edge)
        put(y, c["at"], float(c.get("volume", 1)), True)
    for v in data["edit"].get("voices", []):          # a voice over the picture, taken from any shot
        shot = data["shots"].get(v.get("shot"), {})
        path = chosen(name, "takes", str(v.get("shot", "")), v.get("take") or shot.get("take"))
        if path is None:
            raise ReelError(f"The voice uses shot {v.get('shot')}, which has not been filmed.")
        x = effects.level(hear.sound(path))
        y = x[int(float(v.get("in", 0)) * SR):int(float(v.get("out", 99)) * SR)].copy()
        y = effects.VOICES[v["voice"]](y) if v.get("voice") in effects.VOICES and len(y) else y
        put(y, moment(v.get("at", 0), clips, total), float(v.get("volume", 1)), True)
    for s in data["edit"]["sounds"]:
        make = effects.SOUNDS.get(s.get("play"))
        if make is None:
            raise ReelError(f"There is no sound called {s.get('play')}. Choose from: {', '.join(effects.SOUNDS)}.")
        put(make(), moment(s.get("at", 0), clips, total), float(s.get("volume", 1)))
    out += effects.band(np.random.default_rng(3).normal(0, 1, n), 90, 1400) * .005          # one quiet room under everything, so cuts do not jump
    for m in data["edit"]["music"]:          # a voice somebody recorded
        if m.get("voice"):
            path = chosen(name, "music", m.get("use", ""), data["music"].get(m.get("use"), {}).get("pick"))
            if path is None:
                raise ReelError(f"The recording {m.get('use')} is not here.")
            a, b = moment(m.get("from", 0), clips, total), moment(m.get("to", "end"), clips, total)
            put(effects.level(hear.sound(path)[int(float(m.get("skip", 0)) * SR):], float(m.get("volume", -19)))[:max(0, int((b - a) * SR))], a, 1.0, True)
    duck = effects.smooth((effects.smooth(talk, .05) > .006).astype(np.float32), .3)
    for m in data["edit"]["music"]:
        if m.get("voice"):
            continue
        path = chosen(name, "music", m.get("use", ""), data["music"].get(m.get("use"), {}).get("pick"))
        if path is None:
            raise ReelError(f"The music {m.get('use')} has not been made yet.")
        a, b = moment(m.get("from", 0), clips, total), moment(m.get("to", "end"), clips, total)
        x = effects.level(hear.sound(path)[int(float(m.get("skip", 0)) * SR):], float(m.get("volume", -28)))[:max(0, int((b - a) * SR))]
        fi, fo = (min(int(float(v) * SR), len(x) // 2) for v in (m.get("fade") or [.05, .3]))
        if fi:
            x[:fi] *= np.linspace(0, 1, fi)
        if fo:
            x[-fo:] *= np.linspace(1, 0, fo)
        i = int(a * SR)
        x = x[:max(0, n - i)]
        out[i:i + len(x)] += x * (1 - .5 * duck[i:i + len(x)]).astype(np.float32)
    out = out[:int(total * SR)]
    tail = min(int(.25 * SR), len(out))
    out[-tail:] *= np.linspace(1, 0, tail)
    return np.tanh(out * 1.05) / 1.05


# ---------------------------------------------------------------- all together
def render(name: str, draft: bool = False, say: Callable[[str], None] = lambda t: None, stopped: Callable[[], bool] = lambda: False) -> Path:
    data = load(name)
    clips, total = timeline(name, data)
    W, H = SHAPES[data["shape"]]
    export = data["edit"].get("export") or {}
    if draft:
        W, H = W // 2, H // 2
    elif int(export.get("size") or 1080) == 720:
        W, H = W * 2 // 3, H * 2 // 3
    here, top, small = folder(name), layers(name, data, clips, total), export.get("file") == "small"
    work = here / "cut" / "_parts"
    work.mkdir(parents=True, exist_ok=True)
    say("Mixing the sound")
    sound = mix(name, data, clips, total)
    jobs = [(c, W, H, str(here), str(work / f"{c['number']:03d}.mp4"), data["edit"].get("caption", {}), draft, top, small) for c in clips]
    done = 0
    say(f"Making {len(clips)} clips")
    with ProcessPoolExecutor(max(1, min(4, (os.cpu_count() or 4) // 3))) as pool:
        for _ in pool.map(piece, sorted(jobs, key=lambda j: -j[0]["frames"])):
            done += 1
            say(f"Clip {done} of {len(clips)}")
            if stopped():
                pool.shutdown(cancel_futures=True)
                raise ReelError("Stopped.")
    listing = work / "list.txt"
    listing.write_text("".join(f"file '{c['number']:03d}.mp4'\n" for c in clips), encoding="utf-8")
    target = next_file(name, "cut", "draft" if draft else "reel", ".mp4")
    say("Putting it together")
    made = subprocess.run([hear.FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                           "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.2:LRA=9", "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "256k",
                           "-movflags", "+faststart", "-map_metadata", "-1", "-shortest", str(target)], input=sound.astype(np.float32).tobytes(), capture_output=True)
    if made.returncode:
        raise ReelError("The reel could not be put together: " + made.stderr.decode("utf-8", "replace")[-300:])
    for c in clips:
        (work / f"{c['number']:03d}.mp4").unlink(missing_ok=True)
    return target


# ---------------------------------------------------------------- around the film
def subtitles(name: str) -> str:
    """The captions as an .srt file, for YouTube and players."""
    clock = lambda s: f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d},{int(round(s % 1 * 1000)) % 1000:03d}"
    out = []
    for c in timeline(name, load(name))[0]:
        for text, a, b, *_ in c.get("captions", []) if "card" not in c else []:
            begin, end = (c["at"] + (min(max(float(t), c["in"]), c["out"]) - c["in"]) / c["speed"] for t in (a, b))
            if end > begin:
                out.append(f"{len(out) + 1}\n{clock(begin)} --> {clock(end)}\n{text}\n")
    return "\n".join(out)


def still_of(path: Path, at: float) -> bytes:
    """One picture of a finished video, for a cover."""
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(at * FPS)))
    ok, f = cap.read()
    cap.release()
    if not ok:
        raise ReelError("That moment is not in the video.")
    return cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 94])[1].tobytes()


@lru_cache(maxsize=200)
def loudness_of(path: Path, changed: float) -> list[int]:
    """0 to 99, twenty times a second. `changed` only makes a new version of the file count as new."""
    x, step = np.abs(hear.sound(path)), SR // 20
    x = x[:len(x) // step * step].reshape(-1, step).max(1) if len(x) >= step else np.zeros(1)
    return [int(v) for v in np.clip(np.sqrt(x) * 100, 0, 99)]


def captions_of(name: str, shot: str, take, begin: float, end: float) -> list[list]:
    data = load(name)
    plan = data["shots"].get(shot, {})
    path = chosen(name, "takes", shot, take or plan.get("take")) if plan else None
    if path is None:
        raise ReelError("That shot has not been filmed yet.")
    heard, line = hear.words(path), str(plan.get("say", "")).strip()
    if line:
        captions = hear.lines(hear.place(line, heard, hear.voiced(path)))
    else:
        captions = [k for said in hear.phrases(heard) for k in hear.lines(said)]
    return [k for k in captions if k[2] > begin + .05 and k[1] < end - .05]
