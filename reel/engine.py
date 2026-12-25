"""Talks to the engine (ComfyUI): starts it when needed, sends a job, waits, brings the file back."""
from __future__ import annotations

import base64
import ipaddress
import json
import logging
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Callable

from . import config, keys, models
from .project import ReelError

log = logging.getLogger("reel.engine")
START_WAIT, FROZEN_AFTER = 300, 25 * 60          # a shot takes 5 to 7 minutes on a 16 GB card
_mine: subprocess.Popen | None = None            # only an engine we started ourselves is ever stopped


class _Stay(urllib.request.HTTPRedirectHandler):
    """A password must never travel on to another address."""
    def redirect_request(self, *a, **k):
        return None


_open = urllib.request.build_opener(_Stay).open


def away(url: str = "") -> bool:
    """Is the engine on another computer?"""
    return urllib.parse.urlparse(url or config.load()["engine_url"]).hostname not in ("127.0.0.1", "localhost", "::1")


def _call(path: str, data: bytes | None = None, kind: str = "application/json", timeout: float = 30, url: str = "", login: str | None = None) -> bytes:
    url = url or config.load()["engine_url"]
    if login is None:
        kept = keys.get("engine") or {}
        login = kept.get("login", "") if kept.get("url") == url else ""          # only ever sent to the computer it belongs to
    request = urllib.request.Request(url + path, data, {"User-Agent": "local-video-maker", **({"Content-Type": kind} if data is not None else {}), **({"Authorization": login} if login else {})})
    with _open(request, timeout=timeout) as reply:
        return reply.read()


def _at_home(url: str) -> bool:
    try:
        return ipaddress.ip_address(urllib.parse.urlparse(url).hostname or "").is_private
    except ValueError:
        return False


def connect(url: str, password: str) -> dict:
    """Tries an engine on another computer. Providers protect it in two ways (a password for the browser's sign-in, or a token), so both are tried; what works is kept."""
    ways = [""] if not password else ["Basic " + base64.b64encode(f"reel:{password}".encode()).decode(), "Bearer " + password]
    if password and not url.startswith("https://") and away(url) and not _at_home(url):
        raise ReelError("This address begins with http://, so the password could be read on its way. Use the https:// address your provider shows.")
    refused = False
    for login in ways:
        try:
            info = json.loads(_call("/system_stats", timeout=20, url=url, login=login))
            info["system"]
        except urllib.error.HTTPError as exc:
            refused = refused or exc.code in (301, 302, 303, 307, 401, 403)
            continue
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if not state(info)["answers"]:
            continue
        keys.put("engine", {"url": url, "login": login} if login else None)
        config.save(engine_url=url)
        return state(info)
    raise ReelError(("It answers, but the password is not right." if password else "It answers, but it wants a password. Put in the one you chose at your provider.") if refused else
                    "Nothing answers at that address. A rented computer can take up to half an hour the first time. Check that it is running and that you copied the whole address.")


def state(info: dict | None = None) -> dict:
    """What the engine has, for the page."""
    if info is None:
        try:
            info = json.loads(_call("/system_stats", timeout=10))
        except (OSError, ValueError):
            return {"answers": False, "away": away()}
    try:
        card, ready = (info.get("devices") or [{}])[0], {}
        name, gb = str(card.get("name", "")).removeprefix("cuda:0 ").split(" : ")[0][:80], round(float(card.get("vram_total", 0)) / 2**30)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):          # something answers, but it is not an engine
        return {"answers": False, "away": away()}
    for part in ("film", "pictures", "music"):
        try:
            files(part)
            ready[part] = True
        except (ReelError, AttributeError, IndexError, KeyError, TypeError, ValueError, OSError):
            ready[part] = False
    return {"answers": True, "away": away(), "card": name, "gb": gb, "ready": ready}


def alive() -> bool:
    try:
        _call("/system_stats", timeout=10)
        return True
    except (OSError, urllib.error.URLError):
        return False


def installed() -> bool:
    return (Path(config.load()["engine_dir"]) / "main.py").is_file()


def start() -> None:
    """Uses an engine that already answers; otherwise starts ours and waits for it."""
    global _mine
    if alive():
        return
    c = config.load()
    if away():
        raise ReelError(f"The video engine at {c['engine_url']} does not answer. Is the other computer running? To film here again, choose this under This computer.")
    if not installed():
        raise ReelError("The video engine is not installed. Run:  python install.py --engine")
    port = urllib.parse.urlparse(c["engine_url"]).port or 8188
    folder = Path(c["engine_dir"])
    if _mine is None or _mine.poll() is not None:
        python = folder.parent / "venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        with (config.HOME / "engine.log").open("w", encoding="utf-8") as out:
            _mine = subprocess.Popen([str(python if python.exists() else sys.executable), "main.py", "--port", str(port), "--disable-auto-launch",
                                      *c["engine_flags"]], cwd=folder, stdout=out, stderr=subprocess.STDOUT)
        log.info("Started the engine (process %s)", _mine.pid)
    until = time.time() + START_WAIT
    while time.time() < until:
        if alive():
            return
        if _mine.poll() is not None:
            raise ReelError("The video engine stopped while starting. The reason is at the end of engine.log.")
        time.sleep(2)
    raise ReelError("The video engine did not start within five minutes. Look at engine.log.")


def stop() -> None:
    global _mine
    if _mine is not None and _mine.poll() is None:
        _mine.terminate()
        try:
            _mine.wait(20)
        except subprocess.TimeoutExpired:
            _mine.kill()
    _mine = None


def has(node: str, field: str) -> set[str]:
    """The files the engine can see for one kind of model."""
    try:
        info = json.loads(_call(f"/object_info/{node}"))
        spec = info[node]["input"]["required"][field]
        options = spec[0] if isinstance(spec[0], list) else spec[1].get("options", [])
        return set(options)
    except (KeyError, IndexError, TypeError, OSError, ValueError):
        return set()


ROLES = {"film": {"model": ("film_int8", "film_q8", "film_q4", "film_small"), "reader": ("reader", "reader_small"), "decoder": ("decoder_light", "decoder"), "voice": ("voice",), "doubler": ("doubler",)},
         "qwen": {"model": ("qwen_int8", "qwen_q4"), "fast": ("qwen_fast",), "reader": ("qwen_reader",), "decoder": ("qwen_decoder",)},
         "klein": {"model": ("klein",), "reader": ("klein_reader",), "decoder": ("klein_decoder",)}, "music": {"model": ("ace",)}}


def files(part: str) -> dict:
    """The model files to use for film, pictures or music: the ones chosen in config.json, else the best that are here."""
    here = {"unet": has("UNETLoader", "unet_name") | has("UnetLoaderGGUF", "unet_name"), "text_encoders": has("CLIPLoader", "clip_name"), "vae": has("VAELoader", "vae_name"),
            "loras": has("LoraLoaderModelOnly", "lora_name"), "checkpoints": has("CheckpointLoaderSimple", "ckpt_name"), "latent_upscale_models": has("LatentUpscaleModelLoader", "model_name")}
    chosen = config.load()["use"].get(part)
    wanted = models.SETS[part][chosen]["files"] if chosen in models.SETS.get(part, {}) else []
    gone: list[str] = []
    for kind in (("klein", "qwen") if chosen == "klein" else ("qwen", "klein")) if part == "pictures" else (part,):
        out, missing = {}, []
        for role, options in ROLES[kind].items():
            ready = [k for k in sorted(options, key=lambda k: k not in wanted) if models.filename(k) in here[models.FILES[k][0]]]
            if ready:
                out[role] = models.filename(ready[0])
            else:
                missing.append(models.filename(options[-1]))
        if not missing:
            return out
        gone = gone or missing
    raise ReelError(f"The {part} model is not complete on {'the other computer' if away() else 'this computer'} (missing: {', '.join(gone)}). " + ("Run the setup command there, see This computer." if away() else f"Run:  python install.py --models {part}"))


def upload(path: Path) -> str:
    """Puts a picture in the engine and returns the name it has there."""
    edge, name = uuid.uuid4().hex, f"reel_{path.parent.parent.name}_{path.name}"
    body = (f'--{edge}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\nContent-Type: image/png\r\n\r\n').encode() + path.read_bytes() + (
        f'\r\n--{edge}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n--{edge}--\r\n').encode()
    return json.loads(_call("/upload/image", body, f"multipart/form-data; boundary={edge}", 60))["name"]


def cancel(prompt_id: str) -> None:
    """Takes one job of ours out of the line, or stops it when it is the one being made."""
    try:
        _call("/queue", json.dumps({"delete": [prompt_id]}).encode())
        running = json.loads(_call("/queue"))["queue_running"]
        if running and running[0][1] == prompt_id:
            _call("/interrupt", json.dumps({"prompt_id": prompt_id}).encode())
    except (OSError, ValueError, KeyError) as exc:
        log.warning("Could not cancel %s: %s", prompt_id, exc)


def _why(reply: dict) -> str:
    text = json.dumps(reply)
    if "not in list" in text or "not in []" in text:
        return "A model file is missing. Run:  python install.py --check"
    return "The engine refused this job: " + str((reply.get("error") or {}).get("message", text))[:300]


def run(graph: dict, target: Path, stopped: Callable[[], bool] = lambda: False, say: Callable[[str], None] = lambda text: None) -> float:
    """Sends one job, waits for it, saves its file as `target`. Returns the seconds it took."""
    try:
        reply = json.loads(_call("/prompt", json.dumps({"prompt": graph, "client_id": "local-video-maker"}).encode(), timeout=60))
    except urllib.error.HTTPError as exc:
        raise ReelError(_why(json.loads(exc.read() or b"{}"))) from exc
    pid, began, missed = reply["prompt_id"], None, 0
    while True:
        if stopped():
            cancel(pid)
            raise ReelError("Stopped.")
        time.sleep(2)
        try:
            done = json.loads(_call(f"/history/{pid}")).get(pid)
            line = json.loads(_call("/queue"))
            missed = 0
        except (OSError, ValueError):            # a busy computer answers late; ask again before giving up
            missed += 1
            if missed > 30:
                raise ReelError("The video engine stopped answering.") from None
            continue
        if done:
            break
        running = any(job[1] == pid for job in line["queue_running"])
        if running and began is None:
            began = time.time()
            say("working")
        elif not running and not any(job[1] == pid for job in line["queue_pending"]):
            if json.loads(_call(f"/history/{pid}")).get(pid):
                continue
            raise ReelError("The engine lost this job, probably because it was restarted.")
        if began and time.time() - began > FROZEN_AFTER:
            cancel(pid)
            stop()
            raise ReelError("The engine was frozen on this job, so it was stopped.")
    status = done.get("status", {})
    if status.get("status_str") == "error":
        text = " ".join(str(m[1].get("exception_message", "")) for m in status.get("messages", []) if m[0] == "execution_error")
        if "memory" in text.lower():
            raise ReelError("The graphics card ran out of memory. Close games and other video programs, or use the smaller film model.")
        raise ReelError("The engine reported an error: " + (text.strip()[:300] or "see its log"))
    files = [f for out in done["outputs"].values() for items in out.values() if isinstance(items, list) for f in items if isinstance(f, dict) and f.get("filename")]
    files = [f for f in files if f["filename"].lower().endswith(target.suffix)]
    if not files:
        raise ReelError("The job finished without a file.")
    part = target.with_suffix(target.suffix + ".part")
    part.write_bytes(_call("/view?" + urllib.parse.urlencode({"filename": files[-1]["filename"], "subfolder": files[-1].get("subfolder", ""), "type": files[-1].get("type", "output")}), timeout=120))
    part.replace(target)
    return time.time() - (began or time.time())
