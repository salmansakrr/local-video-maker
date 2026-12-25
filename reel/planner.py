"""The calendar: which film goes out when, on which channel, with which words. Nothing here talks to any platform; the person uploads."""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from urllib.parse import urlparse

from . import config, project
from .project import ReelError

SAVED = config.HOME / "planner.json"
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


def set_channel(raw: dict) -> dict:
    with _lock:
        data, new = load(), {"id": str(raw.get("id") or uuid.uuid4().hex[:8])[:16], "name": words(raw.get("name"), 60).strip() or "My channel", "color": raw.get("color") if re.fullmatch(r"#[0-9a-fA-F]{6}", str(raw.get("color"))) else "#f3d34a", "tags": words(raw.get("tags"), 500)}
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
            data["posts"] = [p for p in data["posts"] if p is not old]
            return _save(data)
        new = dict(old or {"id": uuid.uuid4().hex[:8], "title": "", "channel": data["channels"][0]["id"], "stage": "idea", "date": "", "reel": "", "notes": "", "out": {p: place({}) for p in PLACES}, "made": time.time()})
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
            new["date"] = raw["date"] or ""
        if "reel" in raw:
            if raw["reel"]:
                project.load(str(raw["reel"]))
            new["reel"] = str(raw["reel"] or "")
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
        data["posts"] = [new if p is old else p for p in data["posts"]] if old else [*data["posts"], new]
        return {**_save(data), "id": new["id"]}
