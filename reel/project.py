"""A reel is one folder with one file, reel.json, that a person or Claude can read and change.

    projects/<name>/reel.json      the whole plan: idea, pictures, shots, music, edit
                    pictures/      <picture>_<n>.png     every drawing that was tried
                    takes/         <shot>_<n>.mp4        every filming of every shot
                    music/         <piece>_<n>.flac
                    cut/           the finished video and what the check saw
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from . import config

SHAPES = {"tall": (1080, 1920), "wide": (1920, 1080), "square": (1080, 1080)}
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,59}")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_]{0,39}")
FOLDERS = ("pictures", "takes", "music", "cut")
_lock = threading.RLock()


class ReelError(Exception):
    """A problem worth showing to the person, already in plain words."""


def slug(text: str) -> str:
    out = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60].strip("-")
    if not out:
        raise ReelError("Give the reel a name with letters or numbers in it.")
    return out


def folder(name: str) -> Path:
    if not NAME.fullmatch(name):
        raise ReelError(f"'{name}' is not a reel name.")
    return config.PROJECTS / name


def create(title: str, shape: str = "tall") -> str:
    if shape not in SHAPES:
        raise ReelError(f"The shape is one of: {', '.join(SHAPES)}.")
    name = slug(title)
    here = folder(name)
    if (here / "reel.json").exists():
        raise ReelError(f"There is already a reel called {name}.")
    for f in FOLDERS:
        (here / f).mkdir(parents=True, exist_ok=True)
    save(name, {"title": title, "shape": shape, "idea": {"hook": "", "story": "", "feeling": "", "point": ""},
                "look": "", "avoid": "", "pictures": {}, "shots": {}, "music": {}, "edit": {"clips": [], "sounds": [], "music": []}})
    return name


def load(name: str) -> dict:
    try:
        data = json.loads((folder(name) / "reel.json").read_text(encoding="utf-8"))
    except OSError as exc:
        raise ReelError(f"There is no reel called {name}.") from exc
    except json.JSONDecodeError as exc:
        raise ReelError(f"reel.json of {name} has a typing mistake on line {exc.lineno}: {exc.msg}.") from exc
    for key, empty in (("pictures", {}), ("shots", {}), ("music", {}), ("edit", {})):
        data.setdefault(key, empty)
    for key in ("clips", "sounds", "music"):
        data["edit"].setdefault(key, [])
    return data


def save(name: str, data: dict) -> None:
    path = folder(name) / "reel.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)


def keep_version(name: str, every: float = 300) -> None:
    """Puts the plan aside before it changes, at most every five minutes, so somebody can go back to this morning."""
    import time
    path, box = folder(name) / "reel.json", folder(name) / "versions"
    old = sorted(box.glob("*.json")) if box.is_dir() else []
    if not path.is_file() or (old and time.time() - old[-1].stat().st_mtime < every) or (old and old[-1].read_bytes() == path.read_bytes()):
        return
    box.mkdir(exist_ok=True)
    now = time.time()
    while (target := box / f"{time.strftime('%Y%m%d-%H%M%S', time.localtime(now))}.json").exists():          # never over one that is kept
        now += 1
    target.write_bytes(path.read_bytes())
    for p in old[:-59]:
        p.unlink()


def versions(name: str) -> list[dict]:
    out = []
    for p in sorted((folder(name) / "versions").glob("*.json"), reverse=True):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            out.append({"id": p.stem, "clips": len(d.get("edit", {}).get("clips", [])), "shots": len(d.get("shots", {}))})
        except (OSError, ValueError):
            continue
    return out


def go_back(name: str, version: str) -> None:
    if not re.fullmatch(r"\d{8}-\d{6}", version) or not (path := folder(name) / "versions" / f"{version}.json").is_file():
        raise ReelError("That version is not here.")
    with _lock:
        now, old = load(name), json.loads(path.read_text(encoding="utf-8"))
        keep_version(name, 0)
        for group in ("pictures", "shots", "music"):          # what was made since stays on the shelf
            old[group] = {**now[group], **old.get(group, {})}
        save(name, old)


def next_part(name: str, title: str) -> str:
    """A new film with the same people, places and look, and an empty story."""
    import shutil
    data = load(name)
    made = create(title, data["shape"])
    shutil.copytree(folder(name) / "pictures", folder(made) / "pictures", dirs_exist_ok=True)
    keep = ("look", "avoid", "pictures")

    def fill(d: dict) -> None:
        d.update({k: data[k] for k in keep if k in data})
        for k in ("caption", "fps"):
            if k in data["edit"]:
                d["edit"][k] = data["edit"][k]
        d["idea"]["story"] = f"The next part after “{data.get('title', name)}”. " + (f"What happened there: {data['idea'].get('story', '')}" if data.get("idea", {}).get("story") else "")
    change(made, fill)
    return made


def other_shape(name: str, shape: str) -> str:
    """The same film in another shape: everything filmed stays, the edit cuts it to the new frame."""
    if shape not in SHAPES:
        raise ReelError("There is no such shape.")
    made = duplicate(name)
    change(made, lambda d: d.update(shape=shape, title=f"{load(name).get('title', name)} {'9:16' if shape == 'tall' else '16:9' if shape == 'wide' else '1:1'}"))
    return made


def change(name: str, edit) -> dict:
    """Reads, changes and writes in one step, so a render that ends never overwrites what somebody just typed."""
    with _lock:
        data = load(name)
        edit(data)
        save(name, data)
        return data


def inside(root: Path, path: str) -> Path | None:
    """A file inside `root`, or None. Network and drive addresses are refused before Windows gets to look at them."""
    path = str(path)
    if not path or "\\" in path or ":" in path or path.startswith("/") or "\0" in path:
        return None
    root = root.resolve()
    found = (root / path).resolve()
    return found if found.is_relative_to(root) and found.is_file() else None


def local(path: str) -> Path:
    """A file somebody names on the command line. Never one on another computer."""
    if str(path).replace("\\", "/").startswith("//"):
        raise ReelError("Only files on this computer can be used.")
    return Path(path)


def remove(name: str) -> Path:
    """Takes a film off the shelf. Its folder is only moved, to `removed` beside the projects, so nothing is lost."""
    import time
    source = folder(name)
    if not source.is_dir():
        raise ReelError(f"There is no reel called {name}.")
    target = config.PROJECTS.parent / "removed" / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}"
    target.parent.mkdir(exist_ok=True)
    try:
        source.rename(target)
    except OSError as exc:
        raise ReelError("Something still has a file of this film open. Try again in a moment.") from exc
    return target


def duplicate(name: str) -> str:
    """The same film again, to try something without losing the first."""
    import shutil
    data = load(name)
    made = create(next(t for n in range(2, 1000) if (t := f"{data.get('title', name)} {n}") and not folder(slug(t)).exists()), data["shape"])
    for kind in ("pictures", "takes", "music"):
        shutil.copytree(folder(name) / kind, folder(made) / kind, dirs_exist_ok=True)
    change(made, lambda d: d.update({k: v for k, v in data.items() if k != "title"}))
    return made


def names() -> list[str]:
    if not config.PROJECTS.exists():
        return []
    found = [p for p in config.PROJECTS.iterdir() if (p / "reel.json").is_file() and NAME.fullmatch(p.name)]
    return [p.name for p in sorted(found, key=lambda p: -(p / "reel.json").stat().st_mtime)]


# ---- files ----
def tries(name: str, kind: str, item: str) -> list[Path]:
    """Every version of a picture, take or piece of music, oldest first."""
    if not ID.fullmatch(item):
        raise ReelError(f"'{item}' cannot be used as a name. Use letters, numbers and _.")
    found = [p for p in (folder(name) / kind).glob(f"{item}_*.*") if re.fullmatch(re.escape(item) + r"_\d+", p.stem)]
    return sorted(found, key=lambda p: int(p.stem.rsplit("_", 1)[1]))


def next_file(name: str, kind: str, item: str, suffix: str) -> Path:
    have = tries(name, kind, item)
    n = int(have[-1].stem.rsplit("_", 1)[1]) + 1 if have else 1
    (folder(name) / kind).mkdir(parents=True, exist_ok=True)
    return folder(name) / kind / f"{item}_{n}{suffix}"


def chosen(name: str, kind: str, item: str, pick: int | None = None) -> Path | None:
    """The version in use: the picked one, else the newest."""
    have = tries(name, kind, item)
    if pick:
        return next((p for p in have if p.stem == f"{item}_{pick}"), None)
    return have[-1] if have else None


# ---- checking the plan before anything slow starts ----
def problems(name: str, data: dict) -> list[str]:
    out = []
    pictures, shots = data["pictures"], data["shots"]
    for key in [*pictures, *shots, *data["music"]]:
        if not ID.fullmatch(key):
            out.append(f"'{key}' cannot be used as a name. Use letters, numbers and _.")
    for key, p in pictures.items():
        if not str(p.get("words", "")).strip() and not (ID.fullmatch(key) and tries(name, "pictures", key)):
            out.append(f"Picture {key} has no words.")
        for other in p.get("from", []):
            if other not in pictures:
                out.append(f"Picture {key} is drawn from {other}, which does not exist.")
        if len(p.get("from", [])) > 3:
            out.append(f"Picture {key} is drawn from more than three pictures. Three is the most.")
    for key, s in shots.items():
        if s.get("own"):          # filmed by the person: nothing to check
            continue
        if s.get("picture") and s["picture"] not in pictures:
            out.append(f"Shot {key} opens on picture {s['picture']}, which does not exist.")
        if not str(s.get("words", "")).strip():
            out.append(f"Shot {key} has no words.")
        seconds = s.get("seconds", 4)
        if seconds not in (2, 3, 4, 5, 6):
            out.append(f"Shot {key} is {seconds} seconds. A shot is 2 to 6 whole seconds.")
        elif len(str(s.get("say", "")).split()) / 2.5 + .5 > seconds:
            out.append(f"Shot {key} has {len(s['say'].split())} spoken words in {seconds} seconds. That does not fit; about 2.5 words a second do.")
        if s.get("say") and s["say"].strip(' ."!?') not in s.get("words", ""):
            out.append(f"Shot {key}: the line in 'say' is not in 'words'. The actor only speaks what is in quotes in 'words'.")
    for n, c in enumerate(data["edit"]["clips"], 1):
        if "card" in c:
            continue
        if "picture" in c:
            if c["picture"] not in pictures:
                out.append(f"Clip {n} shows picture {c['picture']}, which does not exist.")
            continue
        if c.get("shot") not in shots:
            out.append(f"Clip {n} uses shot {c.get('shot')}, which does not exist.")
        elif c.get("out") is not None and c.get("out", 0) <= c.get("in", 0):
            out.append(f"Clip {n} ends before it starts.")
    return out
