"""Listening: what was said and exactly when. The clock for cutting is the sound itself, not the script."""
from __future__ import annotations

import difflib
import re
import subprocess
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg
import numpy as np

from . import config
from .effects import SR

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def sound(path: Path, rate: int = SR) -> np.ndarray:
    raw = subprocess.run([FFMPEG, "-v", "error", "-protocol_whitelist", "file,pipe", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(rate), "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def _model():
    return _listener(config.load()["whisper"])


@lru_cache(maxsize=1)
def _listener(name: str):
    from faster_whisper import WhisperModel
    c = {**config.load(), "whisper": name}
    return WhisperModel(c["whisper"], device="cpu", compute_type="int8", download_root=str(Path(c["models_dir"]) / "whisper"))


def here() -> bool:
    """Is the part that listens on this computer already? The first time, it downloads itself."""
    c = config.load()
    return Path(c["whisper"]).is_dir() or any((Path(c["models_dir"]) / "whisper").glob(f"models--*faster-whisper-{c['whisper']}/snapshots/*/model.bin"))


def words(path: Path) -> list[dict]:
    """Every word heard, with its start and end in seconds."""
    if len(sound(path, 16000)) < 1600:
        return []
    parts, _ = _model().transcribe(str(path), word_timestamps=True, condition_on_previous_text=False)
    return joined([{"word": w.word.strip(), "from": round(w.start, 2), "to": round(w.end, 2)} for p in parts for w in p.words])


def joined(said: list[dict]) -> list[dict]:
    """"two" and "-sided" are heard as two words and written as one."""
    out: list[dict] = []
    for w in said:
        if out and re.match(r"-\w", w["word"]):
            out[-1] = {**out[-1], "word": out[-1]["word"] + w["word"], "to": w["to"]}
        else:
            out.append(w)
    return out


def voiced(path: Path) -> list[tuple[float, float]]:
    """The stretches with sound in them, to a fiftieth of a second."""
    x, n = sound(path, 16000), 320
    e = np.array([np.sqrt(np.mean(x[i:i + n] ** 2)) for i in range(0, len(x) - n, n)])
    if not len(e) or e.max() < 1e-3:
        return []
    out, began, last = [], None, 0
    for i, on in enumerate(e > e.max() * .07):
        if on:
            began, last = (i if began is None else began), i
        elif began is not None and i - last > 6:
            out.append((began * .02, last * .02 + .02))
            began = None
    if began is not None:
        out.append((began * .02, last * .02 + .02))
    return [(round(a, 2), round(b, 2)) for a, b in out if b - a > .06]


def plain(text: str) -> list[str]:
    return re.findall(r"[^\W_']+(?:'[^\W_]+)*|'[^\W_]+", text.lower().replace("’", "'"))


NUMBERS = {w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}


def match(script: str, heard: str) -> float:
    """How much of the script was really said, 0 to 1."""
    a, b = ([NUMBERS.get(w, w) for w in plain(t)] for t in (script, heard))
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a else 1.0


def place(script: str, heard: list[dict], voice: list[tuple[float, float]]) -> list[dict]:
    """Gives every word of the SCRIPT the time it was heard at. The spelling is always the script's: what is heard only sets the clock."""
    mine = script.split()
    if not mine:
        return []
    a, b = [" ".join(plain(w)) for w in mine], [" ".join(plain(w["word"])) for w in heard]
    begin = heard[0]["from"] if heard else (voice[0][0] if voice else .3)
    finish = heard[-1]["to"] if heard else (voice[-1][1] if voice else begin + len(mine) / 2.5)
    begin = max(begin, next((s for s, e in voice if e > begin + .1), begin))          # the listener often puts the first word in the silence before it
    known = {}
    for tag, i1, i2, j1, _ in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            for i in range(i1, i2):
                w = heard[j1 + i - i1]
                known[i] = (max(begin, w["from"]), max(begin + .05, w["to"]))
    out = []
    for i, word in enumerate(mine):          # words nobody heard share the gap between their neighbours
        if i not in known:
            before = max((k for k in known if k < i), default=None)
            after = min((k for k in known if k > i), default=None)
            left = known[before][1] if before is not None else begin
            right = known[after][0] if after is not None else max(finish, left + .2)
            lo, hi = (before if before is not None else -1), (after if after is not None else len(mine))
            step = max(0, right - left) / max(1, hi - lo - 1)
            out.append({"word": word, "from": left + step * (i - lo - 1), "to": left + step * (i - lo)})
        else:
            out.append({"word": word, "from": known[i][0], "to": known[i][1]})
    return out


def starts(caption: list) -> list[float]:
    """When each word of a caption is said. Without listening again, longer words simply get more time."""
    text, a, b, *known = caption
    said = text.split()
    if known and len(known[0]) == len(said):
        return known[0]
    out, total = [], sum(len(w) + 1 for w in said) or 1
    for n in range(len(said)):
        out.append(a + (b - a) * sum(len(w) + 1 for w in said[:n]) / total)
    return out


def phrases(heard: list[dict], pause: float = .65) -> list[list[dict]]:
    """Speech cut where the person stops talking: each part becomes one clip, and the silence between them is gone."""
    out: list[list[dict]] = []
    for w in heard:
        if out and w["from"] - out[-1][-1]["to"] < pause:
            out[-1].append(w)
        else:
            out.append([w])
    return out


def lines(placed: list[dict], most: int = 18) -> list[list]:
    """Groups words into short captions: [text, from, to, when each word starts]. A caption never runs on past the end of a sentence."""
    sentences, out = [[]], []
    for w in placed:
        sentences[-1].append(w)
        if w["word"][-1:] in ".!?…":
            sentences.append([])
    for s in filter(None, sentences):          # an even split: never one lonely word on the last line
        parts = max(1, -(-len(" ".join(w["word"] for w in s)) // most))
        size, now = len(" ".join(w["word"] for w in s)) / parts, []
        for n, w in enumerate(s):
            now.append(w)
            left = s[n + 1:]
            if left and len(" ".join(x["word"] for x in now)) + len(left[0]["word"]) / 2 > size:
                out.append(now)
                now = []
        if now:
            out.append(now)
    caps = [[" ".join(x["word"] for x in c), round(c[0]["from"], 2), round(c[-1]["to"], 2), [round(x["from"], 2) for x in c]] for c in out]
    for n, c in enumerate(caps):          # stay until the next one, or a moment longer than the voice
        c[2] = round(caps[n + 1][1] if n + 1 < len(caps) and caps[n + 1][1] - c[2] < .5 else c[2] + .3, 2)
    return caps
