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
import subprocess
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from functools import lru_cache
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import computer, effects, follow, hear, letters, looks, motion
from .effects import SR
from .motion import ENTER, ENTRANCES, Reader, between, ease, enter
from .project import SHAPES, ReelError, change, chosen, folder, inside, load, next_file

FPS = 24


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
            mine = own_clips(key, path, length)
            if follow_them(path, mine, SHAPES[data["shape"]]):
                say(f"Finding who talks in {shot.get('title') or 'shot ' + key}")
                follow.clips(path, mine, SHAPES[data["shape"]])
                lift_captions(path, mine, SHAPES[data["shape"]])
            clips += mine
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


def own_clips(key: str, path: Path, length: float, heard: list[dict] | None = None) -> list[dict]:
    """Something the person filmed: every stretch of talking becomes a clip, the silence between them is left out. `heard` when the words are known already."""
    parts = hear.phrases(hear.words(path) if heard is None else heard)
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


def follow_them(path: Path, clips: list[dict], shape: tuple[int, int]) -> bool:
    """A video that is wider than the film loses its sides, so somebody has to choose what stays."""
    cap = cv2.VideoCapture(str(path))
    w, h = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    cap.release()
    return bool(h) and w / h > shape[0] / shape[1] * 1.15


def follow_wanted(name: str, say: Callable[[str], None] = lambda t: None, stopped: Callable[[], bool] = lambda: False) -> dict:
    """Every clip that asked for it (`"follow": true`) gets its frame moved to whoever talks."""
    data = load(name)
    asked = [c for c in data["edit"]["clips"] if c.get("follow") and c.get("shot")]
    found, shape = 0, SHAPES[data["shape"]]
    for shot, take in dict.fromkeys((c["shot"], c.get("take")) for c in asked):
        path = chosen(name, "takes", shot, take or data["shots"].get(shot, {}).get("take"))
        if path is None:
            continue
        say(f"Finding who talks in {data['shots'][shot].get('title') or 'shot ' + shot}")
        mine = [c for c in asked if (c["shot"], c.get("take")) == (shot, take)]
        length = seconds_of(path)
        for c in mine:
            c["in"], c["out"] = float(c.get("in") or 0), min(length, float(c.get("out") or length))
        found += follow.clips(path, mine, shape, stopped)
        if stopped():
            raise ReelError("Stopped.")
        lift_captions(path, [c for c in mine if c.get("captions")], shape)
    new = {(c["shot"], c.get("take"), round(c["in"], 2), round(c["out"], 2)): c for c in asked}

    def write(d: dict) -> None:
        for c in d["edit"]["clips"]:
            if not c.pop("follow", None):
                continue
            n = next((v for k, v in new.items() if k[:2] == (c.get("shot"), c.get("take")) and abs(k[2] - float(c.get("in") or 0)) < .02 and (not c.get("out") or abs(k[3] - float(c["out"])) < .02)), None)
            if n:          # the clip may have been changed in the meantime in every other way
                for k in ("keys", "zoom", "center", "fit", "caption_y"):
                    c.pop(k, None) if k != "caption_y" else None
                    if k in n:
                        c[k] = n[k]
    change(name, write)
    return {"clips": len(asked), "faces": found}


def lift_captions(path: Path, clips: list[dict], shape: tuple[int, int]) -> None:
    """Captions under the chin of whoever is shown, now that the frame is somewhere else."""
    for c in clips:
        if c.get("fit") == "whole":
            c["caption_y"] = .76
            continue
        try:
            f = next(shot_frames({**c, "file": str(path), "in": (c["in"] + c["out"]) / 2, "frames": 1, "rate": FPS}, shape[0] // 3, shape[1] // 3))
        except StopIteration:
            continue
        chins = [b + .05 for _, _, _, b in faces(f)]
        c["caption_y"] = round(min(.80, max([.70, *[y for y in chins if y < .80]])), 3)


def seconds_of(path: Path) -> float:
    cap = cv2.VideoCapture(str(path))
    n, rate = cap.get(cv2.CAP_PROP_FRAME_COUNT), cap.get(cv2.CAP_PROP_FPS) or FPS
    cap.release()
    if n <= 0:
        raise ReelError(f"{path.name} could not be opened.")
    return n / rate


def faces(frame: np.ndarray) -> list[tuple[float, float, float, float]]:
    """Faces as parts of the picture: left, top, right, bottom. Small ones far behind do not count."""
    h, w = frame.shape[:2]
    return [(f["x"] - f["w"] / 2, f["y"] - f["h"] / 2, f["x"] + f["w"] / 2, f["y"] + f["h"] / 2) for f in follow.find(frame) if f["w"] * w > .09 * min(h, w)]


def caption_place(path: Path, when: float) -> float:
    """Low in the picture, but under the chin when a face is there and clear of the buttons apps draw at the bottom."""
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(when * (cap.get(cv2.CAP_PROP_FPS) or FPS)))
    ok, frame = cap.read()
    cap.release()
    chins = [b + .06 for _, _, _, b in faces(frame)] if ok else []
    return round(min(.80, max([.73, *[c for c in chins if c < .80]])), 3)


# ---------------------------------------------------------------- time


def rate_of(data: dict) -> int:
    """Pictures a second in the finished film: 24, 30 or 60."""
    rate = int(data["edit"].get("fps") or FPS)
    return rate if rate in (24, 30, 60) else FPS


def timeline(name: str, data: dict) -> tuple[list[dict], float]:
    """Every clip with its file, number of frames and place in the reel."""
    out, at, rate = [], 0.0, rate_of(data)
    for n, c in enumerate(data["edit"]["clips"], 1):
        c = {k: v for k, v in c.items() if k not in ("file", "still", "before")}          # which file is read is decided here, never by the plan
        c.update(number=n, rate=rate)
        c["speed"] = min(4.0, max(.25, float(c.get("speed") or 1)))
        if "card" in c:
            c["speed"], count = 1.0, round(float(c.get("seconds", 2.8)) * rate)
        elif "picture" in c:
            path = chosen(name, "pictures", str(c["picture"]), c.get("pick") or data["pictures"].get(c["picture"], {}).get("pick"))
            if path is None:
                raise ReelError(f"Clip {n} shows the picture {c['picture']}, which has not been drawn yet.")
            c["speed"], c["still"], c["in"], c["out"] = 1.0, str(path), 0.0, max(.3, float(c.get("seconds", 3)))
            count = round(c["out"] * rate)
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
            c["file"], count = str(path), round((c["out"] - c["in"]) / c["speed"] * rate)
        c["frames"], c["at"] = count, at
        if c.get("enter") in ENTRANCES and out:
            c["before"] = {k: v for k, v in out[-1].items() if k != "before"}
        at += count / rate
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
def lay(frame: np.ndarray, layer: np.ndarray, x: float, y: float, alpha: float = 1.0, how: str = "") -> None:
    """Puts a small RGBA picture on the frame, in place. Only the part that is covered is touched."""
    x, y, (h, w), (H, W) = round(x), round(y), layer.shape[:2], frame.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if alpha <= 0 or x0 >= x1 or y0 >= y1:
        return
    part = layer[y0 - y:y1 - y, x0 - x:x1 - x]
    a = part[..., 3:].astype(np.float32) * (alpha / 255)
    under = frame[y0:y1, x0:x1].astype(np.float32)
    over = part[..., 2::-1].astype(np.float32)
    frame[y0:y1, x0:x1] = (under + ((motion.blend(under, over, how) if how else over) - under) * a).astype(np.uint8)


def caption_steps(c: dict, W: int, unit: float, style: dict) -> list[tuple]:
    """Every picture of every caption, with the seconds in the clip it is on screen."""
    look, size, out = style.get("style", "plain"), float(c.get("caption_size") or style.get("size", 80)), []
    look = look if look in letters.STYLES else "plain"
    for cap in c.get("captions", []):
        text, a, b = cap[0], float(cap[1]) - c["in"], float(cap[2]) - c["in"]
        said, when = text.split(), [s - c["in"] for s in hear.starts(cap)]
        if look == "plain" or not said:
            out.append((letters.caption_layer(text, W, unit, size, style), a, b, True))
            continue
        for n, word in enumerate(said):
            begin, end = (a if n == 0 else when[n]), (when[n + 1] if n + 1 < len(said) else b)
            one = {**style, "color": style.get("accent", "#ffd84d") if n % 2 else style.get("color", "#ffffff")}
            out.append((letters.caption_layer(word, W, unit, size * 1.4, one) if look == "one" else letters.caption_layer(text, W, unit, size, style, n), begin, end, n == 0 or look == "one"))
    return out


def _noise(shape: tuple[int, int], seed: int) -> list[np.ndarray]:
    """A little film grain: six sheets, used in turn."""
    rng, (h, w) = np.random.default_rng(seed), shape
    return [cv2.resize(rng.normal(0, 3.0, (h // 2, w // 2)).astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR).astype(np.int8)[..., None].repeat(3, 2) for _ in range(6)]


def shot_frames(c: dict, W: int, H: int):
    video, still, unit = (Reader(c["file"], c["in"]) if "file" in c else None), None if "file" in c else picture(c["still"]), min(W, H) / 1080
    tune, speed, rate = looks.apply(c), c.get("speed", 1.0), c.get("rate", FPS)
    zoom, special, power = c.get("zoom") or [1.0, 1.0], c.get("effect"), float(c.get("effect_power", .6))
    if not isinstance(zoom, (list, tuple)):
        zoom = [zoom, zoom]
    middle = c.get("center") or (.5, .45)
    rests = not c.get("shake") and (all(k[1:] == c["keys"][0][1:] for k in c["keys"]) if c.get("keys") else zoom[0] == zoom[1])
    for i in range(c["frames"]):
        q = i / rate
        k, now = i / max(1, c["frames"] - 1), c["in"] + q * speed
        f = video.get(now) if video else still
        if f is None:
            raise ReelError(f"{Path(c['file']).name} could not be read.")
        if f.shape[2] == 4:          # a cut-out with nothing behind it stands on black
            f = (f[..., :3] * (f[..., 3:] / 255.0)).astype(np.uint8)
        f = cv2.flip(f, 1) if c.get("flip") else f
        z, cx, cy, turn = between(c["keys"], now) if c.get("keys") else (zoom[0] + (zoom[1] - zoom[0]) * k, *middle, float(c.get("turn", 0)))
        z, (h, w) = max(1.0, z), f.shape[:2]
        if c.get("fit") == "whole" and abs(w / h - W / H) > .01:          # nothing is cut off; the rest is the same picture, out of focus
            o = whole(f, W, H, z, turn)
        else:
            ch = h / z
            cw = ch * W / H
            if cw > w / z:
                cw, ch = w / z, w / z * H / W
            x, y = np.clip(cx * w - cw / 2, 0, w - cw), np.clip(cy * h - ch / 2, 0, h - ch)
            if rests and not turn:
                o = box(f, x, y, W / cw, H / ch, W, H)
                o = finish(o, unit, tune, float(c.get("sharp", 0)))
                yield motion.effect(special, o, q, power, unit) if special else o
                continue
            jolt = sum(16 * unit * np.exp(-(now - s) / .05) * np.cos((now - s) * 90) for s in c.get("shake", []) if now >= s)
            m = np.float32([[W / cw, 0, -x * W / cw], [0, H / ch, -y * H / ch + jolt], [0, 0, 1]])
            if turn:
                m = np.vstack([cv2.getRotationMatrix2D((W / 2, H / 2), -turn, 1), [0, 0, 1]]) @ m
            o = cv2.warpAffine(f, np.float32(m[:2]), (W, H), flags=cv2.INTER_CUBIC if unit > .7 else cv2.INTER_AREA, borderMode=cv2.BORDER_CONSTANT if turn else cv2.BORDER_REPLICATE)
        o = finish(o, unit, tune, float(c.get("sharp", 0)))
        yield motion.effect(special, o, q, power, unit) if special else o
    if video:
        video.close()


def box(f: np.ndarray, x: float, y: float, sx: float, sy: float, W: int, H: int) -> np.ndarray:
    """A part of a picture, filling the frame. For a frame that rests: the same as warpAffine to half a pixel, in a tenth of the time."""
    h, w = f.shape[:2]
    a, b = max(0, int(x) - 3), max(0, int(y) - 3)
    g = f[b:min(h, int(y + H / sy) + 5), a:min(w, int(x + W / sx) + 5)]
    big = cv2.resize(g, (max(W, round(g.shape[1] * sx)), max(H, round(g.shape[0] * sy))), interpolation=cv2.INTER_CUBIC if sx > 1 else cv2.INTER_AREA)
    u = min(max(0, round((x - a + .5) * sx - .5)), big.shape[1] - W)
    v = min(max(0, round((y - b + .5) * sy - .5)), big.shape[0] - H)
    return big[v:v + H, u:u + W]


def finish(o: np.ndarray, unit: float, tune, sharp: float = 0) -> np.ndarray:
    k = .28 + 1.1 * sharp
    o = cv2.addWeighted(o, 1 + k, cv2.GaussianBlur(o, (0, 0), 1.8 * unit), -k, 0)
    return o if tune is None else tune(o)


def whole(f: np.ndarray, W: int, H: int, z: float = 1.0, turn: float = 0) -> np.ndarray:
    h, w = f.shape[:2]
    k = max(W / 16 / w, H / 16 / h)
    small = cv2.resize(f, (max(W // 16, round(w * k)), max(H // 16, round(h * k))), interpolation=cv2.INTER_AREA)
    y, x = (small.shape[0] - H // 16) // 2, (small.shape[1] - W // 16) // 2
    back = cv2.GaussianBlur(small[y:y + H // 16, x:x + W // 16], (0, 0), 3)
    out = cv2.convertScaleAbs(cv2.resize(back, (W, H), interpolation=cv2.INTER_CUBIC), alpha=.6)
    k = min(W / w, H / h) * z
    m = cv2.getRotationMatrix2D((w / 2, h / 2), -turn, k)
    m[:, 2] += (W / 2 - w / 2, H / 2 - h / 2)
    return cv2.warpAffine(f, m, (W, H), dst=out, flags=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_TRANSPARENT)


def picture(path: str) -> np.ndarray:
    """A still, without its see-through parts."""
    image = Image.open(path).convert("RGB")
    return np.asarray(image)[..., ::-1].copy()


def spring(k: float) -> float:
    """From 0.6 past 1 and back to 1: something that lands."""
    k = min(1.0, max(0.0, k)) - 1
    return .6 + .4 * (1 + 3.6 * k ** 3 + 2.6 * k ** 2)


def scaled(layer: np.ndarray, k: float) -> np.ndarray:
    return cv2.resize(layer, (max(1, round(layer.shape[1] * k)), max(1, round(layer.shape[0] * k))), interpolation=cv2.INTER_LINEAR)


def last_frame(c: dict, W: int, H: int, here: Path) -> np.ndarray:
    """What was on screen just before a cut."""
    if "card" in c:
        *_, f = card_frames(c, W, H, here)
        return f
    z = c.get("zoom") or [1.0, 1.0]
    z = z[-1] if isinstance(z, (list, tuple)) else z
    return next(shot_frames({**c, "in": max(c["in"], c["out"] - 2 / c.get("rate", FPS) * c.get("speed", 1)), "frames": 1, "zoom": [z, z]}, W, H)).copy()


def layers(name: str, data: dict, clips: list[dict], total: float) -> list[dict]:
    """Everything that lies on top of the clips, with the seconds it is there."""
    out = []
    if "top" in (data["edit"].get("off") or []):
        return out
    for o in data["edit"].get("layers", []):
        o = dict(o, a=moment(o.get("from", 0), clips, total), b=moment(o.get("to", "end"), clips, total))
        if o.get("text") or o.get("hide"):
            pass
        elif o.get("picture"):
            path = chosen(name, "pictures", str(o["picture"]), data["pictures"].get(o["picture"], {}).get("pick"))
            if path is None:
                raise ReelError(f"The picture {o['picture']}, which lies on top, has not been drawn yet.")
            o["file"] = str(path)
        elif o.get("shot"):
            path = chosen(name, "takes", str(o["shot"]), o.get("take") or data["shots"].get(o["shot"], {}).get("take"))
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
        self.o, self.W, self.H, self.unit, self.video, self.image, self.source = o, W, H, unit, None, None, None
        self.full = float(o.get("w", .4)) >= 1 and not o.get("h") and not o.get("text")
        self.made = None          # the size, turn and roundness `image` was made with
        if o.get("hide"):
            return
        if o.get("text"):
            self.source = letters.text_layer(o, W, unit)
        elif o.get("picture"):
            self.source = np.asarray(Image.open(o["file"]).convert("RGBA"))
        else:
            self.first = float(o.get("in", 0))
            self.video = Reader(o["file"], self.first + max(0.0, begin - o["a"]))

    def place(self, t: float) -> tuple[float, float, float, float, float]:
        """x, y, size, turn and how solid, at a moment of the film."""
        o = self.o
        now = (float(o.get("x", .5)), float(o.get("y", .3)), 1.0 if o.get("text") else float(o.get("w", .4)), float(o.get("turn", 0)), float(o.get("opacity", 1)))
        return tuple(between(o["keys"], t - o["a"])) if o.get("keys") else now

    def fit(self, image: np.ndarray, w: float) -> np.ndarray:
        """Cut and sized the way it will lie there. `h` crops it to a window that is a share of the film's height."""
        h0, w0 = image.shape[:2]
        if self.full:
            W, H = self.W, self.H
        elif self.o.get("text"):
            return image if abs(w - 1) < .001 else scaled(image, w)
        else:
            W = max(8, round(self.W * w))
            H = max(8, round(self.H * float(self.o["h"]) * w / float(self.o.get("w", .4)))) if self.o.get("h") else max(1, round(h0 * W / w0))
        s = max(W / w0, H / h0)
        big = cv2.resize(image, (max(W, round(w0 * s)), max(H, round(h0 * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        y, x = (big.shape[0] - H) // 2, (big.shape[1] - W) // 2
        return motion.rounded(big[y:y + H, x:x + W], float(self.o.get("round", 0)))

    def put(self, f: np.ndarray, t: float) -> None:
        o = self.o
        if not o["a"] <= t + 1e-6 < o["b"]:
            return
        x, y, size, turn, alpha = self.place(t)
        if o.get("hide"):
            return self.cover(f, x, y, size, alpha)
        if self.video:
            g = self.video.get(self.first + max(0.0, t - o["a"]))
            if g is None:
                return
            self.source, self.made = (g[..., [2, 1, 0, 3]] if g.shape[2] == 4 else np.dstack([g[..., ::-1], np.full(g.shape[:2], 255, np.uint8)])), None
        how, gone = "none" if self.full else o.get("move", "fade"), t - o["a"]
        if how == "type" and o.get("text") and int(gone * 20) + 1 < len(o["text"]):
            image = motion.turned(self.fit(letters.text_layer(o, self.W, self.unit, int(gone * 20) + 1), size), turn)
        else:
            if self.made != (size, turn):
                self.image, self.made = motion.turned(self.fit(self.source, size), turn), (size, turn)
            image = self.image
        if how == "pop" and gone < .26:
            image = scaled(image, spring(gone / .26))
        h, w = image.shape[:2]
        k = ease(gone / .3)
        dx, dy = {"fade": (0, 18 * (1 - ease(gone / .16))), "rise": (0, 170 * (1 - k)), "drop": (0, -170 * (1 - k)), "side": (-420 * (1 - k), 0)}.get(how, (0, 0))
        if how != "none" and how != "type":
            alpha *= min(1, .1 + gone / .14)
        if o.get("leave"):
            alpha *= min(1, max(0, (o["b"] - t) / .25))
        if self.full:
            x, y = 0, 0
        else:
            x, y = self.W * x - w / 2 + dx * self.W / 1080, self.H * y - h / 2 + dy * self.W / 1080
        lay(f, image, x, y, alpha, o.get("blend", ""))

    def cover(self, f: np.ndarray, x: float, y: float, w: float, alpha: float) -> None:
        """Makes a face, a name or a number unreadable."""
        W, H = round(self.W * w), round(self.H * float(self.o.get("h", .1)) * w / float(self.o.get("w", .4)))
        x0, y0 = round(self.W * x - W / 2), round(self.H * y - H / 2)
        a, b, c, d = max(0, x0), max(0, y0), min(self.W, x0 + W), min(self.H, y0 + H)
        if c - a < 4 or d - b < 4:
            return
        part = f[b:d, a:c]
        if self.o["hide"] == "squares":
            n = max(4, round(34 * self.unit))
            new = cv2.resize(cv2.resize(part, (max(1, (c - a) // n), max(1, (d - b) // n)), interpolation=cv2.INTER_AREA), (c - a, d - b), interpolation=cv2.INTER_NEAREST)
        else:
            new = cv2.GaussianBlur(part, (0, 0), 24 * self.unit)
        layer = motion.rounded(np.dstack([new[..., ::-1], np.full(new.shape[:2], 255, np.uint8)]), float(self.o.get("round", 0)))
        lay(f, layer, a, b, alpha)

    def close(self) -> None:
        if self.video:
            self.video.close()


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
        spelled, words = words, letters.as_seen(words)
        f = letters.font(size * unit, spelled)
        while letters.length(words, f) > W * .86 and size > 24:
            size -= 2
            f = letters.font(size * unit, spelled)
        w, h = int(letters.length(words, f) + 4), int(size * unit * 1.3)
        if plate:
            w, h = w + int(96 * unit), int(size * unit * 2.2)
        image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        pen = ImageDraw.Draw(image)
        if plate:
            pen.rounded_rectangle((0, 0, w - 1, h - 1), 26 * unit, fill=(*plate, 255))
        letters.write(image, (w - letters.length(words, f)) / 2, h / 2, words, f, (*color, 255))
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
    big, together = 104, [letters.as_seen(x) for x in [*card.get("lines", []), card.get("accent")] if x]
    while big > 40 and any(letters.length(x, letters.font(big * unit, x)) > W * .86 for x in together):          # the lines belong together, so they are one size
        big -= 2
    for line in card.get("lines", []):
        row(line, big, text, .0, 2)
    if card.get("accent"):
        row(card["accent"], big, accent, .22, 34)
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
        q, o = i / c["rate"], base.copy()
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
    unit, here, leave = min(W, H) / 1080, Path(here), Path(out).with_name("_stop")
    pipe = subprocess.Popen([hear.FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(c["rate"]), "-i", "-", "-c:v", "libx264",
                             "-preset", "ultrafast" if draft else "fast", "-crf", "24" if draft else "21" if small else "15", "-pix_fmt", "yuv420p", "-threads", "2", out], stdin=subprocess.PIPE)
    grain = _noise((H, W), c["number"])
    caps = [] if "card" in c else [(layer, a / c["speed"], b / c["speed"], arrives) for layer, a, b, arrives in caption_steps(c, W, unit, style)]
    rate, cross = c["rate"], float(c.get("enter_long") or ENTER)
    long = c["frames"] / rate
    over = [Layer(o, c["at"], W, H, unit) for o in top if o["a"] < c["at"] + long and o["b"] > c["at"]]
    before = last_frame(c["before"], W, H, here) if "before" in c else None
    fade_in, fade_out = float(c.get("fade_in") or 0), float(c.get("fade_out") or 0)
    label = letters.label_layer(c["label"], unit) if c.get("label") else None
    cy = float(c.get("caption_y") or style.get("y", .73)) * H
    try:
        for i, f in enumerate(card_frames(c, W, H, here) if "card" in c else shot_frames(c, W, H)):
            if i % 12 == 0 and leave.exists():
                return 0
            q = i / rate
            if "card" not in c:
                f = cv2.add(f, grain[int(q * 24) % 6], dtype=cv2.CV_8U)
            if before is not None and q < cross:
                f = enter(c["enter"], before, f, q / cross)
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
                    how, k = style.get("move", "rise") if arrives else "none", (q - a) / .2
                    if how == "pop" and k < 1:
                        middle, layer = (x + layer.shape[1] / 2, dy + layer.shape[0] / 2), scaled(layer, spring(k))
                        x, dy = middle[0] - layer.shape[1] / 2, middle[1] - layer.shape[0] / 2
                    lay(f, layer, x, cy + dy + (14 * unit * (1 - ease(k / .6)) if how == "rise" else 0))
            pipe.stdin.write(f.tobytes())
    finally:
        for o in over:
            o.close()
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

    voices, off = {}, set(data["edit"].get("off") or [])
    for c in clips:
        if "file" not in c or c.get("mute") or "film" in off:
            continue
        which = (c["file"], bool(c.get("clean")))
        if which not in voices:
            x = hear.sound(c["file"])
            voices[which] = effects.level(effects.clean(x) if which[1] else x)
        x = voices[which]
        y = x[int(c["in"] * SR):int(c["out"] * SR)].copy()
        if c.get("voice") in effects.VOICES and len(y):
            y = effects.VOICES[c["voice"]](y)
        for a, b in c.get("quiet", []):          # a noise the model added between the words
            y[max(0, int((a - c["in"]) * SR)):max(0, int((b - c["in"]) * SR))] *= .05
        if c["speed"] != 1 and len(y):
            y = tempo(y, c["speed"])
        y = y[:int(c["frames"] / c["rate"] * SR)]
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
    for v in [] if "voice" in off else data["edit"].get("voices", []):          # a voice over the picture, taken from any shot
        shot = data["shots"].get(v.get("shot"), {})
        path = chosen(name, "takes", str(v.get("shot", "")), v.get("take") or shot.get("take"))
        if path is None:
            raise ReelError(f"The voice uses shot {v.get('shot')}, which has not been filmed.")
        x = effects.level(hear.sound(path))
        y = x[int(float(v.get("in", 0)) * SR):int(float(v.get("out", 99)) * SR)].copy()
        y = effects.VOICES[v["voice"]](y) if v.get("voice") in effects.VOICES and len(y) else y
        put(y, moment(v.get("at", 0), clips, total), float(v.get("volume", 1)), True)
    for s in [] if "sounds" in off else data["edit"]["sounds"]:
        make = effects.SOUNDS.get(s.get("play"))
        if make is None:
            raise ReelError(f"There is no sound called {s.get('play')}. Choose from: {', '.join(effects.SOUNDS)}.")
        put(make(), moment(s.get("at", 0), clips, total), float(s.get("volume", 1)))
    out += effects.band(np.random.default_rng(3).normal(0, 1, n), 90, 1400) * .005          # one quiet room under everything, so cuts do not jump
    for m in data["edit"]["music"]:          # a voice somebody recorded
        if m.get("voice") and "voice" not in off:
            path = chosen(name, "music", m.get("use", ""), data["music"].get(m.get("use"), {}).get("pick"))
            if path is None:
                raise ReelError(f"The recording {m.get('use')} is not here.")
            a, b = moment(m.get("from", 0), clips, total), moment(m.get("to", "end"), clips, total)
            x = effects.clean(hear.sound(path)) if m.get("clean") else hear.sound(path)
            put(effects.level(x[int(float(m.get("skip", 0)) * SR):], float(m.get("volume", -19)))[:max(0, int((b - a) * SR))], a, 1.0, True)
    duck = effects.smooth((effects.smooth(talk, .05) > .006).astype(np.float32), .3)
    for m in data["edit"]["music"]:
        if m.get("voice") or "music" in off:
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
        if m.get("keys"):          # louder and softer along the way: [seconds from its start, 0 to 2]
            keys = sorted(m["keys"])
            x = x * np.interp(np.arange(len(x)) / SR, [k[0] for k in keys], [k[1] for k in keys]).astype(np.float32)
        i = int(a * SR)
        x = x[:max(0, n - i)]
        out[i:i + len(x)] += x * (1 - .5 * duck[i:i + len(x)]).astype(np.float32)
    out = out[:int(total * SR)]
    tail = min(int(.25 * SR), len(out))
    out[-tail:] *= np.linspace(1, 0, tail)
    return np.tanh(out * 1.05) / 1.05


# ---------------------------------------------------------------- all together
def helpers(size: int) -> int:
    """How many clips are made side by side: fewer when memory is short, because filming may be using it."""
    free = computer.free_memory()
    return int(max(1, min(4, (os.cpu_count() or 4) // 3, (free - 1) / (.45 + size / 3e6))))


def quietly() -> None:
    """Making clips gives way to filming and to whatever else the person is doing."""
    try:
        if os.name == "nt":
            import ctypes
            windows = ctypes.WinDLL("kernel32")
            windows.GetCurrentProcess.restype = ctypes.c_void_p          # without this the handle is cut in half and nothing happens
            windows.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            windows.SetPriorityClass(windows.GetCurrentProcess(), 0x4000)
        else:
            os.nice(8)
    except (OSError, AttributeError):
        pass


def render(name: str, draft: bool = False, say: Callable[[str], None] = lambda t: None, stopped: Callable[[], bool] = lambda: False) -> Path:
    data = load(name)
    clips, total = timeline(name, data)
    W, H = SHAPES[data["shape"]]
    export = data["edit"].get("export") or {}
    if draft:
        W, H = W // 2, H // 2
    elif int(export.get("size") or 1080) in (720, 1440, 2160):
        W, H = (v * int(export["size"]) // 1080 for v in (W, H))
    here, top, small = folder(name), layers(name, data, clips, total), export.get("file") == "small"
    work = here / "cut" / "_parts"
    work.mkdir(parents=True, exist_ok=True)
    say("Mixing the sound")
    sound = mix(name, data, clips, total)
    jobs = [(c, W, H, str(here), str(work / f"{c['number']:03d}.mp4"), data["edit"].get("caption", {}), draft, top, small) for c in clips]
    done = 0
    say(f"Making {len(clips)} clips" if len(clips) != 1 else "Making the clip")
    leave = work / "_stop"          # tells the helpers to leave in the middle of a long clip
    leave.unlink(missing_ok=True)
    with ProcessPoolExecutor(helpers(W * H), initializer=quietly) as pool:
        todo = {pool.submit(piece, j) for j in sorted(jobs, key=lambda j: -j[0]["frames"])}
        try:
            while todo:
                ready, todo = wait(todo, timeout=.5, return_when=FIRST_COMPLETED)
                for r in ready:
                    r.result()
                    done += 1
                    say(f"Clip {done} of {len(clips)}")
                if stopped():
                    raise ReelError("Stopped.")
        except BaseException:
            leave.touch()
            pool.shutdown(cancel_futures=True)
            leave.unlink(missing_ok=True)
            raise
    listing = work / "list.txt"
    listing.write_text("".join(f"file '{c['number']:03d}.mp4'\n" for c in clips), encoding="utf-8")
    target = next_file(name, "cut", "draft" if draft else "reel", ".mp4")
    making = target.with_name("_" + target.name)          # it only counts as finished when it is
    say("Putting it together")
    made = subprocess.run([hear.FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                           "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.2:LRA=9", "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "256k",
                           "-movflags", "+faststart", "-map_metadata", "-1", "-shortest", str(making)], input=sound.astype(np.float32).tobytes(), capture_output=True)
    if made.returncode:
        making.unlink(missing_ok=True)
        raise ReelError("The reel could not be put together: " + made.stderr.decode("utf-8", "replace")[-300:])
    making.replace(target)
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
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(at * (cap.get(cv2.CAP_PROP_FPS) or FPS))))
    ok, f = cap.read()
    cap.release()
    if not ok:
        raise ReelError("That moment is not in the video.")
    return cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 94])[1].tobytes()


@lru_cache(maxsize=300)
def small_still(path: Path, changed: float) -> bytes:
    """A little picture for a list. `changed` only makes a new version of the file count as new."""
    f = cv2.imdecode(np.frombuffer(still_of(path, .5), np.uint8), cv2.IMREAD_COLOR)
    wide = 200
    return cv2.imencode(".jpg", cv2.resize(f, (wide, round(f.shape[0] * wide / f.shape[1])), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 84])[1].tobytes()


@lru_cache(maxsize=200)
def loudness_of(path: Path, changed: float) -> list[int]:
    """0 to 99, twenty times a second. `changed` only makes a new version of the file count as new."""
    x, step = np.abs(hear.sound(path)), SR // 20
    x = x[:len(x) // step * step].reshape(-1, step).max(1) if len(x) >= step else np.zeros(1)
    return [int(v) for v in np.clip(np.sqrt(x) * 100, 0, 99)]


def as_other(path: Path, kind: str) -> Path:
    """The finished film as a GIF or as sound alone, made once and kept beside it."""
    target = path.with_name(f"other_{path.stem.split('_')[-1]}.{kind}")
    if target.is_file() and target.stat().st_mtime >= path.stat().st_mtime:
        return target
    how = {"gif": ["-vf", "fps=12,scale='if(gt(iw,ih),480,-2)':'if(gt(iw,ih),-2,480)':flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4"],
           "mp3": ["-vn", "-c:a", "libmp3lame", "-b:a", "256k"], "wav": ["-vn", "-c:a", "pcm_s16le"]}[kind]
    done = subprocess.run([hear.FFMPEG, "-y", "-v", "error", "-protocol_whitelist", "file,pipe", "-i", str(path), *how, str(target)], capture_output=True)
    if done.returncode:
        raise ReelError("That file could not be made.")
    return target


@lru_cache(maxsize=64)
def beats_of(path: Path, changed: float) -> list[float]:
    return effects.beats(hear.sound(path, 16000), 16000)


@lru_cache(maxsize=64)
def voiced_of(path: Path, changed: float) -> list[tuple[float, float]]:
    return hear.voiced(path)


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
