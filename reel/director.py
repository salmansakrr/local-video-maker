"""Claude inside the studio. A person writes a sentence on the page; their own Claude Code does the work here, with only the studio's own commands.

Long work (drawing, filming) runs in the studio's line. Claude starts it and rests; when it is ready the studio wakes Claude in the same conversation.
Everything said is kept in projects/<name>/talk.json.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from . import config, project
from .project import ReelError

log = logging.getLogger("reel.director")
RUN = ".\\venv\\Scripts\\python.exe -X utf8 -m reel" if sys.platform == "win32" else "./reel.sh"
# Reading inside the studio folder needs no rule; reading anywhere else is refused. reel.cmd is left out on purpose: Windows would run what follows an "&".
ALLOWED = ["Edit(./projects/**)", "Write(./projects/**)", "Edit(./LESSONS.md)", "Write(./LESSONS.md)", "Bash(./reel.sh *)", "PowerShell(.\\venv\\Scripts\\python.exe -X utf8 -m reel *)"]
MOST_ROUNDS = 60          # how often the studio wakes Claude for one wish, so a mistake can never go on for ever
RULES = """You are the director inside Local Video Maker. The person sees the studio page and your messages beside it, not your commands or files. You work on one reel: `{name}` (projects/{name}/reel.json).

- AGENTS.md is how you work. Follow it, and open the guide it names at each step.
- Run the studio with `./reel.sh` in Bash (or `{run}` in PowerShell). Nothing else on this computer is open to you.
- Drawing, filming and music take minutes to hours. Start them with `--later`, for example `./reel.sh film {name} 1 2 3 --later`, and then END YOUR TURN with one sentence. The studio wakes you when they are ready. Never use `reel wait`, never sleep.
- firstcut, cut, take and watch are short: wait for them.
- If a command answers `needs_ok`, the work would use a paid model. The person now sees the price on their page and decides. Do not try another way around it: end your turn with one sentence.
- Look at every picture and every sheet yourself with Read before you go on.
- Write to the person in short, plain sentences: what you decided, what is happening, what you need. No file names, no commands, no lists of options. Their language, if it is not English.
- If they only ask something, answer. If they point at a moment, look at the still they send, fix the cause, and make the video again.
- On this computer: {machine}
- When the film is finished and you have watched it, say so in two sentences, with what you could not check. Then stop."""
_state: dict[str, dict] = {}
_lock = threading.RLock()


# ---- finding Claude ----
def program() -> str:
    return shutil.which("claude") or next((str(p) for p in (Path.home() / ".local/bin/claude.exe", Path.home() / ".local/bin/claude") if p.exists()), "")


def surroundings() -> dict:
    """The person's own settings. When the studio itself was started by Claude, that session's settings must not leak into this one."""
    if not os.environ.get("CLAUDECODE"):
        return dict(os.environ)
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(("CLAUDE", "ANTHROPIC"))}


_who: dict = {}


def who(fresh: bool = False) -> dict:
    """Is Claude here, is somebody signed in, and is it paid by a plan or by credit?"""
    global _who
    if _who and not fresh and time.time() - _who["at"] < 600:
        return _who
    exe, out = program(), {"here": False, "ready": False, "pays": "", "at": time.time()}
    if exe:
        out["here"] = True
        try:
            got = json.loads(subprocess.run([exe, "auth", "status"], capture_output=True, text=True, timeout=30, env=surroundings(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout)
            out["ready"] = bool(got.get("loggedIn"))
            out["pays"] = "credit" if got.get("authMethod") == "api_key" else "plan"
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    _who = out
    return out


# ---- the conversation ----
def _file(name: str) -> Path:
    return project.folder(name) / "talk.json"


def talk(name: str) -> dict:
    with _lock:
        if name not in _state:
            try:
                kept = json.loads(_file(name).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                kept = {}
            _state[name] = {"session": kept["session"] if re.fullmatch(r"[0-9a-f-]{36}", str(kept.get("session", ""))) else "", "messages": kept.get("messages", []), "cost": kept.get("cost", 0), "rounds": kept.get("rounds", 0),
                            "wants": kept.get("wants", False), "state": "resting", "doing": "", "next": [], "process": None}
        return _state[name]


def forget(name: str) -> None:
    with _lock:
        _state.pop(name, None)


def _keep(name: str) -> None:
    t = talk(name)
    path = _file(name)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({k: t[k] for k in ("session", "messages", "cost", "rounds", "wants")}, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def public(name: str) -> dict:
    t = talk(name)
    with _lock:
        return {"messages": t["messages"][-200:], "state": t["state"], "doing": t["doing"], "cost": round(t["cost"], 2), "wants": t["wants"]}


def _say(name: str, who_: str, text: str, **more) -> None:
    with _lock:
        talk(name)["messages"].append({"who": who_, "text": text.strip(), "at": round(time.time()), **more})
        _keep(name)


def send(name: str, text: str, moment: dict | None = None) -> None:
    project.load(name)
    text = text.strip()
    if not text:
        raise ReelError("Write something first.")
    w = who()
    if not w["here"]:
        raise ReelError("Claude Code is not on this computer yet. Get it at claude.com/claude-code, sign in once, and come back.")
    if not w["ready"] and not who(True)["ready"]:
        raise ReelError("Claude Code is here but nobody is signed in. Run  claude  once in a terminal and sign in.")
    said = text
    if moment:
        still = still_at(name, moment)
        where = f"clip {moment['clip']}, " if moment.get("clip") else ""
        said = f"[They stopped the video at {float(moment['at']):.1f} seconds ({where}still: {still.relative_to(config.HOME).as_posix() if still.is_relative_to(config.HOME) else still}). Look at the still first.]\n{text}"
        _say(name, "you", text, moment=round(float(moment["at"]), 1), still=still.name)
    else:
        _say(name, "you", text)
    with _lock:
        t = talk(name)
        t["wants"], t["rounds"] = True, 0
        if t["state"] == "thinking":
            t["next"].append(said)
            return
        t["state"] = "thinking"
    threading.Thread(target=_turn, args=(name, said), daemon=True).start()


def still_at(name: str, moment: dict) -> Path:
    """The picture on screen at that moment: from the finished video, or from the take that was being played."""
    import cv2
    root = project.folder(name).resolve()
    path = project.inside(root, moment.get("file", ""))
    if path is None or path.suffix != ".mp4":
        raise ReelError("That moment could not be found.")
    video = cv2.VideoCapture(str(path))
    video.set(cv2.CAP_PROP_POS_MSEC, max(0.0, float(moment.get("inside", moment["at"]))) * 1000)
    ok, frame = video.read()
    video.release()
    if not ok:
        raise ReelError("That moment could not be read.")
    (root / "notes").mkdir(exist_ok=True)
    out = root / "notes" / f"{len(list((root / 'notes').glob('*.jpg'))) + 1}.jpg"
    out.write_bytes(cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes())
    return out


def stop(name: str) -> None:
    with _lock:
        t = talk(name)
        t["wants"], t["next"] = False, []
        p = t["process"]
        if p and p.poll() is None:
            t["stopped"] = True
            if sys.platform == "win32":          # this process and what it started, nothing else
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                p.terminate()
        _keep(name)


# ---- one turn of Claude ----
WORDS = {"new": "Starting a reel", "show": "Reading the plan", "check": "Checking the plan", "make": "Starting everything that is missing", "draw": "Asking for pictures", "film": "Asking for shots", "music": "Asking for music",
         "take": "Watching a take", "firstcut": "Making the first cut", "cut": "Making the video", "watch": "Watching the video", "pick": "Choosing a version", "still": "Keeping a still", "jobs": "Seeing what is ready"}


def _doing(tool: str, given: dict) -> str:
    if tool in ("Bash", "PowerShell"):
        m = re.search(r"reel\.(?:sh|cmd)\s+(\w+)", str(given.get("command", "")))
        return WORDS.get(m.group(1), "Working") if m else "Working"
    path = Path(str(given.get("file_path", "")))
    if tool == "Read":
        return ("Looking at a picture" if path.suffix.lower() in (".png", ".jpg", ".jpeg") else "Reading the plan" if path.name == "reel.json" else f"Reading the lessons on {path.stem}" if path.parent.name == "guide" else "Reading")
    if tool in ("Edit", "Write"):
        return "Writing the plan" if path.name == "reel.json" else "Writing down a lesson" if path.name == "LESSONS.md" else "Writing"
    return "Thinking"


def _machine() -> str:
    from . import computer, engine
    c = computer.look(Path(config.load()["models_dir"]))
    if not engine.installed() and not engine.alive():
        return "there is no video engine, so nothing can be drawn or filmed. Work with clips and pictures the person brings in."
    return f"{c['card']['name']}, {c['card']['gb']} GB, {c['ram_gb']} GB of memory. Pictures and shots can be made."


def _turn(name: str, said: str) -> None:
    t = talk(name)
    try:
        while said:
            _once(name, said)
            with _lock:
                said = "\n\n".join(t["next"])
                t["next"] = []
    except Exception as exc:
        log.exception("Claude stopped")
        _say(name, "studio", f"Claude could not go on: {exc}")
        t["wants"] = False
    finally:
        with _lock:
            t["state"], t["doing"], t["process"] = "resting", "", None
            _keep(name)


def _once(name: str, said: str) -> None:
    t, c = talk(name), config.load()
    fresh = not t["session"]
    if fresh:
        t["session"] = str(uuid.uuid4())
    command = [program(), "-p", "--output-format", "stream-json", "--verbose", "--setting-sources", "project", "--strict-mcp-config", "--allowedTools", *ALLOWED,
               "--append-system-prompt", RULES.format(name=name, run=RUN, machine=_machine()), *(["--model", c["claude_model"]] if c.get("claude_model") else []),
               *(["--session-id", t["session"]] if fresh else ["--resume", t["session"]])]
    t["doing"], t["stopped"], heard = "Thinking", False, False
    p = subprocess.Popen(command, cwd=config.HOME, env={**{k: v for k, v in surroundings().items() if k != "FAL_KEY"}, "REEL_DIRECTOR": "1"},          # it never sees the key, and the studio knows who asks
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    t["process"] = p
    errors: list[str] = []
    threading.Thread(target=lambda: errors.extend(p.stderr), daemon=True).start()
    p.stdin.write(said)          # through the pipe, never on the command line
    p.stdin.close()
    for line in p.stdout:
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("type") == "assistant" and not m.get("parent_tool_use_id"):
            for part in m["message"].get("content", []):
                if part.get("type") == "text" and part["text"].strip() and m["message"].get("model") != "<synthetic>":
                    _say(name, "claude", part["text"])
                    t["doing"] = "Thinking"
                elif part.get("type") == "tool_use":
                    t["doing"] = _doing(part["name"], part.get("input", {}))
        elif m.get("type") == "result":
            heard = True
            t["cost"] += float(m.get("total_cost_usd") or 0)
            if m.get("is_error"):
                t["wants"] = False
                why = str(m.get("result") or "no reason was given")
                _say(name, "studio", "Your Claude credit has run out. Sign in with a Claude plan, or add credit." if "credit balance" in why.lower() else f"Claude stopped: {why[:300]}")
    p.wait()
    if t["stopped"]:
        _say(name, "studio", "Stopped.")
    elif not heard:
        t["wants"] = False
        if fresh:
            t["session"] = ""
        raise ReelError(("".join(errors).strip() or "it closed without an answer")[-300:])


# ---- waking Claude when the work is ready ----
def finished(name: str, all_jobs: list[dict]) -> None:
    """Called by the line after every job. When nothing of this reel is left to do, Claude goes on."""
    if name not in _state and not _file(name).exists():
        return
    t = talk(name)
    with _lock:
        if not t["wants"] or t["state"] == "thinking" or any(j["reel"] == name and j["state"] in ("waiting", "working", "stopping") for j in all_jobs):
            return
        since = max((m["at"] for m in t["messages"] if m["who"] != "studio"), default=0)
        new = [j for j in all_jobs if j["reel"] == name and j.get("ended", 0) >= since - 1 and j["kind"] in ("draw", "film", "music") and not j.get("away")]
        if not new:
            return
        t["rounds"] += 1
        if t["rounds"] > MOST_ROUNDS:
            t["wants"] = False
            _say(name, "studio", "Claude has worked on this for a long time without finishing, so the studio stopped waking it. Write a message to go on.")
            return
        t["state"] = "thinking"
    told = "\n".join(f"- {j['kind']} {j['item']}: " + (f"ready, {j['result']}" if j["state"] == "done" else f"{j['state']}: {j['note']}") for j in new)
    threading.Thread(target=_turn, args=(name, f"[The studio: the work you started is ready.]\n{told}\nLook at each result, then go on."), daemon=True).start()
