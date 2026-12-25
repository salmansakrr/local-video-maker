"""Watches a finished video the way an editor would, and writes down what is wrong.

Claude cannot see motion or hear music. It can look at many stills and read numbers, so this gives it both:
sheets with five pictures a second, every word that is heard, and measurements of the things viewers notice.
"""
from __future__ import annotations

import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import hear
from .edit import faces, seconds_of
from .letters import font
from .project import folder, load

PER_SECOND, ACROSS, DOWN, WIDE = 5, 12, 5, 168


def sheets(path: Path, out: Path) -> list[Path]:
    """Contact sheets, five pictures a second, with the time on every picture."""
    for old in out.glob("sheet_*.jpg"):
        old.unlink()
    cap = cv2.VideoCapture(str(path))
    rate, cells, made = cap.get(cv2.CAP_PROP_FPS) or 24, [], []
    f = font(15)

    def flush():
        w, h = cells[0].size
        sheet = Image.new("RGB", (w * ACROSS, h * -(-len(cells) // ACROSS)), (40, 40, 40))
        for n, cell in enumerate(cells):
            sheet.paste(cell, (n % ACROSS * w, n // ACROSS * h))
        made.append(out / f"sheet_{len(made) + 1}.jpg")
        sheet.save(made[-1], quality=86)
        cells.clear()

    i, wanted = 0, 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if i >= wanted * rate / PER_SECOND:
            _, frame = cap.retrieve()
            h, w = frame.shape[:2]
            small = Image.fromarray(cv2.resize(frame, (WIDE, round(WIDE * h / w)), interpolation=cv2.INTER_AREA)[..., ::-1])
            pen = ImageDraw.Draw(small)
            pen.rectangle((0, 0, 40, 18), fill=(0, 0, 0))
            pen.text((4, 1), f"{i / rate:.1f}", font=f, fill=(255, 220, 90))
            cells.append(small)
            wanted += 1
            if len(cells) == ACROSS * DOWN:
                flush()
        i += 1
    if cells:
        flush()
    cap.release()
    return made


def measure(path: Path) -> dict:
    text = subprocess.run([hear.FFMPEG, "-hide_banner", "-protocol_whitelist", "file,pipe", "-i", str(path), "-vf", "blackdetect=d=0.12,freezedetect=n=0.001:d=0.7", "-af", "silencedetect=n=-50dB:d=0.8,ebur128=peak=true",
                           "-f", "null", "-"], capture_output=True).stderr.decode("utf-8", "replace")
    tail = text[text.rfind("Summary:"):] if "Summary:" in text else ""

    def number(pattern: str, where: str = tail):
        found = re.findall(pattern, where)
        return float(found[-1]) if found else None

    def spans(kind: str):
        a, b = re.findall(kind + r"_start:?\s*([\d.]+)", text), re.findall(kind + r"_end:?\s*([\d.]+)", text)
        return [[round(float(s), 2), round(float(b[n]), 2) if n < len(b) else None] for n, s in enumerate(a)]
    return {"loudness": number(r"I:\s*(-?[\d.]+) LUFS"), "peak": number(r"Peak:\s*(-?[\d.]+) dBFS"),
            "black": spans("black"), "frozen": spans("freeze"), "silent": spans("silence")}


def cuts(path: Path) -> list[float]:
    """The moments the picture changes to another shot."""
    cap, out, last, i = cv2.VideoCapture(str(path)), [], None, 0
    rate = cap.get(cv2.CAP_PROP_FPS) or 24
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.cvtColor(cv2.resize(frame, (54, 96), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2LAB).astype(np.float32)
        if last is not None and np.mean(np.abs(small - last)) > 16 and (not out or i / rate - out[-1] > .25):
            out.append(round(i / rate, 2))
        last, i = small, i + 1
    cap.release()
    return out


def _covered(name: str, path: Path) -> list[str]:
    """Captions and labels that lie over somebody's face."""
    from .edit import timeline
    data, out = load(name), []
    clips, _ = timeline(name, data)
    cap = cv2.VideoCapture(str(path))
    for c in clips:
        if "file" not in c:
            continue
        spots = [(f"The caption '{t}'", max(a, c["in"]) / 2 + min(b, c["out"]) / 2, float(c.get("caption_y") or .73) - .025, float(c.get("caption_y") or .73) + .025) for t, a, b, *_ in c.get("captions", [])]
        if c.get("label"):
            y = float(c.get("label_y", .125))
            spots.append((f"The label '{c['label']}'", c["in"] + .5, y, y + .056))
        for what, when, top, bottom in spots:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int((c["at"] + (when - c["in"]) / c["speed"]) * 24))
            ok, frame = cap.read()
            for _, ft, _, fb in faces(frame) if ok else []:
                if min(bottom, fb - (fb - ft) * .06) - max(top, ft) > .012:
                    out.append(f"{what} at {c['at'] + (when - c['in']) / c['speed']:.1f} s is over a face. Change its height.")
                    break
    cap.release()
    return out


def _unheard(name: str, heard: list[dict]) -> list[str]:
    """Lines on screen that the listener did not hear at that moment. It misses shouts sometimes, so this asks for a look and does not call it wrong."""
    from .edit import timeline
    out = []
    for c in timeline(name, load(name))[0]:
        if "file" not in c or c.get("mute") or not c.get("captions"):
            continue
        line = " ".join(k[0] for k in c["captions"])
        there = " ".join(w["word"] for w in heard if w["to"] > c["at"] - .3 and w["from"] < c["at"] + c["frames"] / 24 + .3)
        if hear.match(line, there) < .5:
            out.append(f"'{line}' at {c['at']:.1f} s was not heard clearly. Listen to that shot.")
    return out


def report(path: Path, out: Path, name: str | None = None) -> dict:
    """Everything about one video. With `name` it is also compared with the plan of that reel."""
    out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        a, b, c, d = pool.submit(sheets, path, out), pool.submit(measure, path), pool.submit(cuts, path), pool.submit(hear.words, path)
        made, m, changes, heard = a.result(), b.result(), c.result(), d.result()
    length, wrong, notes = seconds_of(path), [], []
    m["frozen"] = [f for f in m["frozen"] if not (f[1] is None and length - f[0] < 1.5)]
    if name and m["frozen"]:          # an end card may stand still
        from .edit import timeline
        cards = [(c["at"], c["at"] + c["frames"] / c["rate"]) for c in timeline(name, load(name))[0] if "card" in c]
        m["frozen"] = [f for f in m["frozen"] if not any(a - .2 <= f[0] and (length if f[1] is None else f[1]) <= b + .2 for a, b in cards)]
    if m["black"]:
        wrong.append(f"The picture is black at {', '.join(f'{s[0]} s' for s in m['black'])}.")
    if m["frozen"]:
        wrong.append(f"The picture stands still at {', '.join(f'{s[0]} s' for s in m['frozen'])}.")
    if m["loudness"] is None or m["loudness"] < -40:
        wrong.append("There is no sound.")
    elif not -17 <= m["loudness"] <= -11:
        wrong.append(f"The loudness is {m['loudness']} LUFS. Apps play at about -14.")
    points = [0, *changes, length]
    longest = max(zip(points, points[1:]), key=lambda p: p[1] - p[0])
    if longest[1] - longest[0] > 5.5:
        notes.append(f"Nothing changes from {longest[0]:.1f} to {longest[1]:.1f} s. Is that worth the wait?")
    if changes and changes[0] > 4:
        notes.append(f"The first cut comes at {changes[0]} s. Most people have decided to stay or go by then.")
    if heard and heard[0]["from"] > 2.5:
        notes.append(f"The first word is spoken at {heard[0]['from']} s. The opening picture has to carry it alone.")
    if length > 60:
        notes.append(f"It is {length:.0f} seconds long. What happens if the weakest shot goes?")
    if name:
        data = load(name)
        script = " ".join(" ".join(k[0] for k in c.get("captions", [])) for c in data["edit"]["clips"] if "shot" in c and not c.get("mute"))
        fit = hear.match(script, " ".join(w["word"] for w in heard))
        if fit < .85:
            wrong.append(f"Only {fit:.0%} of the captions match what is heard. Compare them line by line.")
        wrong += _covered(name, path)
        notes += _unheard(name, heard)
    lines, now = [], []
    for w in heard:
        if now and (w["from"] - now[-1]["to"] > .6 or now[-1]["word"][-1:] in ".!?"):
            lines.append(now)
            now = []
        now.append(w)
    if now:
        lines.append(now)
    result = {"file": path.name, "seconds": round(length, 1), "wrong": wrong, "think_about": notes, "cuts": changes, **m,
              "heard": [[l[0]["from"], " ".join(w["word"] for w in l)] for l in lines], "sheets": [str(s) for s in made],
              "not_checked": "Whether it is funny, how the music feels and how the movement looks. Play it once with the sound on."}
    (out / "watch.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    return result


def reel(name: str, which: str = "reel") -> dict:
    from .project import ReelError, chosen
    path = chosen(name, "cut", which)
    if path is None:
        raise ReelError("There is no finished cut to watch yet.")
    return report(path, folder(name) / "cut" / "watch", name)


def take(name: str, key: str) -> dict:
    """One take: what it shows, what is said and whether that is the line in the plan."""
    from .project import ReelError, chosen
    data = load(name)
    path = chosen(name, "takes", key, data["shots"].get(key, {}).get("take"))
    if path is None:
        raise ReelError(f"Shot {key} has not been filmed yet.")
    out = folder(name) / "cut" / "takes" / key
    result = report(path, out)
    line, said = data["shots"][key].get("say", ""), " ".join(t for _, t in result["heard"])
    result["wrong"] = [w for w in result["wrong"] if "loudness" not in w and not ("no sound" in w and not line)]
    result["think_about"] = []
    if line and hear.match(line, said) < .8:
        result["wrong"].insert(0, f"It should say '{line}' but '{said or 'nothing'}' is heard.")
    if not line and len(hear.plain(said)) > 1:
        result["wrong"].insert(0, f"Nobody should speak, but '{said}' is heard. Use mute in the edit, or film it again.")
    return result
