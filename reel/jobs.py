"""One line for the graphics card and one for the rest, so two heavy jobs never run on the card at the same time."""
from __future__ import annotations

import json
import logging
import threading
import time
import traceback
import uuid

from . import config, edit, engine, make, project, watch
from .project import ReelError

log = logging.getLogger("reel.jobs")
CARD, KINDS, TRIES = ("draw", "film", "music"), ("draw", "film", "music", "firstcut", "cut", "draft", "watch", "watchtake"), 3
TEMPORARY = ("frozen", "lost this job", "stopped answering")
SAVED = config.HOME / "queue.json"


class Jobs:
    def __init__(self) -> None:
        self.all: list[dict] = []
        self.wake = threading.Condition()
        self.paused = False

    def begin(self) -> None:
        try:
            for j in json.loads(SAVED.read_text(encoding="utf-8")):          # the computer was restarted: carry on where it stopped
                self.all.append({**j, "state": "waiting", "note": ""})
        except (OSError, ValueError, TypeError):
            pass
        for card in (True, False):
            threading.Thread(target=self._work, args=(card,), daemon=True).start()

    def _save(self) -> None:
        SAVED.write_text(json.dumps([{k: j[k] for k in ("id", "reel", "kind", "item", "tries", "asked")} for j in self.all if j["state"] in ("waiting", "working")]), encoding="utf-8")

    def add(self, reel: str, kind: str, item: str = "") -> dict:
        if kind not in KINDS:
            raise ReelError(f"There is no job called {kind}.")
        with self.wake:
            same = next((j for j in self.all if j["state"] == "waiting" and (j["reel"], j["kind"], j["item"]) == (reel, kind, item)), None)
            if same:
                return same
            job = {"id": uuid.uuid4().hex[:8], "reel": reel, "kind": kind, "item": item, "state": "waiting", "note": "", "tries": 0, "asked": time.time(), "result": None}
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

    def pause(self, on: bool) -> None:
        """Finishes the job in hand, then leaves the graphics card alone until Continue."""
        with self.wake:
            self.paused = on
            self.wake.notify_all()

    def _next(self, card: bool) -> dict | None:
        if card and self.paused:
            return None
        return next((j for j in sorted(self.all, key=lambda j: j["asked"]) if j["state"] == "waiting" and (j["kind"] in CARD) == card), None)

    def _work(self, card: bool) -> None:
        while True:
            with self.wake:
                while (job := self._next(card)) is None:
                    self.wake.wait()
                job.update(state="working", began=time.time(), tries=job["tries"] + 1, note="Starting")
                self._save()
            try:
                job["result"] = self._do(job)
                job["state"], job["note"] = "done", ""
            except ReelError as exc:
                again = job["state"] != "stopping" and job["tries"] < TRIES and any(t in str(exc) for t in TEMPORARY)
                job["state"], job["note"] = ("stopped" if job["state"] == "stopping" else "waiting" if again else "failed"), str(exc)
            except Exception as exc:
                log.error("%s", traceback.format_exc())
                job["state"], job["note"] = "failed", f"Something unexpected went wrong ({type(exc).__name__}: {exc}). Details are in studio.log."
            job["took"] = round(time.time() - job["began"])
            with self.wake:
                self._save()

    def _do(self, job: dict):
        name, item = job["reel"], job["item"]
        how = {"say": lambda text: job.update(note=text), "stopped": lambda: job["state"] == "stopping"}
        kind = job["kind"]
        if kind in CARD:
            return {"draw": make.draw, "film": make.film, "music": make.play}[kind](name, item, **how).name
        if kind == "firstcut":
            return edit.first_cut(name, how["say"])
        if kind in ("cut", "draft"):
            path = edit.render(name, draft=kind == "draft", **how)
            return path.name
        job["note"] = "Watching it"
        return watch.take(name, item) if kind == "watchtake" else watch.reel(name)


def everything_missing(reel: str) -> list[tuple[str, str]]:
    """What still has to be made, pictures first so nothing is filmed before its first frame exists."""
    return ([("draw", k) for k in make.missing(reel, "pictures")] + [("music", k) for k in make.missing(reel, "music")] + [("film", k) for k in make.missing(reel, "shots")])


__all__ = ["Jobs", "everything_missing", "engine", "project"]
