"""The studio page and the small web address the command line talks to. Only this computer can reach it."""
from __future__ import annotations

import json
import logging
import mimetypes
from pathlib import Path

from aiohttp import web

from . import __version__, computer, config, engine, jobs, make, models, project
from .effects import SOUNDS, VOICES
from .project import ReelError

log = logging.getLogger("reel.server")
WEB = Path(__file__).resolve().parent / "web"
line = jobs.Jobs()


@web.middleware
async def guard(request: web.Request, handler):
    """Other websites open in the same browser must not be able to use the studio, so changes need a header a page elsewhere cannot send."""
    host = request.host.rsplit(":", 1)[0]
    if host not in ("127.0.0.1", "localhost"):
        return web.json_response({"error": "The studio only answers on this computer."}, status=403)
    if request.method not in ("GET", "HEAD") and request.headers.get("X-Reel") != "1":
        return web.json_response({"error": "This request did not come from the studio."}, status=403)
    try:
        return await handler(request)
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
                        "done": bool(project.tries(n, "cut", "reel"))})
        except ReelError as exc:
            out.append({"name": n, "title": n, "error": str(exc), "shots": 0, "filmed": 0, "done": False})
    return web.json_response({"version": __version__, "home": str(config.HOME), "projects": str(config.PROJECTS), "reels": out, "paused": line.paused,
                              "jobs": line.all[-60:], "now": jobs.now(line), "sounds": list(SOUNDS), "voices": list(VOICES)})


async def health(request):
    import asyncio
    up = await asyncio.to_thread(engine.alive)
    return web.json_response({"engine": up, "installed": engine.installed(), "address": config.load()["engine_url"]})


async def this_computer(request):
    """What this computer is, what suits it, and what is already here."""
    import asyncio
    here = await asyncio.to_thread(computer.look, Path(config.load()["models_dir"]))
    ready = {}
    for part in models.SETS:
        try:
            ready[part] = await asyncio.to_thread(engine.files, part)
        except ReelError:
            ready[part] = None
    return web.json_response({"computer": here, "advice": models.advise(here), "ready": ready, "engine": await asyncio.to_thread(engine.alive), "installed": engine.installed(), "home": str(config.HOME)})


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
    project.save(name, plan)
    return web.json_response(full(name))


async def work(request):
    """Puts jobs in the line. kind 'all' means everything that is still missing."""
    name, body = request.match_info["name"], await request.json()
    data, kind = project.load(name), str(body.get("kind", ""))
    wrong = project.problems(name, data)
    if wrong and kind in ("all", "draw", "film"):
        raise ReelError("Fix this first: " + " ".join(wrong[:4]))
    items = [str(i) for i in body.get("items", [])]
    if kind == "all":
        todo = jobs.everything_missing(name)
    elif kind in ("draw", "film", "music"):
        todo = [(kind, i) for i in (items or make.missing(name, {"draw": "pictures", "film": "shots", "music": "music"}[kind]))]
    elif kind == "watchtake":
        todo = [(kind, i) for i in items]
    else:
        todo = [(kind, "")]
    return web.json_response({"jobs": [line.add(name, k, i) for k, i in todo]})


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


async def file(request):
    name, path = request.match_info["name"], request.match_info["path"]
    root = project.folder(name).resolve()
    target = (root / path).resolve()
    if not target.is_relative_to(root) or not target.is_file() or target.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".mp4", ".flac", ".wav", ".mp3"):
        raise web.HTTPNotFound()
    return web.FileResponse(target, headers={"Content-Type": mimetypes.guess_type(target.name)[0] or "application/octet-stream"})


def build() -> web.Application:
    app = web.Application(middlewares=[guard], client_max_size=4 * 1024 * 1024)
    app.add_routes([web.get("/", page), web.get("/api", state), web.get("/api/engine", health), web.get("/api/computer", this_computer), web.post("/api/reels", new), web.get("/api/reels/{name}", one),
                    web.put("/api/reels/{name}", write), web.post("/api/reels/{name}/work", work), web.post("/api/stop", stop), web.post("/api/pause", pause), web.post("/api/close", close),
                    web.get("/files/{name}/{path:.+}", file), web.static("/web", WEB), web.static("/fonts", config.FONT.parent)])
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    config.PROJECTS.mkdir(parents=True, exist_ok=True)
    line.begin()
    web.run_app(build(), host="127.0.0.1", port=config.PORT, print=lambda *_: log.info("The studio is open at %s", config.URL))


if __name__ == "__main__":
    main()
