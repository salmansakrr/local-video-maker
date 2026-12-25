"""Opening the studio on your phone: off until you turn it on, only in your own network, and only with a code."""
from __future__ import annotations

import hmac
import logging
import secrets
import socket
import time

from aiohttp import web

from . import config

log = logging.getLogger("reel.share")
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"
# Not from another device: Claude (it costs money), settings, installing, opening folders, closing, putting videos online, and taking films away.
OWNER = ("/api/claude", "/api/settings", "/api/downloads", "/api/close", "/api/share", "/api/computer", "/api/luts", "/api/paid", "/api/rent", "/api/post")
OWNER_END = ("/talk", "/talk/stop", "/show")
_site: web.TCPSite | None = None
_runner: web.AppRunner | None = None
_wrong: list[float] = []


def address() -> str:
    """This computer's address in the home network. Nothing is sent; the system only says which way it would go."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return ""


def code() -> str:
    c = config.load().get("share_code")
    return c or config.save(share_code="".join(secrets.choice(LETTERS) for _ in range(10)))["share_code"]


def ours(request: web.Request) -> bool:
    return request.remote in ("127.0.0.1", "::1")


def allowed(request: web.Request) -> bool:
    return hmac.compare_digest(request.cookies.get("reel_key", "").encode(), config.load().get("share_key", "").encode() or b"-")


def owner_only(request: web.Request) -> bool:
    path = request.path.rstrip("/")
    return path.startswith(OWNER) or path.endswith(OWNER_END) or (request.method == "DELETE")


DOOR = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Local Video Maker</title><link rel="stylesheet" href="/web/style.css">
<main class="door"><h1>Open the studio</h1><p class="say">Type the code that stands under “This computer” on the computer itself.</p>
<form id="f"><input id="c" autocomplete="off" autocapitalize="none" aria-label="Code" maxlength="20"><button class="main">Open</button></form><p id="e" role="alert"></p></main>
<script>f.onsubmit=async e=>{e.preventDefault();const r=await fetch('/api/open',{method:'POST',headers:{'X-Reel':'1','Content-Type':'application/json'},body:JSON.stringify({code:c.value})});if(r.ok)location.href='/';else document.getElementById('e').textContent=(await r.json()).error}</script></html>"""


async def open_(request: web.Request) -> web.Response:
    now = time.time()
    _wrong[:] = [t for t in _wrong if now - t < 600]
    if len(_wrong) >= 8:
        return web.json_response({"error": "Too many wrong codes. Wait ten minutes."}, status=429)
    given = str((await request.json()).get("code", "")).strip().lower()
    if not config.load().get("share") or not hmac.compare_digest(given.encode(), code().encode()):
        _wrong.append(now)
        return web.json_response({"error": "That is not the code."}, status=403)
    answer = web.json_response({"ok": True})
    answer.set_cookie("reel_key", config.load()["share_key"], max_age=30 * 86400, httponly=True, samesite="Strict")
    return answer


async def turn(on: bool) -> None:
    global _site
    if _site:
        await _site.stop()
        _site = None
    if on and _runner and address():
        _site = web.TCPSite(_runner, address(), config.PORT)
        await _site.start()
        log.info("Other devices may open the studio at http://%s:%s", address(), config.PORT)


async def share(request: web.Request) -> web.Response:
    if request.method == "PUT":
        body = await request.json()
        on = body.get("on", config.load().get("share")) is True
        if body.get("new") or not config.load().get("share_key"):          # a new code also closes every device that was open
            config.save(share_code="".join(secrets.choice(LETTERS) for _ in range(10)), share_key=secrets.token_urlsafe(32))
        config.save(share=on)
        await turn(on)
    c = config.load()
    return web.json_response({"on": bool(c.get("share")), "running": _site is not None, "code": c.get("share_code", "") if c.get("share") else "", "url": f"http://{address()}:{config.PORT}" if address() else ""})

