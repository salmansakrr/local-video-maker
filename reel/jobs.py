"""One line for the graphics card and one for the rest, so two heavy jobs never run on the card at the same time."""
from __future__ import annotations

import json
import logging
import threading
import time
import traceback
import uuid

from . import config, edit, engine, long, make, paid, project, watch
from .project import ReelError

log = logging.getLogger("reel.jobs")
CARD, KINDS, TRIES = ("draw", "film", "music"), ("draw", "film", "music", "firstcut", "cut", "draft", "watch", "watchtake", "treat", "follow", "read", "choose", "short"), 3
TEMPORARY = ("frozen", "lost this job", "stopped answering")
SAVED = config.HOME / "queue.json"
LONG = "long:"          # work on a long video belongs to no film yet; its name begins with this
AT_ONCE = 4          # paid shots side by side
TIMES = config.HOME / "times.json"
GUESS = {"draw": 110, "film": 75, "music": 90, "firstcut": 40, "cut": 60, "draft": 25, "watch": 20, "watchtake": 15, "treat": 15, "follow": 20, "choose": 60, "short": 40, "draw_paid": 40, "film_paid": 30, "music_paid": 60}          # seconds; film is per second of film


def size(reel: str, kind: str, item: str) -> int:
    """What makes one job longer than another of its kind: the length of a shot."""
    if not kind.startswith("film"):
        return 1
    try:
        return int(project.load(reel)["shots"].get(item, {}).get("seconds", 4))
    except (ReelError, TypeError, ValueError):
        return 4


def times() -> dict:
    try:
        return json.loads(TIMES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def expect(reel: str, kind: str, item: str) -> int:
    """How long this will probably take, from how long the last ones took on this computer."""
    if kind == "read":          # depends on the length of the video, not on the last one
        return long.expect(reel.removeprefix(LONG), kind)
    n, known = size(reel, kind, item), times()
    same = known.get(f"{kind}:{n}")
    if same:
        return round(sorted(same)[len(same) // 2])
    near = [t / int(k.split(":")[1]) for k, v in known.items() if k.startswith(kind + ":") for t in v]
    return round((sorted(near)[len(near) // 2] if near else GUESS.get(kind, 30)) * n)


def label(job: dict) -> str:
    """Paid work takes another time than work on the own card, so the two are remembered apart."""
    return job["kind"] + ("_paid" if job.get("pay") else "")


def lane_of(job: dict) -> str:
    """The card does one thing at a time. Paid work runs beside it, a few at once."""
    return "rest" if job["kind"] not in CARD else "paid" if job.get("pay") else "card"


def needs(job: dict) -> list[str]:
    """The pictures this one is made from. It waits while one of them is still being drawn."""
    if job["kind"] not in ("draw", "film"):
        return []
    try:
        data = project.load(job["reel"])
        if job["kind"] == "draw":
            return [str(p) for p in data["pictures"].get(job["item"], {}).get("from", []) if p != job["item"]]
        s = data["shots"].get(job["item"], {})
        return [str(s[k]) for k in ("picture", "end_picture") if s.get(k)]
    except (ReelError, AttributeError, TypeError):
        return []


class Jobs:
    def __init__(self) -> None:
        self.all: list[dict] = []
        self.wake = threading.Condition()
        self.paused = False
        self.after = None          # called after every job, so Claude can be woken

    def begin(self) -> None:
        try:
            saved = json.loads(SAVED.read_text(encoding="utf-8"))          # the computer was restarted: carry on where it stopped, and stay paused if it was
            self.paused = bool(saved["paused"])
            for j in saved["jobs"]:
                self.all.append({**j, "state": "waiting", "note": ""})
        except (OSError, ValueError, TypeError, KeyError):
            pass
        for lane in ("card", "rest", *["paid"] * AT_ONCE):
            threading.Thread(target=self._work, args=(lane,), daemon=True).start()

    def _save(self) -> None:
        SAVED.write_text(json.dumps({"paused": self.paused, "jobs": [{k: j[k] for k in ("id", "reel", "kind", "item", "tries", "asked", "patient", "away", "pay", "most") if k in j} for j in self.all if j["state"] in ("waiting", "working")]}), encoding="utf-8")

    def add(self, reel: str, kind: str, item: str = "", patient: bool = False, away: bool = False, pay: str = "", most: float | None = None) -> dict:
        if kind not in KINDS:
            raise ReelError(f"There is no job called {kind}.")
        with self.wake:
            open_ = ("waiting", "working", "stopping") if pay else ("waiting",)          # what is being paid for is never ordered a second time meanwhile
            same = next((j for j in self.all if j["state"] in open_ and (j["reel"], j["kind"], j["item"], bool(j.get("pay"))) == (reel, kind, item, bool(pay))), None)
            if same:
                same["away"] = bool(same.get("away")) and away
                return same
            job = {"id": uuid.uuid4().hex[:8], "reel": reel, "kind": kind, "item": item, "state": "waiting", "note": "", "tries": 0, "asked": max(time.time(), max((j["asked"] for j in self.all), default=0) + 1e-5), "result": None, "patient": patient, "away": away, "pay": pay, "most": most}
            self.all = [j for j in self.all if j["state"] in ("waiting", "working")] + [j for j in self.all if j["state"] not in ("waiting", "working")][-80:] + [job]
            self._save()
            self.wake.notify_all()
            return job

    def stop(self, job_id: str = "", reel: str = "") -> int:
        with self.wake:
            hit = [j for j in self.all if j["state"] in ("waiting", "working") and (j["id"] == job_id or (reel and j["reel"] == reel))]
            for j in hit:
                j["state"] = "stopped" if j["state"] == "waiting" else "stopping"
            self._save()
            return len(hit)

    def first(self, job_id: str) -> None:
        with self.wake:
            for j in self.all:
                if j["id"] == job_id and j["state"] == "waiting":
                    j["asked"] = min(x["asked"] for x in self.all if x["state"] == "waiting") - 1
            self._save()

    def pause(self, on: bool) -> None:
        """Finishes the job in hand, then leaves the graphics card alone until Continue."""
        with self.wake:
            self.paused = on
            self._save()
            self.wake.notify_all()

    def _next(self, lane: str) -> dict | None:
        if lane != "rest" and self.paused:
            return None
        busy = [j for j in self.all if j["state"] in ("waiting", "working", "stopping")]
        ready = lambda j: not j.get("patient") or not any(o["reel"] == j["reel"] and o is not j and (o["kind"] in CARD or (o.get("patient") and o["asked"] < j["asked"])) for o in busy)          # noqa: E731
        drawing = {(o["reel"], o["item"]): o["asked"] for o in busy if o["kind"] == "draw"}
        return next((j for j in sorted(self.all, key=lambda j: j["asked"]) if j["state"] == "waiting" and lane_of(j) == lane and ready(j) and not any((j["reel"], p) in drawing and (j["kind"] == "film" or drawing[j["reel"], p] < j["asked"]) for p in needs(j))), None)

    def _work(self, lane: str) -> None:
        while True:
            with self.wake:
                while (job := self._next(lane)) is None:
                    self.wake.wait()
                job.update(state="working", began=time.time(), tries=job["tries"] + 1, note="Starting", expect=expect(job["reel"], label(job), job["item"]))
                self._save()
            try:
                job["result"] = self._do(job)
                job["state"], job["note"] = "done", ""
            except ReelError as exc:
                again = job["state"] != "stopping" and not job.get("pay") and job["tries"] < TRIES and any(t in str(exc) for t in TEMPORARY)
                job["state"], job["note"] = ("stopped" if job["state"] == "stopping" else "waiting" if again else "failed"), str(exc)
            except Exception as exc:
                log.error("%s", traceback.format_exc())
                job["state"], job["note"] = "failed", f"Something unexpected went wrong ({type(exc).__name__}: {exc}). Details are in studio.log."
            job["took"], job["ended"] = round(time.time() - job["began"]), time.time()
            with self.wake:
                self._save()
                self.wake.notify_all()
                if job["state"] == "done" and job["kind"] != "read":
                    known, key = times(), f"{label(job)}:{size(job['reel'], label(job), job['item'])}"
                    known[key] = [*known.get(key, []), job["took"]][-9:]
                    TIMES.write_text(json.dumps(known), encoding="utf-8")
            try:          # whatever goes wrong here, the line must go on
                if self.after and not job["reel"].startswith(LONG):
                    self.after(job["reel"], list(self.all))
            except Exception:
                log.error("%s", traceback.format_exc())

    def _do(self, job: dict):
        name, item = job["reel"], job["item"]
        how = {"say": lambda text: job.update(note=text), "stopped": lambda: job["state"] == "stopping"}
        kind = job["kind"]
        if kind in CARD:
            return {"draw": make.draw, "film": make.film, "music": make.play}[kind](name, item, pay=job.get("pay", ""), job=job["id"], most=job.get("most"), **how).name
        if kind == "firstcut":
            return edit.first_cut(name, how["say"])
        if kind in ("cut", "draft"):
            path = edit.render(name, draft=kind == "draft", **how)
            return path.name
        if kind == "treat":
            return make.treat(name, item)
        if kind == "follow":
            return edit.follow_wanted(name, **how)
        if kind == "read":
            return len(long.listen(name.removeprefix(LONG), **how)["moments"])
        if kind == "choose":
            job["note"] = "Claude is reading it"
            return len(long.ask_claude(name.removeprefix(LONG), item or "normal", how["stopped"])["moments"])
        if kind == "short":
            made = long.make(name.removeprefix(LONG), item, **how)
            self.add(made, "cut", away=bool(job.get("away")))          # straight on to the finished video
            return made
        job["note"] = "Watching it"
        return watch.take(name, item) if kind == "watchtake" else watch.reel(name)


def now(line: Jobs) -> dict | None:
    """What is being made this moment, for the bar at the bottom of the page."""
    busy = [j for j in line.all if j["state"] in ("working", "stopping")]
    waiting = [j for j in line.all if j["state"] == "waiting"]
    job = next((j for j in busy if j["kind"] in CARD), busy[0] if busy else None)
    if job is None and not waiting:
        return None
    of = job or waiting[0]
    if of["reel"].startswith(LONG):
        try:
            title = long.load(of["reel"].removeprefix(LONG))["title"]
        except ReelError:
            title = "A long video"
        out = {"reel": of["reel"], "title": title, "made": 0, "total": 0, "item": "", "name": "", "still": "", "working": bool(job), "paused": line.paused, "waiting": len(waiting), "later": sum(expect(j["reel"], label(j), j["item"]) for j in waiting)}
        return out | ({"kind": job["kind"], "gone": round(time.time() - job["began"], 1), "expect": job.get("expect", 60), "tries": job["tries"], "with": "", "note": job["note"]} if job else {})
    out = {"reel": of["reel"], "working": bool(job), "paused": line.paused, "waiting": len(waiting), "later": sum(expect(j["reel"], label(j), j["item"]) for j in waiting)}
    try:
        data = project.load(of["reel"])
        made = [bool(project.tries(of["reel"], where, k)) for group, where in (("pictures", "pictures"), ("music", "music"), ("shots", "takes")) for k in data[group] if project.ID.fullmatch(k)]
        out |= {"title": data.get("title", of["reel"]), "made": sum(made), "total": len(made)}
        plan = data[{"draw": "pictures", "music": "music"}.get(of["kind"], "shots")].get(of["item"], {})
        first = plan.get("picture") if of["kind"] == "film" else (plan.get("from") or [of["item"]])[0] if of["kind"] == "draw" else None
        still = project.chosen(of["reel"], "pictures", first, data["pictures"].get(first, {}).get("pick")) if first else None
        out |= {"item": of["item"], "name": plan.get("title") or of["item"], "still": still.name if still else ""}
    except ReelError:
        out |= {"title": of["reel"], "made": 0, "total": 0, "item": of["item"], "name": of["item"], "still": ""}
    if job:
        out |= {"kind": job["kind"], "gone": round(time.time() - job["began"], 1), "expect": job.get("expect", 60), "tries": job["tries"], "with": (paid.model(paid.KINDS.get(job["kind"], ""), job.get("pay", "")) or {}).get("name", "") if job.get("pay") else ""}
    return out


def everything_missing(reel: str) -> list[tuple[str, str]]:
    """What still has to be made, pictures first so nothing is filmed before its first frame exists."""
    return ([("draw", k) for k in make.missing(reel, "pictures")] + [("music", k) for k in make.missing(reel, "music")] + [("film", k) for k in make.missing(reel, "shots")])


__all__ = ["Jobs", "everything_missing", "now", "engine", "project"]
