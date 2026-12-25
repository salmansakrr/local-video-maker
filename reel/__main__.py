"""reel: the commands. Every one of them prints JSON, so a person can read it and Claude can use it.

  reel open                          start the studio and open its page (so does a double click on reel.cmd)
  reel new "Title" [--shape tall|wide|square]
  reel list | show NAME | check NAME
  reel make NAME                     draw, play and film everything that is still missing
  reel draw NAME [ids]   reel film NAME [ids]   reel music NAME [ids]      (naming one makes another try)
  reel take NAME shot                look at one take: sheet, words heard, what is wrong
  reel firstcut NAME                 writes the edit: in and out points and captions, from the voices
  reel cut NAME [--draft]            make the video
  reel watch NAME | reel watch FILE  watch it: sheets, words, loudness, black or frozen parts, captions over faces
  reel pick NAME picture|shot|music id number
  reel add NAME picture|shot|music id FILE      use something you already have
  reel still NAME shot id [--at SECONDS]        keep one still of a take as picture id (the last one, to go on from there)
  reel back|steady|cutout NAME shot  a copy of a shot: backwards, without the shaking, or without its green background
  reel beats NAME tune               the seconds on which a tune beats, to cut on
  ... --with here | --with MODEL     make, draw, film, music: on this computer, or with a paid model of the person's list    --pay CODE  after they said yes to the price; the code comes with it
  reel paid                          which paid models are set up, and what was spent this month
  reel rent                          prints the command that gets a rented machine ready
  reel wait [NAME]                   until the work is done    reel jobs | stop NAME | pause | go | close
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

from . import config, make, project
from .project import ReelError

KIND = {"picture": ("pictures", "pictures", "pick"), "shot": ("shots", "takes", "take"), "music": ("music", "music", "pick")}


def ask(path: str, data=None, method: str | None = None) -> dict:
    who = {"X-Reel-Who": "claude"} if os.environ.get("REEL_DIRECTOR") else {}
    request = urllib.request.Request(config.URL + path, None if data is None else json.dumps(data).encode(), {"X-Reel": "1", "Content-Type": "application/json", **who}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=120) as reply:
            return json.loads(reply.read())
    except urllib.error.HTTPError as exc:
        try:
            message = json.loads(exc.read())["error"]
        except (ValueError, KeyError):
            message = f"The studio answered {exc.code}."
        raise ReelError(message) from exc


def up() -> None:
    """Starts the studio in the background when it is not running."""
    try:
        ask("/api")
        return
    except (OSError, urllib.error.URLError):
        pass
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {"start_new_session": True}
    with (config.HOME / "studio.log").open("a", encoding="utf-8") as out:
        subprocess.Popen([sys.executable, "-X", "utf8", "-m", "reel.server"], cwd=config.HOME, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env={**os.environ, "PYTHONPATH": str(config.HOME)}, **flags)
    for _ in range(60):
        time.sleep(.5)
        try:
            ask("/api")
            return
        except (OSError, urllib.error.URLError):
            continue
    raise ReelError("The studio did not start. The reason is at the end of studio.log.")


def brief(j: dict) -> dict:
    return {k: j[k] for k in ("reel", "kind", "item", "state", "note", "result", "took") if j.get(k) not in (None, "")}


def wait(ids: set[str] | None = None, reel: str = "", limit: float = 0) -> list[dict]:
    """Waits for jobs. Says each step once on the error channel, so the answer itself stays clean JSON."""
    told, until = {}, time.time() + limit if limit else None
    while True:
        mine = [j for j in ask("/api")["jobs"] if (ids is None or j["id"] in ids) and (not reel or j["reel"] == reel)]
        for j in mine:
            now = (j["state"], j["note"])
            if told.get(j["id"]) != now:
                told[j["id"]] = now
                print(f"{time.strftime('%H:%M:%S')} {j['kind']} {j['item']} {j['state']} {j['note']}".rstrip(), file=sys.stderr, flush=True)
        if not any(j["state"] in ("waiting", "working", "stopping") for j in mine) or (until and time.time() > until):
            return [brief(j) for j in mine]
        time.sleep(2)


def main(argv: list[str]) -> int:
    flags, words, rest = {}, [], list(argv)
    while rest:
        a = rest.pop(0)
        if not a.startswith("--"):
            words.append(a)
        elif "=" in a:
            flags[a.partition("=")[0]] = a.partition("=")[2]
        else:          # --shape wide  and  --at 2.5  take the next word
            flags[a] = rest.pop(0) if a in ("--shape", "--at", "--limit", "--with", "--pay") and rest else True
    if "--help" in flags:
        print(__doc__)
        return 0
    words = words or ["open"]          # a double click on reel.cmd opens the page
    cmd, *rest = words
    need = {"new": 1, "show": 1, "check": 1, "make": 1, "draw": 1, "film": 1, "music": 1, "take": 2, "firstcut": 1, "cut": 1, "watch": 1, "pick": 4, "add": 4, "still": 3, "stop": 1, "back": 2, "steady": 2, "cutout": 2, "beats": 2}
    if len(rest) < need.get(cmd, 0):
        raise ReelError(f"'{cmd}' needs more words. See:  reel --help")
    if cmd == "watch" and project.local(rest[0]).is_file():
        from . import watch
        source = Path(rest[0]).resolve()
        return show(watch.report(source, config.HOME / "watched" / project.slug(source.stem)))
    if cmd == "list":
        return show([{"name": n, "title": project.load(n).get("title")} for n in project.names()])
    if cmd in ("show", "check"):
        data = project.load(rest[0])
        plan = {} if cmd == "check" else {"plan": data}
        return show({**plan, "file": str(project.folder(rest[0]) / "reel.json"), "problems": project.problems(rest[0], data),
                     "missing": {k: make.missing(rest[0], k) for k in ("pictures", "music", "shots")}})
    if cmd in ("pick", "add"):
        group, where, field = KIND.get(rest[1]) or (None, None, None)
        if group is None:
            raise ReelError("Say picture, shot or music.")
        if cmd == "add":
            path = make.add_file(rest[0], where, rest[2], project.local(rest[3]))
            project.change(rest[0], lambda d: d[group].setdefault(rest[2], {"words": "Added from a file."}))
            return show({"added": str(path)})
        number = int(rest[3])
        if project.chosen(rest[0], where, rest[2], number) is None:
            raise ReelError(f"There is no number {number} of {rest[2]}.")
        project.change(rest[0], lambda d: d[group][rest[2]].update({field: number}))
        return show({"picked": f"{rest[2]}_{number}"})
    if cmd == "still":
        path = make.still(rest[0], rest[1], float(flags["--at"]) if flags.get("--at") else None, rest[2])
        project.change(rest[0], lambda d: d["pictures"].setdefault(rest[2], {"words": f"A still from shot {rest[1]}."}))
        return show({"added": str(path)})
    if cmd == "beats":
        from . import effects, hear
        path = project.chosen(rest[0], "music", rest[1], project.load(rest[0])["music"].get(rest[1], {}).get("pick"))
        if path is None:
            raise ReelError(f"There is no tune called {rest[1]}.")
        return show({"beats": [round(float(b), 2) for b in effects.beats(hear.sound(path, 16000), 16000)]})
    if cmd == "close":
        try:
            return show(ask("/api/close", {}))
        except (OSError, urllib.error.URLError):
            return show({"closed": True})
    up()
    if cmd == "open":
        webbrowser.open(config.URL)
        return show({"studio": config.URL})
    if cmd == "new":
        made = ask("/api/reels", {"title": rest[0], "shape": flags.get("--shape") or "tall"})
        return show({"name": made["name"], "file": str(project.folder(made["name"]) / "reel.json"), "page": f"{config.URL}/#{made['name']}"})
    if cmd == "jobs":
        return show([brief(j) for j in ask("/api")["jobs"]])
    if cmd == "paid":
        return show(ask("/api/paid"))
    if cmd == "rent":
        from . import rent
        sys.stdout.buffer.write(rent.script().encode())          # as it is: Windows would put its own line ends in
        return 0
    if cmd == "wait":
        return done(wait(reel=rest[0] if rest else "", limit=float(flags.get("--limit") or 0)))
    if cmd == "stop":
        return show(ask("/api/stop", {"reel": rest[0]}))
    if cmd in ("pause", "go"):
        return show(ask("/api/pause", {"on": cmd == "pause"}))
    kinds = {"make": "all", "draw": "draw", "film": "film", "music": "music", "firstcut": "firstcut", "cut": "draft" if flags.get("--draft") else "cut", "watch": "watch", "take": "watchtake"}
    if cmd in ("back", "steady", "cutout"):
        cmd, rest = "treat", [rest[0], f"{rest[1]}:{'cut' if cmd == 'cutout' else cmd}:"]
        kinds["treat"] = "treat"
    if cmd not in kinds:
        raise ReelError(f"There is no command '{cmd}'. See:  reel --help")
    reply = ask(f"/api/reels/{rest[0]}/work", {"kind": kinds[cmd], "items": rest[1:], "with": flags.get("--with", ""), "pay": flags.get("--pay", "")})
    if reply.get("ask"):
        q = reply["ask"]
        return show({"needs_ok": True, "cost": q["cost"], "price_unknown_for": q["unknown"], "models": q["models"], "spent_this_month": q["spent"], "limit": q["limit"],
                     "next": "The person sees the price on the page and decides. End your turn." if os.environ.get("REEL_DIRECTOR") else f"Nothing was started. Tell the person the price. After their yes, run the same command with --pay {q.get('code')}, or with --with here to make it on this computer for nothing."})
    asked = reply["jobs"]
    if flags.get("--later"):
        return show([brief(j) for j in asked])
    return done(wait({j["id"] for j in asked}))


def show(value) -> int:
    print(json.dumps(value, indent=1, ensure_ascii=False))
    return 0


def done(found: list[dict]) -> int:
    for j in found:          # full paths, so the next step can open the file
        if j["kind"] == "treat":
            j["shot"] = j.pop("result", None)
        elif j["state"] == "done" and isinstance(j.get("result"), str):
            j["file"] = str(project.folder(j["reel"]) / {"draw": "pictures", "film": "takes", "music": "music"}.get(j["kind"], "cut") / j.pop("result"))
    show(found)
    return 1 if any(j["state"] in ("failed", "stopped") for j in found) else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        sys.exit(main(sys.argv[1:]))
    except ReelError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
