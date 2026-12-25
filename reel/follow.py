"""Keeps whoever is talking in the picture when a wide video becomes a tall one.

It looks at the video eight times a second, finds every face, and sees whose mouth is moving. From that it writes `keys` for each clip:
the frame rests while a person sits still, glides after them when they move, and jumps when somebody else takes over.
Everything it does is ordinary keys, so a person can change any of it by hand.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

MODEL = Path(__file__).resolve().parent / "faces" / "yunet.onnx"          # YuNet, by Shiqi Yu, MIT
LOOKS = 8          # times a second
HIGH = .40          # where the face sits in the finished frame, from the top
CALM = .10          # how far a face may wander, as a part of the frame, before the frame goes after it
GLIDE = .7          # seconds a move takes
CHANGE = 9.0          # what a change to another person costs; higher means calmer
_finder = {}


def find(frame: np.ndarray, sure: float = .7, wide: int = 480) -> list[dict]:
    """Every face: middle, size, and where the mouth and the eyes are, all as parts of the picture."""
    h, w = frame.shape[:2]
    k = wide / max(h, w)
    size = (max(32, round(w * k)), max(32, round(h * k)))
    small = cv2.resize(frame, size, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
    if size not in _finder:
        _finder[size] = cv2.FaceDetectorYN.create(str(MODEL), "", size, .6, .3, 200)
    got = _finder[size].detect(small)[1]
    out = []
    for r in got if got is not None else []:
        if r[14] < sure:
            continue
        x, y, a, b = r[0] / size[0], r[1] / size[1], r[2] / size[0], r[3] / size[1]
        p = r[4:14].reshape(5, 2) / size
        out.append({"x": float(x + a / 2), "y": float(y + b / 2), "w": float(a), "h": float(b), "eyes": (p[0] + p[1]) / 2, "nose": p[2], "mouth": (p[3] + p[4]) / 2, "sure": float(r[14])})
    return out


def _face(grey: np.ndarray, f: dict) -> tuple[np.ndarray, int, int]:
    """One face at a fixed size, with room round it, and where the mouth is in that little picture."""
    H, W = grey.shape
    w, h = f["w"] * 1.5 * W, f["h"] * 1.4 * H
    x, y = f["x"] * W - w / 2, f["y"] * H - h / 2
    small = cv2.warpAffine(grey, np.float32([[96 / w, 0, -x * 96 / w], [0, 96 / h, -y * 96 / h]]), (96, 96), flags=cv2.INTER_AREA)
    return small, int(np.clip((f["mouth"][0] * W - x) / w * 96, 24, 72)), int(np.clip((f["mouth"][1] * H - y) / h * 96, 30, 78))


def _moved(a: np.ndarray, b: np.ndarray, x0: int, x1: int, y0: int, y1: int, about: int = 5) -> float:
    """How different a part of a face is from a moment ago, after moving it to where it fits best. So a nodding head is not a talking mouth."""
    return float(1 - cv2.matchTemplate(b[y0 - about:y1 + about, x0 - about:x1 + about], a[y0:y1, x0:x1], cv2.TM_CCOEFF_NORMED).max())


def look(path: Path, begin: float, end: float, stopped=lambda: False) -> list[dict]:
    """What is seen between two moments: [{t, cut, faces}], and how much the mouth and the upper half of each face moved since the last look."""
    cap = cv2.VideoCapture(str(path))
    rate = cap.get(cv2.CAP_PROP_FPS) or 24
    step, n = max(1, round(rate / LOOKS)), max(0, int(begin * rate))
    cap.set(cv2.CAP_PROP_POS_FRAMES, n)
    out, was, people = [], None, []
    while n / rate < end and cap.grab():
        if (n - int(begin * rate)) % step == 0:
            ok, f = cap.retrieve()
            if not ok:
                break
            grey = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
            tiny = cv2.resize(grey, (48, 27), interpolation=cv2.INTER_AREA).astype(np.float32)
            cut = was is not None and float(np.abs(tiny - was).mean()) > 26
            faces = find(f)
            for a in faces:
                a["small"], x, y = _face(grey, a)
                old = None if cut else min(people, key=lambda b: abs(a["x"] - b["x"]) + abs(a["y"] - b["y"]), default=None)
                if old and abs(a["x"] - old["x"]) < a["w"] and abs(a["y"] - old["y"]) < a["h"]:
                    a["mouth_moves"], a["head_moves"] = _moved(a["small"], old["small"], x - 14, x + 14, y - 9, y + 12), _moved(a["small"], old["small"], 26, 70, 24, 48)
            for b in people:
                b.pop("small", None)          # only the last look is needed
            out.append({"t": n / rate, "cut": cut, "faces": faces})
            was, people = tiny, faces
            if stopped():
                break
        n += 1
    cap.release()
    return out


def people(seen: list[dict]) -> list[dict]:
    """Links the faces of one moment to those of the next: who is where, for how long. Somebody missed for a second is still the same person."""
    out: list[dict] = []
    for i, s in enumerate(seen):
        if s["cut"]:
            for p in out:
                p["gone"] = True
        free = [p for p in out if not p.get("gone") and i - p["last"] <= LOOKS * 1.5]
        for f in sorted(s["faces"], key=lambda f: -f["w"]):
            near = min((p for p in free if abs(p["x"] - f["x"]) < 1.1 * f["w"] and abs(p["y"] - f["y"]) < 1.1 * f["h"] and .5 < p["w"] / f["w"] < 2), key=lambda p: abs(p["x"] - f["x"]) + abs(p["y"] - f["y"]), default=None)
            if near is None:
                near = {"at": {}}
                out.append(near)
            else:
                free.remove(near)
            near["at"][i] = f
            near.update(x=f["x"], y=f["y"], w=f["w"], last=i)
    return [p for p in out if len(p["at"]) >= 3]


def _even(v: np.ndarray, n: int) -> np.ndarray:
    n = max(1, n | 1)
    return np.convolve(np.pad(v, n // 2, mode="edge"), np.ones(n) / n, "valid")


def who(seen: list[dict], them: list[dict]) -> list[int]:
    """The person to show at every look, or -1. It changes only when somebody else is clearly the one talking, and never for a moment only.

    A mouth that moves more than the eyes above it is talking. Measured on one real interview, two people side by side, nine minutes with
    a known speaker: right all the time in long answers, about 93 of 100 moments when they take turns of eight seconds, 69 when they take
    turns of three. Loudness, dark mouths and moving in time with the sound were all much worse."""
    n = len(seen)
    if not them:
        return [-1] * n
    here, talk = np.zeros((len(them), n), bool), np.zeros((len(them), n), np.float32)
    for k, p in enumerate(them):
        mouth, head, known = np.zeros(n), np.zeros(n), np.zeros(n)
        for i, f in p["at"].items():
            here[k, i] = True
            if "mouth_moves" in f:
                mouth[i], head[i], known[i] = f["mouth_moves"], f["head_moves"], 1
        idx = sorted(p["at"])
        for a, b in zip(idx, idx[1:]):          # missed for a moment
            if b - a <= LOOKS * 1.5:
                here[k, a:b] = True
        many = _even(known, LOOKS)
        talk[k] = np.where(many > .2, np.log(np.clip((_even(mouth, LOOKS) + .02 * many) / (_even(head, LOOKS) + .04 * many + 1e-9), .3, 3)), -.7)
    big = np.array([np.mean([f["w"] * f["h"] for f in p["at"].values()]) for p in them])
    talk += .1 * (big / big.max())[:, None]          # between two silent people, the one in front
    talk[~here] = -4
    # The whole stretch is weighed at once: a change of person costs something, so it only happens where it explains clearly more than staying.
    best, came = talk[:, 0].copy(), np.zeros((len(them), n), int)
    for i in range(1, n):
        top = int(best.argmax())
        stay = best > best[top] - CHANGE + 1e-3          # when it is all the same, the change comes as late as possible
        came[:, i] = np.where(stay, np.arange(len(them)), top)
        best = np.where(stay, best, best[top] - CHANGE) + talk[:, i]
    now, out = int(best.argmax()), []
    for i in range(n - 1, -1, -1):
        out.append(now if here[now, i] else -1)
        now = int(came[now, i])
    return out[::-1]


def frame_of(faces: list[dict], ratio: float, high: int, closest: float = 1.9) -> tuple[float, float, float]:
    """How close, and where the middle is, for one or more faces. `ratio` is the width of the finished frame as a part of the video's, at its full height."""
    left, right = min(f["x"] - f["w"] / 2 for f in faces), max(f["x"] + f["w"] / 2 for f in faces)
    size, y = max(f["h"] for f in faces), sum(f["y"] for f in faces) / len(faces)
    close = min(closest, 1.7 * min(1.0, high / 1080) + .2, max(1.0, .19 / size))
    if len(faces) > 1:
        close = max(1.0, min(close, .82 * ratio / max(.01, right - left)))
    return round(close, 3), (left + right) / 2, y + (.5 - HIGH) / close


def _at(keys: list[list[float]], t: float) -> list[float]:
    from .motion import between as at
    return at(keys, t)


def path_of(seen: list[dict], shown: list[int], them: list[dict], ratio: float, high: int) -> list[list[float]]:
    """The way of the frame: [seconds, how close, across, down, turn], resting as long as it can."""
    keys: list[list[float]] = []
    now, last = None, None
    for i, s in enumerate(seen):
        k = shown[i]
        if k < 0:
            continue
        near = [f for j, f in them[k]["at"].items() if i - 2 <= j <= i + LOOKS // 2]
        if not near:
            continue
        f = {q: float(np.median([g[q] for g in near])) for q in ("x", "y", "w", "h")}
        group = [f]
        others = [them[j]["at"][i] for j in range(len(them)) if j != k and i in them[j]["at"] and .5 < them[j]["at"][i]["h"] / f["h"] < 2]
        if others:          # close enough together to show them all: nothing has to jump
            all_ = [f, *others]
            if max(g["x"] + g["w"] / 2 for g in all_) - min(g["x"] - g["w"] / 2 for g in all_) < .62 * ratio:
                group = all_
        want, whom = frame_of(group, ratio, high), "all" if len(group) > 1 else k
        if now is None:
            keys.append([s["t"], *want])
        elif s["cut"] or (whom != last and max(abs(want[1] - now[1]) * now[0] / ratio, abs(want[2] - now[2]) * now[0]) > CALM):
            t = s["t"] - .012
            here = _at(keys, t)
            keys = [q for q in keys if q[0] < t] + [[t, *here], [s["t"], *want]]
        elif max(abs(want[1] - now[1]) * now[0] / ratio, abs(want[2] - now[2]) * now[0]) > CALM or abs(want[0] / now[0] - 1) > .3:
            start = max(s["t"] - .12, keys[-1][0] + .02)
            keys += [[start, *now], [start + GLIDE, *want]]
        else:
            continue
        now, last = want, whom
    return [[round(t, 3), z, round(float(np.clip(x, 0, 1)), 4), round(float(np.clip(y, 0, 1)), 4), 0] for t, z, x, y in keys]


def between(keys: list[list[float]], a: float, b: float) -> list[list[float]]:
    """The part of a way that one clip needs."""
    if not keys:
        return []
    inside = [k for k in keys if a < k[0] < b]
    first, end = [round(a, 3), *(round(v, 4) for v in _at(keys, a))], [round(b, 3), *(round(v, 4) for v in _at(keys, b))]
    out = [first, *inside, end]
    return [first] if all(k[1:] == first[1:] for k in out) else out


def clips(path: Path, wanted: list[dict], shape: tuple[int, int], stopped=lambda: False) -> int:
    """Writes the way of the frame into clips of one video. Gives back how many show a face. A clip without one shows the whole picture instead."""
    if not wanted:
        return 0
    cap = cv2.VideoCapture(str(path))
    w, h, long = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT), cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 24)
    cap.release()
    ratio = min(1.0, shape[0] / shape[1] * h / max(1, w))
    done = 0
    spans: list[list[float]] = []          # clips that lie close together are looked at in one go, so the choice of person carries on from one to the next
    for c in sorted(wanted, key=lambda c: c.get("in", 0)):
        a, b = float(c.get("in", 0)), float(c.get("out") or long)
        if spans and a - spans[-1][1] < 4:
            spans[-1][1] = max(b, spans[-1][1])
        else:
            spans.append([a, b])
    for a, b in spans:
        seen = look(path, max(0, a - 1), min(long, b + 1), stopped)
        them = people(seen)
        shown = who(seen, them)
        for c in wanted:
            i, o = float(c.get("in", 0)), float(c.get("out") or long)
            if not (a <= i + .001 and o <= b + .001):
                continue
            mine = [k for k, s in enumerate(seen) if i <= s["t"] <= o]
            if not mine or sum(shown[k] >= 0 for k in mine) < .3 * len(mine):
                if ratio < .9:
                    c["fit"] = "whole"
                    c.pop("keys", None)
                    c.pop("zoom", None)
                continue
            near = [k for k in range(max(0, mine[0] - LOOKS), min(len(seen), mine[-1] + LOOKS))]
            way = between(path_of([seen[k] for k in near], [shown[k] for k in near], [{**p, "at": {j - near[0]: f for j, f in p["at"].items()}} for p in them], ratio, int(h)), i, o)
            if not way:
                continue
            if c.get("flip"):
                way = [[t, z, round(1 - x, 4), y, r] for t, z, x, y, r in way]
            closer = c.get("zoom") if isinstance(c.get("zoom"), (list, tuple)) else [c.get("zoom") or 1]
            if float(closer[0]) > 1:          # every second piece a little closer, so a jump looks meant
                way = [[t, round(z * closer[0], 3), x, round(y - (.5 - HIGH) / z * (1 - 1 / closer[0]), 4), r] for t, z, x, y, r in way]
            c["keys"], done = way, done + 1
            for old in ("zoom", "center", "fit"):
                c.pop(old, None)
    return done
