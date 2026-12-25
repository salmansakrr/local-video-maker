"""Paid models that run elsewhere, on fal.ai, with the person's own key. Nothing here is used until somebody puts in a key and says yes to a price.

How money is kept safe:
  - fal is asked what exactly this request costs before it is sent; the answer is shown and written down
  - a limit for the month, set by the person; what would go over it is not sent
  - a request that was sent is remembered, so a restart picks it up again and never pays twice
Any model on fal can be used: its own description says which settings it has, and `build` fills in the ones a film needs.
"""
from __future__ import annotations

import base64
import ipaddress
import json
import logging
import math
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

from . import config, keys
from .project import ReelError

log = logging.getLogger("reel.paid")
QUEUE, REST, API, SITE = "https://queue.fal.run/", "https://rest.fal.ai", "https://api.fal.ai/v1", "https://fal.ai"
SPENT = config.HOME / "spent.json"
SAFE = ("https://",)          # files are only sent and fetched over a closed line
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]*(/[A-Za-z0-9][A-Za-z0-9._\-]*){1,6}")
KINDS = {"film": "film", "draw": "pictures", "music": "music"}          # the job, and the part of the studio it belongs to
LONGEST, BIGGEST = 40 * 60, 500 * 1024 * 1024

# Read on fal's own pages on 25 December 2026. `price`: dollars for a second of film, a picture or a second of music, only used when fal gives no exact price.
# "Ranked" is the picture-to-video board of arena.ai of 21 December 2026, or of artificialanalysis.ai (with sound) where it says so.
MODELS = {
    "film": [
        {"id": "google/gemini-omni-flash/v1.2/image-to-video", "text": "google/gemini-omni-flash/v1.2/text-to-video", "name": "Gemini Omni Flash 1.2", "why": "Ranked 3rd, at a tenth of the price of Seedance.", "price": {"720p": .0819, "1080p": .1229, "4k": .2457}},
        {"id": "kling/v4.5-preview/image-to-video", "text": "kling/v4.5-preview/text-to-video", "name": "Kling 4.5 Preview", "why": "Ranked 1st on artificialanalysis.ai. A preview, so it can change.", "price": {"480p": .066, "1080p": .246}},
        {"id": "bytedance/seedance-2.6/image-to-video", "text": "bytedance/seedance-2.6/text-to-video", "name": "Seedance 2.6", "why": "Ranked 2nd on both boards. The dearest here.", "price": {"720p": .505, "1080p": 1.244}},
        {"id": "meta/muse-video-2/image-to-video", "text": "meta/muse-video-2/text-to-video", "name": "Muse Video 2", "why": "Ranked 1st. Only 720p.", "price": {"720p": .08}},
        {"id": "alibaba/happy-wan/image-to-video", "text": "alibaba/happy-wan/text-to-video", "name": "HappyWan", "why": "Ranked 5th on artificialanalysis.ai.", "price": {"720p": .10, "1080p": .20}},
        {"id": "minimax/h3-max/image-to-video", "text": "minimax/h3-max/text-to-video", "name": "MiniMax H3 Max", "why": "The bigger brother of H3, which is ranked 4th.", "price": {"768P": .08, "1080P": .16}},
        {"id": "fal-ai/veo3.1/fast/image-to-video", "text": "fal-ai/veo3.1/fast", "name": "Veo 3.1 Fast", "why": "Google. Shots of 4, 6 or 8 seconds.", "price": {"720p": .15, "1080p": .15, "4k": .35}},
        {"id": "lightricks/ltx-2.5/image-to-video/pro", "text": "lightricks/ltx-2.5/text-to-video/pro", "name": "LTX-2.5 Pro", "why": "The family this studio films with on your own card. Shots of 6, 8 or 10 seconds.", "price": {"720p": .12, "1080p": .17}}],
    "pictures": [
        {"id": "bytedance/seedream/v5.5/edit", "text": "bytedance/seedream/v5.5/text-to-image", "name": "Seedream 5.5", "why": "About five to eight cents for a picture.", "price": .08},
        {"id": "google/nano-banana-3/edit", "text": "google/nano-banana-3", "name": "Nano Banana 3", "why": "Google. fal says the exact price before each picture.", "price": None},
        {"id": "openai/gpt-image-2.6/sunburst/edit", "text": "openai/gpt-image-2.6/sunburst/text-to-image", "name": "GPT Image 2.6", "why": "OpenAI. fal says the exact price before each picture.", "price": None},
        {"id": "blackforestlabs/flux-3.1/edit-image", "text": "blackforestlabs/flux-3.1/text-to-image", "name": "FLUX 3.1", "why": "Six cents for a picture.", "price": .06}],
    "music": [
        {"id": "google/lyria-3.5", "text": "google/lyria-3.5", "name": "Lyria 3.5", "why": "Google. Ten cents for a piece; it decides the length itself.", "price": .10},
        {"id": "elevenlabs/music/v2.5", "text": "elevenlabs/music/v2.5", "name": "ElevenLabs Music 2.5", "why": "Sixty cents for every minute that is begun.", "price": .02}],
}
_lock = threading.RLock()
_known: dict[str, tuple[float, dict]] = {}


# ---- talking to fal ----
class _Stay(urllib.request.HTTPRedirectHandler):
    """A key must never travel on to another address."""
    def redirect_request(self, *a, **k):
        return None


_open = urllib.request.build_opener(_Stay).open


def _why(status: int, body: str) -> str:
    low = body.lower()
    if status == 401:
        return "fal refused the key. Put in a new one under This computer."
    if status in (402, 403) and any(w in low for w in ("balance", "locked", "credit", "exhaust")) or status == 402:
        return "The fal account is out of credit. Top it up at fal.ai, then try again."
    if status == 403:
        return "fal does not allow this with your key."
    if status == 404:
        return "fal does not offer this model any more. Choose another one under This computer."
    if status == 422:
        try:
            said = "; ".join(str(e.get("msg", "")) for e in json.loads(body)["detail"])[:200]
        except (ValueError, KeyError, TypeError, AttributeError):
            said = ""
        return "The paid model did not accept this" + (f": {said}" if said else ". Try other words or another picture.")
    if status == 429:
        return "fal is busy or your account is at its limit. Try again in a minute."
    return f"fal answered with an error ({status}). Try again later."


def _ask(url: str, data=None, method: str | None = None, key: str | None = "", timeout: float = 40, **headers):
    """JSON in, JSON out. The key goes along only to fal's own addresses."""
    if not url.startswith((QUEUE, REST + "/", API + "/", SITE + "/")):
        raise ReelError("fal sent an address that is not its own, so nothing was done.")
    head = {"User-Agent": "local-video-maker", "Accept": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}}
    if data is not None:
        head["Content-Type"] = "application/json"
    key = keys.get("fal") if key == "" else key
    if key:
        head["Authorization"] = f"Key {key}"
    request = urllib.request.Request(url, None if data is None else json.dumps(data).encode(), head, method=method)
    try:
        with _open(request, timeout=timeout) as reply:
            return json.loads(reply.read(50_000_000) or b"{}")
    except urllib.error.HTTPError as exc:
        body = exc.read(4000).decode("utf-8", "replace")
        log.warning("fal answered %s to %s: %s", exc.code, url.split("?")[0], body[:300])
        error = ReelError(_why(exc.code, body))
        error.status = exc.code
        raise error from None
    except (OSError, ValueError) as exc:
        raise ReelError("fal could not be reached. Check the internet connection.") from exc


# ---- which model ----
def mine() -> dict:
    """What the person chose: {"film": id or "", ...}, the models they added, their limit."""
    c = config.load()["paid"]
    return {"with": {part: c.get("with", {}).get(part, "") for part in MODELS}, "own": [m for m in c.get("own", []) if m.get("part") in MODELS], "limit": float(c.get("limit", 10)), "size": c.get("size", "1080p"), "claude": bool(c.get("claude"))}


def offered(part: str) -> list[dict]:
    return [*MODELS[part], *[m for m in mine()["own"] if m["part"] == part]]


def model(part: str, id_: str) -> dict | None:
    return next((m for m in offered(part) if m["id"] == id_), None)


def who(kind: str, item: dict) -> str:
    """Who makes this one: "" for the studio's own engine, or a paid model. A plan may name a model, but only one the person has in their own list."""
    part = KINDS.get(kind)
    if part is None or not keys.get("fal"):
        return ""
    wish = str(item.get("with", ""))
    if wish == "here":
        return ""
    if wish and model(part, wish):
        return wish
    chosen = mine()["with"][part]
    return chosen if chosen and model(part, chosen) else ""


def describe(id_: str) -> dict:
    """The settings a model has, from its own description on fal. Kept for a day."""
    if not ID.fullmatch(id_):
        raise ReelError("A model on fal is named like  kling/v4/image-to-video")
    old = _known.get(id_)
    if old and time.time() - old[0] < 86400:
        return old[1]
    d = _ask(f"{SITE}/api/openapi/queue/openapi.json?endpoint_id={urllib.parse.quote(id_, safe='')}", key=None)
    try:
        have = d["components"]["schemas"]
        post = next(v["post"] for v in d["paths"].values() if "post" in v)
        ref = post["requestBody"]["content"]["application/json"]["schema"]["$ref"].rsplit("/", 1)[1]
        out = {}
        for k, v in have[ref]["properties"].items():
            kinds = [x for x in v.get("anyOf", v.get("oneOf", [v])) if x.get("type") != "null"] or [{}]
            kinds = [have[x["$ref"].rsplit("/", 1)[1]] if "$ref" in x else x for x in kinds]
            spec = {"type": next((x["type"] for x in kinds if "type" in x), ""), "default": v.get("default")}
            for limit in ("enum", "minimum", "maximum", "maxLength", "maxItems"):
                found = v.get(limit, next((x[limit] for x in kinds if limit in x), None))
                if found is not None:
                    spec[limit] = found
            spec["object"] = any(x.get("type") == "object" for x in kinds)
            out[k] = spec
        out = {"settings": out, "needs": have[ref].get("required", [])}
    except (KeyError, StopIteration, TypeError, AttributeError):
        raise ReelError(f"fal has no usable description of {id_}.") from None
    _known[id_] = (time.time(), out)
    return out


START = ("start_image_url", "image_url", "first_frame_url", "first_frame_image", "input_image_url", "start_frame_url")
END = ("end_image_url", "last_frame_url", "last_frame_image", "tail_image_url", "end_frame_url")
MANY = ("image_urls", "input_image_urls", "reference_image_urls", "images")
SHAPE = {"tall": "9:16", "wide": "16:9", "square": "1:1"}
SIDE = {"480p": 480, "540p": 540, "720p": 720, "768p": 768, "1080p": 1080, "1440p": 1440, "2k": 1440, "2160p": 2160, "4k": 2160}


def _length(spec: dict, seconds: float):
    """The shortest length the model offers that is long enough. The edit cuts the rest."""
    options = spec.get("enum")
    if options:
        numbers = sorted((float(m[0]), o) for o in options if (m := re.match(r"\d+(\.\d+)?", str(o))))
        if not numbers:
            return None
        return next((o for n, o in numbers if n >= seconds - .01), numbers[-1][1])
    n = min(max(seconds, spec.get("minimum", 0)), spec.get("maximum", 1e9))
    return round(n, 2) if spec["type"] == "number" else str(math.ceil(n)) if spec["type"] == "string" else math.ceil(n)


def _size(spec: dict, wanted: str):
    options = [o for o in spec.get("enum", []) if str(o).lower() in SIDE]
    if not options:
        return None
    goal = SIDE[wanted]
    fits = [o for o in options if SIDE[str(o).lower()] <= goal]
    return max(fits, key=lambda o: SIDE[str(o).lower()]) if fits else min(options, key=lambda o: SIDE[str(o).lower()])


def build(id_: str, words: str, *, shape: str = "tall", seconds: float | None = None, start: str = "", end: str = "", refs: list[str] = (), avoid: str = "", seed: int | None = None, size: str = "1080p") -> dict:
    """The request for one model, using only settings that this model has."""
    d = describe(id_)
    has, out = d["settings"], {}
    if "prompt" not in has:
        raise ReelError(f"{id_} does not take a description in words, so the studio cannot use it.")
    out["prompt"] = words[:has["prompt"].get("maxLength", 100_000)]
    if start:
        field = next((f for f in START if f in has), None)
        if field:
            out[field] = start
        elif (many := next((f for f in MANY if f in has), None)):
            out[many] = [start]
        else:
            raise ReelError(f"{id_} cannot begin with a picture. Choose another model, or a shot without a picture.")
    if end:
        field = next((f for f in END if f in has), None)
        if field is None:
            raise ReelError(f"{id_} cannot end on a picture. Choose another model for this shot, or take the last picture away.")
        out[field] = end
    if refs:
        many, one = next((f for f in MANY if f in has), None), next((f for f in START if f in has), None)
        if many:
            out[many] = list(refs)[:has[many].get("maxItems") or 10]
        elif one:
            out[one] = refs[0]
        else:
            raise ReelError(f"{id_} cannot look at other pictures, so faces would not stay the same.")
    if seconds:
        if "duration" in has and (n := _length(has["duration"], seconds)) is not None:
            out["duration"] = n
        elif "music_length_ms" in has:
            out["music_length_ms"] = int(seconds * 1000)
    if "aspect_ratio" in has and (SHAPE[shape] in has["aspect_ratio"].get("enum", [SHAPE[shape]])):
        out["aspect_ratio"] = SHAPE[shape]
    if "resolution" in has:
        if (r := _size(has["resolution"], size)) is not None:
            out["resolution"] = r
        elif (r := next((o for o in has["resolution"].get("enum", []) if str(o).lower() == "2k"), None)):
            out["resolution"] = r
    if "image_size" in has and "resolution" not in out:
        name = {"tall": "portrait_16_9", "wide": "landscape_16_9", "square": "square_hd"}[shape]
        w, h = {"tall": (1152, 2048), "wide": (2048, 1152), "square": (1536, 1536)}[shape]
        out["image_size"] = {"width": w, "height": h} if has["image_size"]["object"] else name if name in has["image_size"].get("enum", [name]) else has["image_size"]["default"]
    for f in ("generate_audio", "audio", "enable_audio"):
        if f in has and has[f]["type"] == "boolean":
            out[f] = True
    if avoid and "negative_prompt" in has:
        out["negative_prompt"] = avoid[:has["negative_prompt"].get("maxLength", 2000)]
    if seed is not None and "seed" in has:
        out["seed"] = min(seed, int(has["seed"].get("maximum", 2**31 - 1)))
    if "H264" in has.get("codec", {}).get("enum", []):
        out["codec"] = "H264"          # every browser shows it
    if "png" in has.get("output_format", {}).get("enum", []):
        out["output_format"] = "png"
    for f in ("force_instrumental", "instrumental"):
        if f in has:
            out[f] = True
    if "watermark" in has:
        out["watermark"] = False
    lacking = [f for f in d["needs"] if f not in out and has.get(f, {}).get("default") is None]
    if lacking:
        raise ReelError(f"{id_} also needs {', '.join(lacking)}, which the studio does not know. Choose another model.")
    return out


# ---- money ----
def price(id_: str, payload: dict, known: dict | None = None) -> float | None:
    """Dollars this request will cost: fal's own answer for this account, else our list, else unknown."""
    try:
        got = _ask(f"{API}/models/pricing/estimate?expand=account_pricing", {"items": [{"endpoint_id": id_, "input": payload}]}, timeout=20)
        if got.get("status") == "complete" and got.get("cost_total") is not None:
            return round(float(got["cost_total"]), 4)
        one = (got.get("items") or [{}])[0]
        if one.get("status") == "complete" and one.get("cost_subtotal") is not None:
            return round(float(one["cost_subtotal"]), 4)          # the list price: the bill will not be higher
    except ReelError as exc:
        if getattr(exc, "status", 0) == 401:
            raise
    except (ValueError, TypeError, KeyError, IndexError):
        pass
    p = (known or {}).get("price")
    if isinstance(p, dict):
        size = str(payload.get("resolution", "")).lower()
        p = next((v for k, v in p.items() if k.lower() == size), max(p.values()))
    if p is None:
        return None
    long = re.match(r"[\d.]+", str(payload.get("duration", "")))
    seconds = float(long[0]) if long else payload.get("music_length_ms", 0) / 1000
    return round(float(p) * (seconds or 1), 4)


def _book() -> list[dict]:
    try:
        return json.loads(SPENT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _keep(book: list[dict]) -> None:
    part = SPENT.with_suffix(".part")
    part.write_text(json.dumps(book, indent=1), encoding="utf-8")
    part.replace(SPENT)


def spent() -> float:
    """What was sent this month, by the prices we were told. fal's own bill is the truth."""
    month = time.strftime("%Y-%m")
    return round(sum(b["cost"] for b in _book() if time.strftime("%Y-%m", time.localtime(b["at"])) == month), 2)


def _reserve(job: str, **about) -> None:
    """Writes the cost down before anything is sent, and refuses what goes over the limit. Several jobs may ask at the same time."""
    with _lock:
        limit, now = mine()["limit"], spent()
        if now + about["cost"] > limit + 1e-6:
            raise ReelError(f"This costs about ${about['cost']:.2f}, and ${now:.2f} of your ${limit:.2f} for this month is used. Raise the limit under This computer if you want it.")
        _keep([*_book(), {"job": job, "at": time.time(), "state": "sending", **about}][-5000:])


def _note(job: str, **change) -> None:
    with _lock:
        book = _book()
        for b in reversed(book):
            if b["job"] == job:
                b.update(change)
                break
        _keep(book)


def _drop(job: str) -> None:
    """Nothing was sent, or fal took it back unbegun: it costs nothing."""
    with _lock:
        _keep([b for b in _book() if b["job"] != job])


def _sent(job: str, about: str, id_: str) -> dict | None:
    """One this job already ordered, or a finished one for the same shot that could not be brought back."""
    book = _book()
    mine_ = next((b for b in reversed(book) if b["job"] == job), None)
    if mine_ and mine_["state"] not in ("sent", "ready"):          # it was ordered, and we do not know more: never order it again by itself
        if mine_["state"] == "sending":
            _note(job, state="unsure")
        raise ReelError("The studio stopped while this was at fal, so it was not ordered again. Look at fal.ai what became of it, then press it again if you still want it.")
    return mine_ or next((b for b in reversed(book) if about and b["state"] == "ready" and (b.get("about"), b.get("model")) == (about, id_)), None)


def _missed(job: str, for_good: bool) -> None:
    """A finished one that did not arrive. It is fetched again next time, but not for ever."""
    with _lock:
        n = next((b.get("missed", 0) for b in reversed(_book()) if b["job"] == job), 0) + 1
        _note(job, missed=n, state="failed" if for_good or n >= 3 else "ready")


# ---- sending and bringing back ----
def upload(path: Path) -> str:
    """Puts a picture on fal's file store for a day, and gives its address."""
    kind = "image/png" if path.suffix == ".png" else "image/jpeg"
    got = _ask(f"{REST}/storage/upload/initiate?storage_type=fal-cdn-v3", {"content_type": kind, "file_name": "picture" + path.suffix}, X_Fal_Object_Lifecycle=json.dumps({"expiration_duration_seconds": 86400}))
    to, at = str(got.get("upload_url", "")), str(got.get("file_url", ""))
    if not to.startswith(SAFE) or not at.startswith(SAFE):
        raise ReelError("fal did not take the picture. Try again.")
    try:
        with _open(urllib.request.Request(to, path.read_bytes(), {"Content-Type": kind, "User-Agent": "local-video-maker"}, method="PUT"), timeout=180):          # no key: the address itself allows it
            return at
    except OSError as exc:
        raise ReelError("The picture could not be sent to fal. Check the internet connection.") from exc


def _find(result, part: str) -> str:
    """The address of the finished file, wherever this model puts it."""
    names = {"film": ("video", "videos", "output"), "pictures": ("images", "image", "output"), "music": ("audio", "audio_file", "audios", "output")}[part]
    for n in names:
        v = result.get(n) if isinstance(result, dict) else None
        v = v[0] if isinstance(v, list) and v else v
        v = v.get("url") if isinstance(v, dict) else v
        if isinstance(v, str) and v.startswith((*SAFE, "data:")):
            return v
    raise ReelError("The paid model finished without a file. It may still be charged; fal's own list of requests shows it.")


def _public(url: str) -> None:
    """A finished file comes from the open internet, never from this computer or the home network."""
    if SAFE[1:] and url.startswith(SAFE[1:]):          # only the tests
        return
    try:
        if not url.startswith("https://"):
            raise ValueError
        host = urllib.parse.urlparse(url).hostname or ""
        if not all(ipaddress.ip_address(a[4][0].split("%")[0]).is_global for a in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)):
            raise ValueError
    except (OSError, ValueError):
        raise ReelError("fal gave an address the studio does not open, so the file was not fetched.") from None


class _Follow(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_get = urllib.request.build_opener(_Follow).open


def _fetch(url: str, target: Path) -> None:
    if url.startswith("data:"):
        target.write_bytes(base64.b64decode(url.partition(",")[2]))
        return
    size = 0
    _public(url)
    try:
        with _get(urllib.request.Request(url, headers={"User-Agent": "local-video-maker"}), timeout=120) as reply, target.open("wb") as out:
            while (piece := reply.read(1 << 18)):
                size += len(piece)
                if size > BIGGEST:
                    raise ReelError("The finished file was far bigger than it should be.")
                out.write(piece)
    except urllib.error.HTTPError as exc:
        error = ReelError("fal no longer has the finished file.")
        error.status = exc.code
        raise error from None
    except OSError as exc:
        raise ReelError("The finished file could not be saved. Press it again: the studio fetches it without paying twice.") from exc


def make(job: str, id_: str, part: str, payload: Callable[[], dict], target: Path, finish: Callable[[Path], Path], most: float | None, about: str = "", known: str = "", stopped: Callable[[], bool] = lambda: False, say: Callable[[str], None] = lambda text: None, wait: float = 4) -> Path:
    """Sends one request, or picks up the one this job already sent, brings the file back and hands it to `finish`. `most` is the price the person said yes to."""
    known = model(part, known or id_)
    if known is None:
        raise ReelError("This model is not in your list any more. Choose one under This computer.")
    open_ = _sent(job, about, id_)
    job = open_["job"] if open_ else job
    if open_ is None:
        say("Sending it")
        body = payload()
        cost = price(id_, body, known)
        if cost is None:
            raise ReelError(f"fal does not say what {known['name']} costs for this, so nothing was sent. Add it again under This computer with a price of your own to use it.")
        if most is None or cost > most * 1.1 + .01:          # the plan or the price changed after the yes
            raise ReelError(f"This would cost ${cost:.2f} now" + (f", and you said yes to ${most:.2f}" if most else "") + ". Nothing was sent. Press it again to see the new price.")
        if stopped():
            raise ReelError("Stopped.")
        _reserve(job, model=id_, name=known["name"], about=about, cost=cost)
        try:
            got = _ask(QUEUE + id_, body)
        except ReelError as exc:
            if 400 <= getattr(exc, "status", 0) < 500 and exc.status != 408:          # fal said no: nothing was begun
                _drop(job)
            else:
                _note(job, state="unsure")
                raise ReelError("The connection broke while sending. fal may have taken it, so it was not sent again. Look at fal.ai before you press it again.") from None
            raise
        urls = {k: str(got.get(k, "")) for k in ("status_url", "response_url", "cancel_url")}
        if not all(u.startswith(QUEUE) for u in urls.values()):
            _note(job, state="unsure")
            raise ReelError("fal gave an answer the studio does not understand. Look at fal.ai before you press it again.")
        _note(job, state="sent", **urls)
        open_ = {**urls, "at": time.time()}
    missed = 0
    while True:
        if stopped():
            try:
                back = _ask(open_["cancel_url"], method="PUT").get("status", "")
            except ReelError:
                back = ""
            _note(job, state="stopped")
            raise ReelError("Stopped. fal had already begun, so it may still be charged." if back else "Stopped. It may still be charged.")
        try:
            status, missed = _ask(open_["status_url"]), 0
        except ReelError as exc:
            missed += 1
            if getattr(exc, "status", 0) in (401, 403, 404) or missed > 45:
                raise
            time.sleep(wait)
            continue
        if status.get("status") == "COMPLETED":
            break
        say("Waiting for its turn" if status.get("status") == "IN_QUEUE" else "working")
        if time.time() - open_["at"] > LONGEST:
            _note(job, state="unsure")
            raise ReelError("fal took more than forty minutes. It may still be charged; fal's own list of requests shows it.")
        time.sleep(wait)
    say("Bringing it back")
    try:
        result = _ask(open_["response_url"])
    except ReelError:
        _note(job, state="failed")          # kept in the sum: some models charge for a try
        raise
    raw = target.with_name("_" + target.stem + ".part")
    _note(job, state="ready")
    try:
        _fetch(_find(result, part), raw)
        made = finish(raw)
    except (ReelError, OSError, ValueError) as exc:
        _missed(job, 400 <= getattr(exc, "status", 0) < 500)
        raise
    finally:
        raw.unlink(missing_ok=True)
    _note(job, state="done")
    return made


# ---- what it would cost, before anybody says yes ----
def quote(jobs: list[tuple[str, str, dict, str]]) -> dict:
    """`jobs` are (kind, item, its part of the plan, model). The same model with the same length is asked only once."""
    total, unknown, names, seen, each = 0.0, 0, {}, {}, {}
    for kind, name, item, id_ in jobs:
        m = model(KINDS[kind], id_)
        with_picture = bool(item.get("picture") if kind == "film" else item.get("from"))
        long = float(item.get("seconds", 4 if kind == "film" else 30)) if kind != "draw" else None
        key = (id_, with_picture, long)
        if key not in seen:
            at = "https://v3.fal.media/files/example/picture.png"
            use = id_ if with_picture else m.get("text") or id_
            seen[key] = price(use, build(use, "A person looks at us and says one short sentence.", seconds=long, start=at if with_picture and kind == "film" else "", refs=[at] * max(1, len(item.get("from", []))) if with_picture and kind == "draw" else [], size=mine()["size"]), m)
        names[m["name"]] = names.get(m["name"], 0) + 1
        each[kind, name] = seen[key]
        if seen[key] is None:
            unknown += 1
        else:
            total += seen[key]
    return {"cost": round(total, 2), "unknown": unknown, "models": names, "each": each, "count": len(jobs), "spent": spent(), "limit": mine()["limit"]}


def picture(raw: Path, target: Path) -> Path:
    import cv2
    import numpy as np
    image = cv2.imdecode(np.frombuffer(raw.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ReelError("The paid model gave back something that is not a picture.")
    target.write_bytes(cv2.imencode(".png", image)[1].tobytes())
    return target


def month() -> list[dict]:
    now = time.strftime("%Y-%m")
    return [{k: b.get(k) for k in ("at", "name", "about", "cost", "state")} for b in reversed(_book()) if time.strftime("%Y-%m", time.localtime(b["at"])) == now][:200]


CATALOGUE = {"film": ("image-to-video", "text-to-video"), "pictures": ("image-to-image", "text-to-image"), "music": ("text-to-audio",)}


def find(part: str, words: str) -> list[dict]:
    """Looks through everything fal offers now. This needs no key."""
    if part not in CATALOGUE:
        raise ReelError("Say film, pictures or music.")
    out = []
    for kind in CATALOGUE[part]:
        got = _ask(f"{API}/models?{urllib.parse.urlencode({'category': kind, 'status': 'active', 'limit': 20, 'q': words})}", key=None)
        out += [{"id": m["endpoint_id"], "name": m["metadata"].get("display_name", ""), "why": str(m["metadata"].get("description", ""))[:220]} for m in got.get("models", []) if ID.fullmatch(str(m.get("endpoint_id", "")))]
    return out


def new_model(wish: dict) -> dict:
    """A model the person adds by its name on fal. It is tried on paper first: can the studio fill in what it asks for?"""
    part, id_ = str(wish.get("part", "")), str(wish.get("id", "")).strip().removeprefix("https://fal.ai/models/").strip("/")
    if part not in MODELS:
        raise ReelError("Say film, pictures or music.")
    at, partner = "https://v3.fal.media/files/example/picture.png", id_
    first = {"film": {"seconds": 5, "start": at}, "pictures": {"refs": [at]}, "music": {"seconds": 30}}[part]
    try:
        body = build(id_, "A test.", **first)
    except ReelError:
        if part == "music" or not re.search("text-to", id_):
            raise
        body = build(id_, "A test.", seconds=first.get("seconds"))          # one that only takes words
    for a, b in (("image-to-video", "text-to-video"), ("/edit", "/text-to-image"), ("/edit", "")):
        if id_.endswith(a) or f"/{a}" in id_:
            try:
                describe(other := id_.replace(a, b))
                partner = other
                break
            except ReelError:
                continue
    own = wish.get("price")
    own = float(own) if str(own or "").strip() else None
    if own is None and price(id_, body) is None:
        raise ReelError("fal does not give an exact price for this one. Look at its page and write down what a second (or a picture) costs, so the limit can work.")
    return {"part": part, "id": id_, "text": partner, "name": str(wish.get("name") or id_)[:60], "why": "Added by you.", "price": own}


def key_ok(key: str) -> None:
    """Is this a key fal knows? Asking for a price is free."""
    _ask(f"{API}/models/pricing?endpoint_id={urllib.parse.quote(MODELS['film'][0]['id'], safe='')}", key=key)


__all__ = ["MODELS", "KINDS", "build", "describe", "make", "mine", "model", "offered", "price", "quote", "spent", "who"]
