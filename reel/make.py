"""Draws, films and plays what reel.json asks for. Each result is a new numbered file; nothing is ever overwritten."""
from __future__ import annotations

import random
import re
import subprocess
from pathlib import Path

from . import config, engine, paid, recipes
from .project import ReelError, change, chosen, folder, load, next_file, tries

REAL = ("Photograph from a real film, live action, cinema camera, real people, natural skin with pores, real fabric, real light and shadow, sharp focus. "
        "No text, no logo.")


def missing(name: str, kind: str) -> list[str]:
    """What still has no file, in an order that works: a picture comes after the pictures it is drawn from."""
    data = load(name)
    if kind != "pictures":
        where = "takes" if kind == "shots" else kind
        return [k for k in data[kind] if not tries(name, where, k)]
    todo, out = [k for k in data["pictures"] if not tries(name, "pictures", k)], []
    while todo:
        ready = [k for k in todo if not any(o in todo for o in data["pictures"][k].get("from", []))]
        if not ready:
            raise ReelError("These pictures are drawn from each other in a circle: " + ", ".join(todo))
        out += ready
        todo = [k for k in todo if k not in ready]
    return out


def _seed(item: dict, name: str, kind: str, key: str) -> int:
    """The seed in the plan for the first try, a fresh one after that, so asking again really gives something new."""
    return int(item["seed"]) if item.get("seed") is not None and not tries(name, kind, key) else random.randint(1, 2**31)


def draw(name: str, key: str, pay: str = "", job: str = "", most: float | None = None, **how) -> Path:
    data = load(name)
    if key not in data["pictures"]:
        raise ReelError(f"There is no picture called {key} in reel.json.")
    p, refs = data["pictures"][key], []
    if not str(p.get("words", "")).strip():
        raise ReelError(f"Picture {key} has no words.")
    for other in p.get("from", []):
        path = chosen(name, "pictures", other, data["pictures"].get(other, {}).get("pick"))
        if path is None:
            raise ReelError(f"Draw picture {other} first: {key} is drawn from it.")
        refs.append(path)
    style = data.get("picture_style") or REAL
    if pay:
        size = paid.mine()["size"]
        target = next_file(name, "pictures", key, ".png")
        return paid.make(job, pay if refs else paid.model("pictures", pay)["text"], "pictures", lambda: paid.build(pay if refs else paid.model("pictures", pay)["text"], f"{p['words'].strip()} {style}", shape=data["shape"], refs=[paid.upload(r) for r in refs], seed=_seed(p, name, "pictures", key), size=size),
                         target, lambda raw: paid.picture(raw, target), most, f"{name}/{key}", known=pay, **how)
    engine.start()
    graph = recipes.picture(f"{p['words'].strip()} {style}", [engine.upload(r) for r in refs], _seed(p, name, "pictures", key), data["shape"], f"{name}_{key}", engine.files("pictures"))
    target = next_file(name, "pictures", key, ".png")
    engine.run(graph, target, **how)
    return not_blank(target)


def not_blank(path: Path) -> Path:
    """An engine with a wrong setting hands back a black picture and calls it a success. That must never count as done."""
    import cv2
    picture = cv2.imread(str(path)) if path.suffix == ".png" else cv2.VideoCapture(str(path)).read()[1]
    if picture is None or picture.std() < 3:
        path.unlink(missing_ok=True)
        raise ReelError("The engine gave back an empty picture. If this keeps happening, start ComfyUI without extra switches and look at engine.log.")
    return path


def film(name: str, key: str, pay: str = "", job: str = "", most: float | None = None, **how) -> Path:
    data = load(name)
    if key not in data["shots"]:
        raise ReelError(f"There is no shot called {key} in reel.json.")
    s, held = data["shots"][key], {}
    for role, field in (("start", "picture"), ("end", "end_picture")):
        if s.get(field):
            path = chosen(name, "pictures", s[field], data["pictures"].get(s[field], {}).get("pick"))
            if path is None:
                raise ReelError(f"Draw picture {s[field]} first: shot {key} needs it.")
            held[role] = path
    words = " ".join(x.strip() for x in (data.get("look", ""), s["words"]) if x.strip())
    avoid = ", ".join(x for x in (s.get("avoid", ""), data.get("avoid", ""), recipes.ALWAYS_AVOID) if x)
    if pay:
        use = pay if "start" in held else paid.model("film", pay)["text"]
        target = next_file(name, "takes", key, ".mp4")
        return paid.make(job, use, "film", lambda: paid.build(use, words, shape=data["shape"], seconds=float(s.get("seconds", 4)), avoid=avoid, seed=_seed(s, name, "takes", key), size=paid.mine()["size"],
                                                             **{role: paid.upload(path) for role, path in held.items()}), target, lambda raw: (alike(raw, target, "shot"), target)[1], most, f"{name}/{key}", known=pay, **how)
    engine.start()
    graph = recipes.film(words, avoid, int(s.get("seconds", 4)), data["shape"], _seed(s, name, "takes", key), engine.files("film"), f"{name}_{key}", frame=config.load()["film_frame"],
                         **{role: engine.upload(path) for role, path in held.items()})
    target = next_file(name, "takes", key, ".mp4")
    engine.run(graph, target, **how)
    return not_blank(target)


def play(name: str, key: str, pay: str = "", job: str = "", most: float | None = None, **how) -> Path:
    data = load(name)
    if key not in data["music"]:
        raise ReelError(f"There is no music called {key} in reel.json.")
    m = data["music"][key]
    if pay:
        target, words = next_file(name, "music", key, ".flac"), f"{m['words']}. {int(m.get('bpm', 90))} bpm, {m.get('key', 'C major')}. Instrumental, no voices."
        return paid.make(job, pay, "music", lambda: paid.build(pay, words, seconds=float(m.get("seconds", 30)), seed=_seed(m, name, "music", key)), target, lambda raw: (alike(raw, target, "music"), target)[1], most, f"{name}/{key}", known=pay, **how)
    engine.start()
    graph = recipes.music(m["words"], float(m.get("seconds", 30)), int(m.get("bpm", 90)), m.get("key", "C major"), _seed(m, name, "music", key), f"{name}_{key}", engine.files("music"))
    target = next_file(name, "music", key, ".flac")
    engine.run(graph, target, **how)
    return target


def still(name: str, shot: str, second: float | None, key: str, take: int | None = None) -> Path:
    """Saves one still of a take as a picture, the last one if no second is given: the next shot can go on from there."""
    import cv2
    data = load(name)
    path = chosen(name, "takes", shot, take or data["shots"].get(shot, {}).get("take"))
    if path is None:
        raise ReelError(f"Shot {shot} has not been filmed yet.")
    video, best = cv2.VideoCapture(str(path)), None
    stop = None if second is None else max(0, int(second * (video.get(cv2.CAP_PROP_FPS) or recipes.FPS) + .01))
    n = 0
    while stop is None or n <= stop:
        ok, frame = video.read()
        if not ok:
            break
        best, n = frame, n + 1
    video.release()
    if best is None:
        raise ReelError(f"The take of shot {shot} could not be read.")
    target = next_file(name, "pictures", key, ".png")
    target.write_bytes(cv2.imencode(".png", best)[1].tobytes())
    return target


def alike(source: Path, target: Path, kind: str, part_of: tuple[float, float] | None = None) -> int:
    """`part_of` takes only a piece: where it begins and how long it is. Any video, picture or sound, made into the one form everything after this counts on. Gives back the pictures a second."""
    from . import hear
    part = target.with_name("_" + target.name)
    about = subprocess.run([hear.FFMPEG, "-hide_banner", "-protocol_whitelist", "file,pipe", "-i", str(source)], capture_output=True, text=True, errors="replace").stderr
    found = re.search(r"([\d.]+) fps", about)
    rate = min(60, max(recipes.FPS, round(float(found[1])))) if found else recipes.FPS          # the whole picture stays, at most 1080 on its short side; the edit decides what is shown
    how = {"shot": ["-vf", f"fps={rate},scale='if(gt(iw,ih),-2,min(1080,iw))':'if(gt(iw,ih),min(1080,ih),-2)':flags=bicubic,scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"],
           "picture": ["-frames:v", "1"], "music": ["-vn", "-ac", "2", "-ar", "48000"]}[kind]
    silent = []
    if kind == "shot":          # a video without sound gets silence, so everything after this can count on a sound track
        silent = [] if "Audio:" in about else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v:0", "-map", "1:a:0", "-shortest"]
    done = subprocess.run([hear.FFMPEG, "-y", "-v", "error", "-protocol_whitelist", "file,pipe", *(["-ss", f"{part_of[0]:.3f}", "-t", f"{part_of[1]:.3f}"] if part_of else []), "-i", str(source), *silent, *how, str(part)], capture_output=True, text=True, errors="replace")
    if done.returncode or not part.exists():
        part.unlink(missing_ok=True)
        raise ReelError("That file could not be opened. " + done.stderr.strip()[-160:])
    part.replace(target)
    return rate


def bring_in(name: str, source: Path, title: str, voice: bool = False) -> dict:
    """A file somebody dropped on the page. Phone videos come in every size, speed and rotation, so they are made alike first."""
    kind = {".mp4": "shot", ".mov": "shot", ".m4v": "shot", ".webm": "shot", ".mkv": "shot", ".png": "picture", ".jpg": "picture", ".jpeg": "picture", ".webp": "picture",
            ".mp3": "music", ".wav": "music", ".flac": "music", ".m4a": "music", ".ogg": "music"}.get(source.suffix.lower())
    kind = "music" if voice and kind else kind          # recorded on the page: only the sound counts
    if kind is None:
        raise ReelError("Bring a video, a picture or a song.")
    group, where = {"shot": ("shots", "takes"), "picture": ("pictures", "pictures"), "music": ("music", "music")}[kind]
    base = re.sub(r"[^A-Za-z0-9]+", "_", Path(title).stem).strip("_")[:24] or kind
    have, key, n = load(name)[group], base, 2
    while key in have:
        key, n = f"{base}_{n}", n + 1
    target = next_file(name, where, key, {"shot": ".mp4", "picture": ".png", "music": ".flac"}[kind])
    rate = alike(source, target, kind)
    new = {"title": Path(title).stem[:40], "own": True, "words": "Brought in by the person."} | ({"voice": True} if voice else {})

    def add(d: dict) -> None:
        d[group].setdefault(key, new)
        if kind == "shot" and rate >= 29 and not d["edit"]["clips"] and "fps" not in d["edit"]:          # a film made of phone videos runs at their speed
            d["edit"]["fps"] = 30
    change(name, add)
    return {"kind": kind, "id": key}


def treat(name: str, item: str) -> str:
    """A changed copy of a take, as a new shot of its own. Every clip that asked for it gets it. `item` is shot:how:take."""
    from . import motion
    shot, how, take, *_ = (item + ":::").split(":")
    data = load(name)
    if shot not in data["shots"] or how not in motion.HOW:
        raise ReelError("That cannot be done to this shot.")
    source = chosen(name, "takes", shot, int(take) if take.isdigit() else data["shots"][shot].get("take"))
    if source is None:
        raise ReelError(f"Shot {shot} has not been filmed yet.")
    key = next(k for n in range(1, 999) if (k := f"{shot[:28]}_{how}" + (str(n) if n > 1 else "")) not in data["shots"])
    target = next_file(name, "takes", key, ".webm" if how == "cut" else ".mp4")
    motion.copy(source, target, how)
    from .edit import seconds_of
    long = seconds_of(target)

    def swap(d: dict) -> None:
        old = d["shots"][shot]
        d["shots"][key] = {"title": f"{old.get('title') or shot}, {motion.HOW[how].lower()}"[:60], "own": True, "words": f"Shot {shot}, {motion.HOW[how].lower()}.", **({"say": old["say"]} if old.get("say") and how != "back" else {})}
        for c in [*d["edit"]["clips"], *d["edit"].get("layers", [])]:
            if c.get("shot") == shot and c.get("treat") == how:
                del c["treat"]
                c.pop("take", None)
                c["shot"] = key
                if how == "back" and "out" in c:
                    c["in"], c["out"] = round(max(0, long - c["out"]), 3), round(long - c.get("in", 0), 3)
                    c["captions"] = []
    change(name, swap)
    return key


def add_file(name: str, kind: str, key: str, source: Path) -> Path:
    """Brings in something you already have: a photo, a filmed clip, a song you own."""
    allowed = {"pictures": {".png", ".jpg", ".jpeg", ".webp"}, "takes": {".mp4"}, "music": {".flac", ".wav", ".mp3"}}[kind]
    if source.suffix.lower() not in allowed:
        raise ReelError(f"That kind of file cannot be used here. Use {', '.join(sorted(allowed))}.")
    folder(name)
    target = next_file(name, kind, key, source.suffix.lower())
    target.write_bytes(source.read_bytes())
    return target
