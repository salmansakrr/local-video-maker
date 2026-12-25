"""The calendar: which film goes out when, on which channel, with which words. Nothing here talks to anybody; post.py does, when the person asked for it."""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from . import config, project
from .project import ReelError

SAVED = config.HOME / "planner.json"
FILMS = config.HOME / "posts"          # videos that were not made here
MOST = {"youtube": 5000, "tiktok": 2200, "instagram": 2200, "facebook": 5000}          # letters in a caption
OUT_THERE = ("sending", "waiting", "unsure")          # handed over: the posting service has it, so it stays as it is until it is taken back
PLACES = ("youtube", "tiktok", "instagram", "facebook")
STAGES = ("idea", "making", "ready", "posted")
_lock = threading.RLock()


def load() -> dict:
    try:
        return json.loads(SAVED.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"channels": [], "posts": []}


def _save(data: dict) -> dict:
    part = SAVED.with_suffix(".tmp")
    part.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    part.replace(SAVED)
    return data


def slots(raw) -> list[dict]:
    """The times a channel posts: [{"at": "18:00", "days": [0, 1, 2]}], Monday is 0."""
    out = []
    for one in (raw if isinstance(raw, list) else [])[:12]:
        at, days = str(one.get("at", "")), sorted({d for d in one.get("days", []) if d in range(7)})
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at):
            raise ReelError("A time looks like 18:00.")
        if days:
            out.append({"at": at, "days": days})
    return sorted(out, key=lambda s: s["at"])


def next_free(data: dict, channel: str, after: datetime | None = None) -> str:
    """The next time this channel posts that no video has yet. Empty when it has no times."""
    times = next((c.get("slots", []) for c in data["channels"] if c["id"] == channel), [])
    taken, after = {p["date"] for p in data["posts"] if p["channel"] == channel}, after or datetime.now()
    for day in (after.date() + timedelta(n) for n in range(400 if times else 0)):
        for s in times:
            at = f"{day.isoformat()}T{s['at']}"
            if day.weekday() in s["days"] and at not in taken and datetime.fromisoformat(at) > after:
                return at
    return ""


def fill(channel: str = "") -> dict:
    """Every video that is ready and has no day yet gets the next free time of its channel, oldest first."""
    with _lock:
        data, given = load(), 0
        for p in sorted(data["posts"], key=lambda p: p.get("made", 0)):
            if p["stage"] == "ready" and not p["date"] and channel in ("", p["channel"]):
                p["date"] = next_free(data, p["channel"])
                given += bool(p["date"])
        return {**_save(data), "given": given}


def slide(channel: str, only_look: bool = False) -> dict:
    """A post was missed: it takes the channel's next time and everything planned after it moves along, so a series stays in order. What was handed over stays where it is."""
    with _lock:
        data, now = load(), datetime.now()
        times = {(d, s["at"]) for c in data["channels"] if c["id"] == channel for s in c.get("slots", []) for d in s["days"]}
        open_ = sorted((p for p in data["posts"] if p["channel"] == channel and p["stage"] != "posted" and len(p["date"]) > 10 and (p.get("auto") or {}).get("state") not in OUT_THERE), key=lambda p: p["date"])
        if not open_ or datetime.fromisoformat(open_[0]["date"]) > now:
            raise ReelError("Nothing is late on this channel.")
        rest, last, days, moves = {**data, "posts": [p for p in data["posts"] if p not in open_]}, now, 0, []
        for p in open_:
            old = datetime.fromisoformat(p["date"])
            on_time = (old.weekday(), p["date"][11:]) in times
            to = next_free(rest, channel, last) if on_time else ""
            if to:
                last, days = datetime.fromisoformat(to), (datetime.fromisoformat(to).date() - old.date()).days
            else:          # a time of its own: as many days later as the one before it, and never in the past
                new = old + timedelta(days=days)
                while new <= now:
                    new += timedelta(days=1)
                to, days = new.strftime("%Y-%m-%dT%H:%M"), (new - old).days
            if to != p["date"]:
                moves.append({"id": p["id"], "title": p["title"], "from": p["date"], "to": to})
        if not only_look:
            for p in data["posts"]:
                p["date"] = next((m["to"] for m in moves if m["id"] == p["id"]), p["date"])
            _save(data)
        return {**data, "moves": moves}


def video(post: dict) -> Path | None:
    """The file that goes out: one that was brought in, or the newest finished version of the film."""
    if post.get("file"):
        path = FILMS / Path(post["file"]).name
        return path if path.is_file() else None
    try:
        return next(iter(reversed(project.tries(post["reel"], "cut", "reel"))), None) if post.get("reel") else None
    except ReelError:
        return None


def caption(data: dict, post: dict, where: str) -> str:
    tags = next((c.get("tags", "") for c in data["channels"] if c["id"] == post["channel"]), "")
    return "\n\n".join(t.strip() for t in (post["out"][where]["text"], tags) if t.strip())


def bring(pid: str, incoming: Path, name: str) -> dict:
    """A finished video that was made somewhere else."""
    import cv2
    cap = cv2.VideoCapture(str(incoming))
    good = cap.isOpened() and cap.read()[0]
    cap.release()
    if incoming.suffix.lower() not in (".mp4", ".mov") or not good:
        raise ReelError("Only a finished video, mp4 or mov, can be posted.")
    FILMS.mkdir(exist_ok=True)
    target = FILMS / f"{pid}-{uuid.uuid4().hex[:6]}{incoming.suffix.lower()}"
    with _lock:
        data = load()
        post = next((p for p in data["posts"] if p["id"] == pid), None)
        if post is None:
            raise ReelError("That video is no longer in the calendar.")
        _still_ours(post)
        incoming.replace(target)
        _aside(post)
        post.update(file=target.name, reel="", sent={}, title=post["title"] or words(Path(name).stem, 140), stage="ready" if post["stage"] in ("idea", "making") else post["stage"])
        return {**_save(data), "id": pid}


def _aside(post: dict) -> None:
    """A video that is no longer used is moved to removed/, never deleted."""
    old = FILMS / Path(post.get("file") or "-").name
    if old.is_file():
        gone = config.HOME / "removed"
        gone.mkdir(exist_ok=True)
        old.replace(gone / old.name)


def _still_ours(post: dict) -> None:
    if (post.get("auto") or {}).get("state") in OUT_THERE:
        raise ReelError("This one is already handed over. Take it back first, then change it.")


def mark(pid: str, **change) -> dict | None:
    """For post.py: writes down what happened to a post. `out` is only added to."""
    with _lock:
        data = load()
        post = next((p for p in data["posts"] if p["id"] == pid), None)
        if post is None:
            return None
        for where, more in (change.pop("out", None) or {}).items():
            post["out"][where].update(more)
            post["sent"] = {**(post.get("sent") or {}), where: more.get("url", "")}
        post.update(change)
        used = [o for o in post["out"].values() if o["use"]]
        if used and all(o["done"] for o in used):
            post["stage"] = "posted"
        _save(data)
        return post


def as_calendar() -> str:
    """Everything that is still to be posted, as a file every calendar app can open. It rings when it is time."""
    def clean(text: str) -> str:
        return text.replace("\r", "\n").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

    def lines():
        yield from ("BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Local Video Maker//EN")
        data = load()
        names = {c["id"]: c["name"] for c in data["channels"]}
        for p in data["posts"]:
            if p["stage"] == "posted" or len(p["date"]) < 11:
                continue
            at = datetime.fromisoformat(p["date"]).astimezone()
            utc = datetime.fromtimestamp(at.timestamp(), tz=timezone.utc)
            where = ", ".join(k.capitalize() for k, o in p["out"].items() if o["use"] and not o["done"])
            told = "\n\n".join(filter(None, [where] + [f"{k}: {p['out'][k]['title']} {caption(data, p, k)}".strip() for k, o in p["out"].items() if o["use"] and not o["done"]]))
            yield from ("BEGIN:VEVENT", f"UID:{p['id']}@local-video-maker", f"DTSTAMP:{utc:%Y%m%dT%H%M%SZ}", f"DTSTART:{utc:%Y%m%dT%H%M%SZ}", "DURATION:PT15M",
                        f"SUMMARY:{clean('Post: ' + (p['title'] or 'Untitled') + ' (' + names.get(p['channel'], '') + ')')}", f"DESCRIPTION:{clean(told)}",
                        "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Time to post", "TRIGGER:PT0M", "END:VALARM", "END:VEVENT")
        yield "END:VCALENDAR"

    def fold(line: str) -> str:          # 75 bytes at most on one line, the rest goes on after a space
        parts, now = [], ""
        for letter in line:
            if len((now + letter).encode()) > 73:
                parts.append(now)
                now = ""
            now += letter
        return "\r\n ".join([*parts, now])
    return "\r\n".join(fold(line) for line in lines()) + "\r\n"


def words(value, most: int) -> str:
    return str(value or "").replace("\r\n", "\n")[:most]


def link(value) -> str:
    url = str(value or "").strip()[:500]
    if url and urlparse(url).scheme not in ("http", "https"):
        raise ReelError("A link has to start with https://")
    return url


def place(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    views = re.sub(r"[,. ]", "", str(raw.get("views") or ""))
    if views and not (views.isdigit() and len(views) < 13):
        raise ReelError("Views has to be a whole number.")
    return {"use": raw.get("use", True) is not False, "title": words(raw.get("title"), 100), "text": words(raw.get("text"), 5000), "done": raw.get("done") is True, "url": link(raw.get("url")), "views": int(views or 0)}


def _kept(post: dict) -> dict:
    """What the posting service was given. None of it may change behind its back."""
    return {**{k: post.get(k) for k in ("date", "reel", "file", "channel", "ai")}, "out": {k: (o["use"], o["title"], o["text"]) for k, o in post["out"].items()}}


def set_channel(raw: dict) -> dict:
    with _lock:
        data, new = load(), {"id": str(raw.get("id") or uuid.uuid4().hex[:8])[:16], "name": words(raw.get("name"), 60).strip() or "My channel", "color": raw.get("color") if re.fullmatch(r"#[0-9a-fA-F]{6}", str(raw.get("color"))) else "#f3d34a", "tags": words(raw.get("tags"), 500), "slots": slots(raw.get("slots")), "profile": words(raw.get("profile"), 80).strip()}
        if raw.get("remove"):
            if any(p["channel"] == new["id"] for p in data["posts"]):
                raise ReelError("There are still videos on this channel. Remove or move them first.")
            data["channels"] = [c for c in data["channels"] if c["id"] != new["id"]]
        elif any(c["id"] == new["id"] for c in data["channels"]):
            data["channels"] = [new if c["id"] == new["id"] else c for c in data["channels"]]
        else:
            data["channels"].append(new)
        return _save(data)


def set_post(raw: dict) -> dict:
    with _lock:
        data = load()
        if not data["channels"]:
            data["channels"].append({"id": uuid.uuid4().hex[:8], "name": "My channel", "color": "#f3d34a", "tags": ""})
        old = next((p for p in data["posts"] if p["id"] == raw.get("id")), None)
        if raw.get("id") and old is None:
            raise ReelError("That video is no longer in the calendar.")
        if raw.get("remove"):
            if old:
                _still_ours(old)
                _aside(old)
            data["posts"] = [p for p in data["posts"] if p is not old]
            return _save(data)
        new = dict(old or {"id": uuid.uuid4().hex[:8], "title": "", "channel": data["channels"][0]["id"], "stage": "idea", "date": "", "reel": "", "file": "", "ai": True, "notes": "", "out": {p: place({}) for p in PLACES}, "made": time.time()})
        if "title" in raw:
            new["title"] = words(raw["title"], 140)
        if "notes" in raw:
            new["notes"] = words(raw["notes"], 4000)
        if "channel" in raw:
            if raw["channel"] not in [c["id"] for c in data["channels"]]:
                raise ReelError("That channel does not exist.")
            new["channel"] = raw["channel"]
        if "date" in raw:
            if raw["date"] and not re.fullmatch(r"\d{4}-\d{2}-\d{2}(T\d{2}:\d{2})?", str(raw["date"])):
                raise ReelError("That date is not complete.")
            try:
                datetime.fromisoformat(raw["date"] or "2026-01-01")
            except ValueError:
                raise ReelError("There is no such day.") from None
            new["date"] = raw["date"] or ""
        if "ai" in raw:
            new["ai"] = raw["ai"] is not False
        if "reel" in raw:
            if raw["reel"]:
                project.load(str(raw["reel"]))
            new["reel"] = str(raw["reel"] or "")
            if new["reel"] and new.get("file"):
                _still_ours(new)
                _aside(new)
                new["file"] = ""
        if "stage" in raw:
            if raw["stage"] not in STAGES:
                raise ReelError("That stage does not exist.")
            new["stage"] = raw["stage"]
        if isinstance(raw.get("out"), dict):
            new["out"] = {p: place(raw["out"].get(p, new["out"][p])) for p in PLACES}
            used = [o for o in new["out"].values() if o["use"]]
            if used and all(o["done"] for o in used):          # the last tick moves it to Posted, taking one away brings it back
                new["stage"] = "posted"
            elif new["stage"] == "posted" and "stage" not in raw:
                new["stage"] = "ready"
        if old and (old.get("reel"), old.get("file")) != (new.get("reel"), new.get("file")):          # another video: that one is not online yet
            new["sent"] = {}
        for where, url in (new.get("sent") or {}).items():          # the service said it is online; a window that was open all the time does not know that
            new["out"][where] = {**new["out"][where], "done": True, "url": new["out"][where]["url"] or url}
        if old and any(_kept(old).get(k) != v for k, v in _kept(new).items()):
            _still_ours(old)
            if (old.get("auto") or {}).get("state") not in (None, "", *OUT_THERE):          # changed after it went wrong: a clean start
                new["auto"] = {}
        data["posts"] = [new if p is old else p for p in data["posts"]] if old else [*data["posts"], new]
        return {**_save(data), "id": new["id"]}
