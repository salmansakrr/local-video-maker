"""The studio page and the small web address the command line talks to. Only this computer can reach it."""
from __future__ import annotations

import json
import logging
import mimetypes
import re
import secrets
import time
from pathlib import Path

from aiohttp import web

from . import __version__, computer, config, director, edit, engine, get, jobs, keys, letters, long, looks, make, models, paid, planner, post, project, rent, share
from .effects import SOUNDS, SR, VOICES
from .project import ReelError

log = logging.getLogger("reel.server")
WEB = Path(__file__).resolve().parent / "web"
line = jobs.Jobs()


# The page may load nothing from outside, and no other page may show it in a frame.
LOCAL_ONLY = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
              "frame-ancestors 'none'; form-action 'none'; base-uri 'none'")


@web.middleware
async def guard(request: web.Request, handler):
    """Other websites open in the same browser must not be able to use the studio, so changes need a header a page elsewhere cannot send."""
    host, near = request.host.rsplit(":", 1)[0], share.ours(request)
    if host not in ("127.0.0.1", "localhost") and not (config.load().get("share") and host == share.address()):
        return web.json_response({"error": "The studio only answers on this computer."}, status=403)
    if request.method not in ("GET", "HEAD") and request.headers.get("X-Reel") != "1":
        return web.json_response({"error": "This request did not come from the studio."}, status=403)
    if not near and request.path not in ("/api/open", "/web/style.css") and not request.path.startswith("/fonts/"):
        if not share.allowed(request):
            return web.Response(text=share.DOOR, content_type="text/html", headers={"Content-Security-Policy": LOCAL_ONLY}) if request.path == "/" else web.json_response({"error": "Open the studio with its code first."}, status=401)
        if share.owner_only(request):
            return web.json_response({"error": "This can only be done on the computer itself."}, status=403)
    if not near and not config.load().get("share"):          # switched off while a phone was still connected
        return web.json_response({"error": "The studio only answers on this computer."}, status=403)
    try:
        answer = await handler(request)
        answer.headers.setdefault("Content-Security-Policy", LOCAL_ONLY)
        answer.headers.setdefault("X-Content-Type-Options", "nosniff")
        return answer
    except ReelError as exc:
        return web.json_response({"error": str(exc)}, status=400)
    except json.JSONDecodeError:
        return web.json_response({"error": "That could not be read."}, status=400)


def files(name: str, kind: str, keys) -> dict:
    return {k: [p.name for p in project.tries(name, kind, k)] for k in keys if project.ID.fullmatch(k)}


def full(name: str) -> dict:
    data = project.load(name)
    return {"name": name, "plan": data, "changed": (project.folder(name) / "reel.json").stat().st_mtime,
            "files": {"pictures": files(name, "pictures", data["pictures"]), "takes": files(name, "takes", data["shots"]),
                      "music": files(name, "music", data["music"]), "cut": files(name, "cut", ["reel", "draft"])},
            "problems": project.problems(name, data), "watch": seen(name)}


def seen(name: str):
    try:
        return json.loads((project.folder(name) / "cut" / "watch" / "watch.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


async def page(request):
    return web.FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})


async def state(request):
    out = []
    for n in project.names():
        try:
            d = project.load(n)
            out.append({"name": n, "title": d.get("title", n), "shots": len(d["shots"]), "filmed": sum(bool(project.tries(n, "takes", k)) for k in d["shots"] if project.ID.fullmatch(k)),
                        "done": bool(project.tries(n, "cut", "reel")), "changed": (project.folder(n) / "reel.json").stat().st_mtime, "claude": director.public(n)["state"] == "thinking"})
        except ReelError as exc:
            out.append({"name": n, "title": n, "error": str(exc), "shots": 0, "filmed": 0, "done": False})
    return web.json_response({"version": __version__, "home": str(config.HOME), "projects": str(config.PROJECTS), "reels": out, "longs": long.names(), "paused": line.paused,
                              "owner": share.ours(request), "asks": asks if share.ours(request) else {}, "jobs": line.all[-60:], "now": jobs.now(line), "getting": get.line.brief(), "sounds": list(SOUNDS), "voices": list(VOICES)})


async def health(request):
    import asyncio
    up = await asyncio.to_thread(engine.alive)
    return web.json_response({"engine": up, "installed": engine.installed(), "address": config.load()["engine_url"]})


async def downloads(request):
    """Every version of every model: what it needs, what is here, what is coming."""
    import asyncio
    files, use = await asyncio.to_thread(get.line.files), config.load()["use"]
    sets = {part: [{"id": k, "name": v["name"], "files": v["files"], "gb": models.size_gb(part, k), "use": use.get(part) == k} for k, v in versions.items()] for part, versions in models.SETS.items()}
    return web.json_response({"files": files, "sets": sets, "note": get.line.note, "install": get.install.state(), "folder": config.load()["models_dir"]})


async def want(request):
    """Get a version, stop getting, use one that is here, or install everything that suits this computer."""
    import asyncio
    body = await request.json()
    if "install" in body:
        await asyncio.to_thread(get.install.start if body["install"] else get.install.stop)
        return web.json_response({"install": get.install.state()})
    if body.get("stop"):
        get.line.stop()
        return web.json_response({"stopped": True})
    part, choice = str(body.get("part", "")), str(body.get("choice", ""))
    if choice not in models.SETS.get(part, {}):
        raise ReelError("There is no such model.")
    if body.get("use"):
        if not all(get.present(k) for k in models.SETS[part][choice]["files"]):
            raise ReelError("That version is not complete yet.")
        config.save(use={**config.load()["use"], part: choice})
    else:
        get.line.want(part, choice)
    return web.json_response({"ok": True})


async def this_computer(request):
    """What this computer is, what suits it, and what is already here."""
    import asyncio
    here = await asyncio.to_thread(computer.look, Path(config.load()["models_dir"]))
    ready, on = {}, await asyncio.to_thread(engine.alive)
    for part, versions in models.SETS.items():
        if not on:          # asking an engine that is not there takes a long time, so look at the files
            whole = next((v["files"] for v in versions.values() if engine.installed() and all(get.present(k) for k in v["files"])), None)
            ready[part] = {k: models.filename(k) for k in whole} if whole else None
            continue
        try:
            ready[part] = await asyncio.to_thread(engine.files, part)
        except ReelError:
            ready[part] = None
    return web.json_response({"computer": here, "advice": models.advise(here), "ready": ready, "engine": on, "installed": engine.installed(), "home": str(config.HOME)})


async def new(request):
    body = await request.json()
    return web.json_response(full(project.create(str(body.get("title", "")), str(body.get("shape", "tall")))))


async def one(request):
    return web.json_response(full(request.match_info["name"]))


async def write(request):
    """Saves the whole plan. `seen` is when the page last read it: if the file changed since, nothing is overwritten."""
    name, body = request.match_info["name"], await request.json()
    now = (project.folder(name) / "reel.json").stat().st_mtime if project.load(name) else 0
    if body.get("seen") and abs(now - float(body["seen"])) > .001:
        return web.json_response({"error": "The plan was changed somewhere else in the meantime. The page now shows the new version; make your change again.", "stale": True}, status=409)
    plan = body.get("plan")
    if not isinstance(plan, dict) or not all(isinstance(plan.get(k), dict) for k in ("pictures", "shots", "music", "edit")) or plan.get("shape") not in project.SHAPES:
        raise ReelError("That is not a complete plan.")
    project.keep_version(name)
    project.save(name, plan)
    return web.json_response(full(name))


async def work(request):
    """Puts jobs in the line. kind 'all' means everything that is still missing."""
    name, body = request.match_info["name"], await request.json()
    data, kind = project.load(name), str(body.get("kind", ""))
    wrong = project.problems(name, data)
    if wrong and kind in ("all", "draw", "film"):
        raise ReelError("Fix this first: " + " ".join(wrong[:4]))
    items = list(dict.fromkeys(str(i) for i in body.get("items", [])))
    away, claude, offer = not share.ours(request), request.headers.get("X-Reel-Who") == "claude", None
    if body.get("pay"):          # a yes counts for exactly the shots, models and prices that were shown, once
        offer = offers.pop(str(body["pay"]), None) if not away and not claude else None
        if offer is None or offer["reel"] != name or time.time() - offer["at"] > 1800:
            raise ReelError("That price is not valid any more. Press it again to see the new one.")
        todo = [(k, i) for k, i in offer["todo"] if i in data[WHERE[k]]]
    elif kind == "all":
        todo = jobs.everything_missing(name)
    elif kind in ("draw", "film", "music"):
        todo = [(kind, i) for i in (items or make.missing(name, {"draw": "pictures", "film": "shots", "music": "music"}[kind]))]
    elif kind in ("read", "choose", "short"):
        raise ReelError("That is done on the page of the long video.")
    elif kind in ("watchtake", "treat"):
        todo = [(kind, i) for i in items]
    else:
        todo = [(kind, "")]
    wish = {"with": str(body["with"])} if body.get("with") else {}
    busy = {(j["kind"], j["item"]) for j in line.all if j["reel"] == name and j["state"] in ("working", "stopping") and (kind == "all" or j.get("pay"))}
    todo = [t for t in todo if t not in busy]
    pay = offer["pay"] if offer else {(k, i): paid.who(k, {**data[WHERE[k]].get(i, {}), **wish}) for k, i in todo if k in WHERE}
    most = offer["each"] if offer else {}
    costly = [(k, i, data[WHERE[k]].get(i, {}), m) for (k, i), m in pay.items() if m] if not offer else []
    if costly and away:
        raise ReelError("This would use a paid model, so it can only be started on the computer itself.")
    if costly:          # nothing is spent before somebody saw the price and said yes
        import asyncio
        q = await asyncio.to_thread(paid.quote, costly)
        most = q.pop("each")
        if not (claude and paid.mine()["claude"]):
            code = secrets.token_hex(8)
            for old in [c for c, o in offers.items() if time.time() - o["at"] > 1800]:
                offers.pop(old, None)
            offers[code] = {"reel": name, "at": time.time(), "todo": todo, "pay": pay, "each": most}
            q |= {"kind": kind, "items": items, "then": body.get("then", []), "title": data.get("title", name)}
            if claude:
                asks[name] = q | {"code": code}
            return web.json_response({"jobs": [], "ask": q if claude else q | {"code": code}})
    asks.pop(name, None)
    # work a phone asked for never wakes Claude: that costs the owner money
    made = [line.add(name, k, i, away=away, pay=pay.get((k, i), ""), most=most.get((k, i))) for k, i in todo]
    for k in body.get("then", []):          # once everything of this film is drawn and filmed
        if k in ("firstcut", "cut"):
            made.append(line.add(name, k, "", patient=True, away=away))
    return web.json_response({"jobs": made})


async def stop(request):
    body = await request.json()
    return web.json_response({"stopped": line.stop(str(body.get("id", "")), str(body.get("reel", "")))})


async def pause(request):
    line.pause(bool((await request.json()).get("on")))
    return web.json_response({"paused": line.paused})


async def close(request):
    """Shuts the studio, and the engine if the studio started it. Work that was waiting is carried on next time."""
    import asyncio
    import os
    import signal
    await asyncio.to_thread(engine.stop)
    asyncio.get_running_loop().call_later(.3, lambda: signal.raise_signal(signal.SIGINT) if os.name != "nt" else os._exit(0))
    return web.json_response({"closed": True})


async def copy(request):
    import asyncio
    name = request.match_info["name"]
    body = await request.json()
    if body.get("shape"):
        return web.json_response({"name": await asyncio.to_thread(project.other_shape, name, str(body["shape"]))})
    if body.get("next"):
        return web.json_response({"name": await asyncio.to_thread(project.next_part, name, str(body["next"]))})
    return web.json_response({"name": await asyncio.to_thread(project.duplicate, name)})


async def versions(request):
    """Earlier versions of the plan, and going back to one."""
    name = request.match_info["name"]
    project.load(name)
    if request.method == "POST":
        project.go_back(name, str((await request.json()).get("id", "")))
        return web.json_response(full(name))
    return web.json_response(project.versions(name))


async def other_file(request):
    """The finished film as a GIF or as sound alone."""
    import asyncio
    name, kind = request.match_info["name"], request.query.get("as", "")
    found = project.tries(name, "cut", "reel") or project.tries(name, "cut", "draft")
    if not found or kind not in ("gif", "mp3", "wav"):
        raise ReelError("Make the video first.")
    path = await asyncio.to_thread(edit.as_other, found[-1], kind)
    return web.FileResponse(path, headers={"Content-Disposition": f'attachment; filename="{name}.{kind}"', "Content-Type": {"gif": "image/gif", "mp3": "audio/mpeg", "wav": "audio/wav"}[kind]})


async def luts(request):
    body = await request.text()
    return web.json_response({"id": looks.keep_lut(Path(request.query.get("file", "")).stem, body)})


async def plan(request):
    """The calendar."""
    if request.method == "POST":
        body = await request.json()
        return web.json_response(plan_view(planner.set_channel(body["channel"]) if isinstance(body.get("channel"), dict) else planner.fill(str(body["fill"])) if "fill" in body else planner.slide(str(body["slide"]), body.get("look") is True) if "slide" in body else planner.set_post(body.get("post") or {})))
    return web.json_response(plan_view(planner.load()))


def plan_view(data: dict) -> dict:
    """What the page needs besides the calendar itself."""
    from datetime import datetime
    now = datetime.now().astimezone()
    return {**data, "films": [p["id"] for p in data["posts"] if planner.video(p)], "most": planner.MOST, "remind": config.load()["remind"], "now": now.strftime("%Y-%m-%dT%H:%M"),
            "zone": f"{now.tzname()}, UTC{now.strftime('%z')[:3]}:{now.strftime('%z')[3:]}", "free": {c["id"]: planner.next_free(data, c["id"]) for c in data["channels"]}}


def planned(request) -> dict:
    found = next((p for p in planner.load()["posts"] if p["id"] == request.match_info["id"]), None)
    if found is None:
        raise ReelError("That video is no longer in the calendar.")
    return found


async def plan_file(request):
    """The video of a post: bringing one in, or taking it along to post it by hand."""
    import asyncio
    import uuid
    p = planned(request)
    if request.method == "POST":
        name = Path(request.query.get("file", "")).name
        incoming = config.HOME / f"_in_{uuid.uuid4().hex}{Path(name).suffix.lower()[:6]}"
        try:
            with incoming.open("wb") as out:
                async for block in request.content.iter_chunked(1 << 20):
                    await asyncio.to_thread(out.write, block)
            return web.json_response(plan_view(await asyncio.to_thread(planner.bring, p["id"], incoming, name)))
        finally:
            incoming.unlink(missing_ok=True)
    path = planner.video(p)
    if path is None:
        raise ReelError("There is no finished video yet.")
    kept = re.sub(r"[^A-Za-z0-9]+", "-", p["title"]).strip("-").lower() or "video"
    return web.FileResponse(path, headers={"Content-Type": mimetypes.guess_type(path.name)[0] or "video/mp4", "Content-Disposition": f'{"inline" if request.query.get("see") else "attachment"}; filename="{kept}{path.suffix}"'})


async def plan_cover(request):
    import asyncio
    path = planner.video(planned(request))
    if path is None:
        raise web.HTTPNotFound()
    return web.Response(body=await asyncio.to_thread(edit.small_still, path, path.stat().st_mtime), content_type="image/jpeg", headers={"Cache-Control": "no-cache"})


async def plan_calendar(request):
    return web.Response(text=planner.as_calendar(), content_type="text/calendar", charset="utf-8", headers={"Content-Disposition": 'attachment; filename="posting-plan.ics"'})


async def posting(request):
    """The posting account, and handing videos over. Only a person at this computer may do it, never Claude."""
    import asyncio
    if request.headers.get("X-Reel-Who") == "claude":
        raise ReelError("Putting videos online is up to the person. Prepare the post in the plan and tell them.")
    if request.method == "GET":
        out = {"key": bool(keys.get("post")), "profiles": [], "error": ""}
        if out["key"]:
            try:
                out["profiles"] = await asyncio.to_thread(post.people)
            except ReelError as exc:
                out["error"] = str(exc)
        return web.json_response(out)
    body = await request.json()
    if "key" in body:
        return web.json_response({"profiles": await asyncio.to_thread(post.connect, str(body["key"]))})
    if body.get("look"):
        return web.json_response(await asyncio.to_thread(post.look, str(body["look"]), body.get("now") is True))
    does = next(((f, body[k]) for k, f in (("go", post.go), ("back", post.back), ("let_go", post.let_go)) if body.get(k)), None)
    if does is None:
        raise ReelError("That could not be read.")
    return web.json_response(plan_view(await asyncio.to_thread(does[0], str(does[1]))))


async def srt(request):
    import asyncio
    name = request.match_info["name"]
    return web.Response(text=await asyncio.to_thread(edit.subtitles, name), content_type="application/x-subrip", charset="utf-8", headers={"Content-Disposition": f'attachment; filename="{name}.srt"'})


async def cover(request):
    import asyncio
    name = request.match_info["name"]
    found = project.tries(name, "cut", "reel") or project.tries(name, "cut", "draft")
    if not found:
        raise ReelError("Make the video first.")
    return web.Response(body=await asyncio.to_thread(edit.still_of, found[-1], float(request.query.get("at", 0))), content_type="image/jpeg", headers={"Content-Disposition": f'attachment; filename="{name}-cover.jpg"'})


CHOICES = {"whisper": ("small.en", "small", "medium"), "claude_model": ("", "opus", "sonnet", "haiku"), "film_frame": ("full", "hd"), "remind": (True, False)}


WHERE = {"draw": "pictures", "film": "shots", "music": "music"}
offers: dict[str, dict] = {}          # prices that were shown and not answered yet
asks: dict[str, dict] = {}          # what Claude wants to pay for, until the person answers


async def ask_no(request):
    asks.pop(request.match_info["name"], None)
    return web.json_response({})


async def paid_(request):
    """Paid models: the key, which model does what, the limit."""
    import asyncio
    if request.method == "PUT":
        await asyncio.to_thread(paid_change, await request.json())
    book = paid.month() if request.query.get("list") else []
    return web.json_response({"key": bool(keys.get("fal")), **paid.mine(), "spent": paid.spent(), "models": {p: [{k: m.get(k) for k in ("id", "name", "why", "price")} | {"own": m in paid.mine()["own"]} for m in paid.offered(p)] for p in paid.MODELS}, "list": book})


def paid_change(body: dict) -> None:
    c = dict(config.load()["paid"])
    if "key" in body:
        key = str(body["key"]).strip()
        if key:
            if not re.fullmatch(r"[A-Za-z0-9:_\-]{20,300}", key):
                raise ReelError("That does not look like a key from fal. Copy the whole key.")
            paid.key_ok(key)
        else:
            c["with"] = {}
        keys.put("fal", key)
    if "with" in body:
        chosen = {p: str(v) for p, v in dict(body["with"]).items() if p in paid.MODELS}
        if any(v and paid.model(p, v) is None for p, v in chosen.items()):
            raise ReelError("That model is not in your list.")
        c["with"] = {**c.get("with", {}), **chosen}
    if "limit" in body:
        c["limit"] = round(min(100_000.0, max(0.0, float(body["limit"]))), 2)
    if body.get("size") in ("720p", "1080p", "4k"):
        c["size"] = body["size"]
    if "claude" in body:
        c["claude"] = body["claude"] is True
    if body.get("add"):
        new = paid.new_model(body["add"])
        c["own"] = [*[m for m in c.get("own", []) if (m["part"], m["id"]) != (new["part"], new["id"])], new]
    if body.get("remove"):
        c["own"] = [m for m in c.get("own", []) if m["id"] != body["remove"]]
        c["with"] = {p: "" if v == body["remove"] else v for p, v in c.get("with", {}).items()}
    config.save(paid=c)


async def paid_find(request):
    import asyncio
    return web.json_response(await asyncio.to_thread(paid.find, request.query.get("part", "film"), request.query.get("q", "")[:60]))


async def rented(request):
    """The engine on another computer: how to get it ready, and connecting to it."""
    import asyncio
    if request.method == "POST":
        body = await request.json()
        url = str(body.get("url", "")).strip().rstrip("/")
        if not url:          # back to this computer
            keys.put("engine", None)
            config.save(engine_url=config.DEFAULTS["engine_url"])
            return web.json_response({"answers": None, "away": False})
        if not re.fullmatch(r"https?://[A-Za-z0-9.\-]+(:\d{1,5})?(/[A-Za-z0-9._~/\-]*)?", url):
            raise ReelError("An address looks like https://abc123-8188.proxy.runpod.net or http://192.168.1.20:8188")
        return web.json_response(await asyncio.to_thread(engine.connect, url, str(body.get("password", ""))))
    away = engine.away()
    return web.json_response({"url": config.load()["engine_url"] if away else "", "away": away, "state": await asyncio.to_thread(engine.state) if away else None, "command": f"cat > /tmp/lvm.sh <<'LVM'\n{rent.script()}LVM\nbash /tmp/lvm.sh\n", "gb": rent.about()["gb"]})


async def settings(request):
    """The few choices a person may want to make. Nothing else in config.json can be changed from the page."""
    if request.method == "PUT":
        body = await request.json()
        for key, value in body.items():
            if value not in CHOICES.get(key, ()):
                raise ReelError("That setting does not exist.")
        config.save(**body)
    c = config.load()
    return web.json_response({k: c[k] for k in CHOICES} | {"engine_url": c["engine_url"], "projects": str(config.PROJECTS), "models": c["models_dir"], "home": str(config.HOME), "version": __version__})


async def wave(request):
    """How loud a file is, twenty times a second, so the page can draw its sound."""
    import asyncio
    name = request.match_info["name"]
    path = project.inside(project.folder(name), request.query.get("file", ""))
    if path is None or path.suffix not in (".mp4", ".webm", ".flac", ".wav", ".mp3"):
        raise web.HTTPNotFound()
    return web.json_response(await asyncio.to_thread(edit.loudness_of, path, path.stat().st_mtime), headers={"Cache-Control": "max-age=3600"})


async def pulse(request):
    """Where the beats of a tune are, or where somebody makes a sound in a take."""
    import asyncio
    name = request.match_info["name"]
    path = project.inside(project.folder(name), request.query.get("file", ""))
    if path is None or path.suffix not in (".mp4", ".webm", ".flac", ".wav", ".mp3"):
        raise web.HTTPNotFound()
    find = edit.voiced_of if request.query.get("find") == "voice" else edit.beats_of
    return web.json_response(await asyncio.to_thread(find, path, path.stat().st_mtime))


async def looks_(request):
    return web.json_response({"looks": looks.for_page(), "faces": {k: v[2] for k, v in letters.FACES.items()}})


async def listen(request):
    """Writes the captions of one clip from what is really said in it."""
    import asyncio
    body = await request.json()
    return web.json_response({"captions": await asyncio.to_thread(edit.captions_of, request.match_info["name"], str(body.get("shot", "")), body.get("take"), float(body.get("in", 0)), float(body.get("out", 0)))})


async def keep(request):
    """Keeps one moment of a shot as a picture: to hold it, to put it on top, or to draw from it."""
    import asyncio
    name, body = request.match_info["name"], await request.json()
    shot, data = str(body.get("shot", "")), project.load(name)
    if shot not in data["shots"]:
        raise ReelError("That shot does not exist.")
    key = next(k for n in range(1, 999) if (k := f"moment_{n}") not in data["pictures"])
    await asyncio.to_thread(make.still, name, shot, float(body.get("at", 0)), key, int(body["take"]) if str(body.get("take") or "").isdigit() else None)
    title = f"{data['shots'][shot].get('title') or shot} at {float(body.get('at', 0)):.1f} s"
    project.change(name, lambda d: d["pictures"].setdefault(key, {"title": title[:40], "own": True, "words": f"A still from shot {shot}."}))
    return web.json_response({"id": key})


async def show(request):
    """Opens the folder of a film in the file window of this computer."""
    import os
    import subprocess
    import sys
    where = project.folder(request.match_info["name"])
    project.load(request.match_info["name"])
    if sys.platform == "win32":
        os.startfile(where)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(where)])
    return web.json_response({"folder": str(where)})


async def first(request):
    """Puts one waiting job in front of the others."""
    line.first(str((await request.json()).get("id", "")))
    return web.json_response({"ok": True})


async def remove(request):
    import asyncio
    name = request.match_info["name"]
    if any(j["reel"] == name and j["state"] in ("waiting", "working", "stopping") for j in line.all) or director.public(name)["state"] == "thinking":
        raise ReelError("Work on this film is still going on. Stop it first.")
    where = await asyncio.to_thread(project.remove, name)
    director.forget(name)
    return web.json_response({"moved": str(where)})


async def claude(request):
    import asyncio
    return web.json_response(await asyncio.to_thread(director.who, "again" in request.query))


async def talk(request):
    """What was said, and whether Claude is here at all."""
    import asyncio
    name = request.match_info["name"]
    project.load(name)
    return web.json_response({**director.public(name), "claude": await asyncio.to_thread(director.who)})


async def say(request):
    import asyncio
    body = await request.json()
    moment = body.get("moment") if isinstance(body.get("moment"), dict) else None
    await asyncio.to_thread(director.send, request.match_info["name"], str(body.get("text", "")), moment)
    return web.json_response(director.public(request.match_info["name"]))


async def hush(request):
    import asyncio
    await asyncio.to_thread(director.stop, request.match_info["name"])
    return web.json_response(director.public(request.match_info["name"]))


async def bring(request):
    """A file dropped on the page. It is written to disk as it comes, so a long video does not fill the memory."""
    import asyncio
    import uuid
    name, title = request.match_info["name"], Path(request.query.get("file", "")).name
    project.load(name)
    incoming = project.folder(name) / f"_in_{uuid.uuid4().hex}{Path(title).suffix.lower()[:6]}"
    try:
        with incoming.open("wb") as out:
            async for block in request.content.iter_chunked(1 << 20):
                await asyncio.to_thread(out.write, block)
        return web.json_response(await asyncio.to_thread(make.bring_in, name, incoming, title, request.query.get("voice") == "1"))
    finally:
        incoming.unlink(missing_ok=True)


async def longs(request):
    """A long video, new on the shelf: sent from the page, or a file that stays where it is on this computer."""
    import asyncio
    import uuid
    if request.content_type == "application/json":
        if not share.ours(request):
            raise ReelError("This can only be done on the computer itself.")
        path = project.local(str((await request.json()).get("path", "")))
        if not path.is_file():
            raise ReelError("There is no such file.")
        d = await asyncio.to_thread(long.add, path, path.name)
    else:
        title = Path(request.query.get("file", "")).name
        long.PLACE.mkdir(parents=True, exist_ok=True)
        incoming = long.PLACE / f"_in_{uuid.uuid4().hex}{Path(title).suffix.lower()[:6]}"
        try:
            with incoming.open("wb") as out:
                async for block in request.content.iter_chunked(1 << 20):
                    await asyncio.to_thread(out.write, block)
            d = await asyncio.to_thread(long.add, incoming, title, True)
        finally:
            incoming.unlink(missing_ok=True)
    line.add(jobs.LONG + d["id"], "read", away=not share.ours(request))
    return web.json_response({"id": d["id"]})


async def long_one(request):
    """One long video: what was said and which moments are good; changing that; making shorts of them."""
    import asyncio
    id_ = request.match_info["id"]
    if request.method == "DELETE":
        if any(j["reel"] == jobs.LONG + id_ and j["state"] in ("working", "stopping") for j in line.all):
            raise ReelError("Work on this video is still going on. Stop it first.")
        line.stop(reel=jobs.LONG + id_)
        await asyncio.to_thread(long.remove, id_)
        return web.json_response({})
    if request.method == "POST":
        body, d = await request.json(), long.load(id_)
        away, claude = not share.ours(request), request.headers.get("X-Reel-Who") == "claude"
        if "moments" in body:          # chosen by hand, or by Claude or a script that read the words
            new = long.checked(d, body["moments"])
            if not new:
                raise ReelError("None of these can be used. `from` and `to` are numbers of sentences; a short is 3 seconds to 3 minutes.")
            long.change(id_, lambda d: d.update(moments=long._with_ids(new, d) if body.get("instead") else [*d["moments"], *long._with_ids(new, {"moments": []})]))
        if isinstance(body.get("edit"), dict):          # other words at the beginning or the end, another title
            e = body["edit"]
            old = next((m for m in d["moments"] if m["id"] == e.get("id")), None)
            fits = long.checked(d, [{**old, **{k: e[k] for k in ("from", "to", "title") if k in e}}]) if old else []
            if not fits:
                raise ReelError("A short is 3 seconds to 3 minutes.")
            long.change(id_, lambda d: [m.update(fits[0]) for m in d["moments"] if m["id"] == old["id"]])
        for key, allowed in (("shape", project.SHAPES), ("caption", letters.STYLES), ("headline", (True, False))):
            if isinstance(body.get(key), (str, bool)) and body[key] in allowed:
                long.change(id_, lambda d, key=key: d.update({key: body[key]}))
        if str(body.get("again")) in long.LENGTHS:          # the studio's own choice, for another length
            long.change(id_, lambda d: d.update(moments=long._with_ids(long.best(d, body["again"]), d), by="studio"))
        if str(body.get("claude")) in long.LENGTHS:
            if away or claude:
                raise ReelError("Read the words and choose yourself: `reel shorts`." if claude else "This can only be done on the computer itself.")
            line.add(jobs.LONG + id_, "choose", body["claude"])
        if body.get("read"):
            line.add(jobs.LONG + id_, "read", away=away)
        have = {m["id"] for m in long.load(id_)["moments"]}
        going = {j["item"] for j in line.all if j["reel"] == jobs.LONG + id_ and j["kind"] == "short" and j["state"] in ("waiting", "working")}
        for m in dict.fromkeys(map(str, body.get("make") or [])):
            if m in have - going:
                line.add(jobs.LONG + id_, "short", m, away=away)
    return web.json_response(await asyncio.to_thread(long.view, id_))


async def long_file(request):
    """The long video itself, for playing a moment on the page."""
    path = long.source(long.load(request.match_info["id"]))
    return web.FileResponse(path, headers={"Content-Type": mimetypes.guess_type(path.name)[0] or "video/mp4"})


async def tone(request):
    """One of the studio's own sounds, so the page can play it."""
    import asyncio
    import io
    import wave

    import numpy as np
    make_it = SOUNDS.get(request.match_info["sound"])
    if make_it is None:
        raise web.HTTPNotFound()
    x, box = await asyncio.to_thread(make_it), io.BytesIO()
    with wave.open(box, "wb") as w:
        w.setparams((1, 2, SR, 0, "NONE", ""))
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return web.Response(body=box.getvalue(), content_type="audio/wav", headers={"Cache-Control": "max-age=86400"})


async def file(request):
    name, path = request.match_info["name"], request.match_info["path"]
    target = project.inside(project.folder(name), path)
    if target is None or target.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".mp4", ".webm", ".flac", ".wav", ".mp3"):
        raise web.HTTPNotFound()
    return web.FileResponse(target, headers={"Content-Type": mimetypes.guess_type(target.name)[0] or "application/octet-stream"})


def build() -> web.Application:
    app = web.Application(middlewares=[guard], client_max_size=4 * 1024 * 1024)
    app.add_routes([web.get("/", page), web.get("/api", state), web.get("/api/engine", health), web.get("/api/computer", this_computer), web.get("/api/downloads", downloads), web.post("/api/downloads", want), web.post("/api/reels", new), web.get("/api/reels/{name}", one),
                    web.put("/api/reels/{name}", write), web.post("/api/reels/{name}/work", work), web.post("/api/stop", stop), web.post("/api/pause", pause), web.post("/api/close", close),
                    web.get("/files/{name}/{path:.+}", file), web.get("/sounds/{sound}", tone), web.get("/api/claude", claude), web.delete("/api/reels/{name}", remove), web.post("/api/reels/{name}/copy", copy), web.get("/api/reels/{name}/subtitles", srt), web.get("/api/reels/{name}/cover", cover), web.get("/api/reels/{name}/wave", wave), web.get("/api/reels/{name}/pulse", pulse), web.post("/api/long", longs), web.get("/api/long/{id}", long_one), web.post("/api/long/{id}", long_one), web.delete("/api/long/{id}", long_one), web.get("/api/long/{id}/file", long_file), web.get("/api/looks", looks_), web.post("/api/luts", luts), web.get("/api/plan", plan), web.post("/api/plan", plan), web.get("/api/plan/posting-plan.ics", plan_calendar), web.post("/api/plan/{id}/file", plan_file), web.get("/api/plan/{id}/file", plan_file), web.get("/api/plan/{id}/cover", plan_cover), web.get("/api/post", posting), web.post("/api/post", posting), web.get("/api/share", share.share), web.put("/api/share", share.share), web.post("/api/open", share.open_),
                    web.get("/api/reels/{name}/versions", versions), web.post("/api/reels/{name}/versions", versions), web.get("/api/reels/{name}/other", other_file), web.post("/api/reels/{name}/keep", keep), web.post("/api/reels/{name}/show", show), web.post("/api/reels/{name}/listen", listen),
                    web.get("/api/paid", paid_), web.put("/api/paid", paid_), web.get("/api/paid/find", paid_find), web.get("/api/rent", rented), web.post("/api/rent", rented), web.post("/api/reels/{name}/no", ask_no), web.get("/api/settings", settings), web.put("/api/settings", settings), web.post("/api/first", first), web.get("/api/reels/{name}/talk", talk), web.post("/api/reels/{name}/talk", say),
                    web.post("/api/reels/{name}/talk/stop", hush), web.post("/api/reels/{name}/bring", bring), web.static("/web", WEB), web.static("/fonts", config.FONT.parent)])
    return app


def main() -> None:
    import asyncio
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    config.PROJECTS.mkdir(parents=True, exist_ok=True)
    line.after = director.finished
    line.begin()
    post.begin()

    async def run() -> None:
        share._runner = web.AppRunner(build())
        await share._runner.setup()
        await web.TCPSite(share._runner, "127.0.0.1", config.PORT).start()
        log.info("The studio is open at %s", config.URL)
        if config.load().get("share"):
            try:
                await share.turn(True)
            except OSError:
                log.warning("Other devices cannot open the studio: that address is taken.")
        await asyncio.Event().wait()
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
