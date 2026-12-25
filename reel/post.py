"""Posting: a reminder when it is time, or handing a video over to a posting service that puts it online by itself.

The platforms do not let a program like this one post for you directly: TikTok, for one, keeps everything private that comes from an app it has not checked.
So automatic posting goes through upload-post.com, with the person's own account and key. Without one, the studio reminds you and has everything ready.
Nothing is ever handed over without a yes to exactly this video, these words, these places and this time; and nothing is handed over twice."""
from __future__ import annotations

import hashlib
import json
import logging
import mimetypes
import os
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config, keys, planner
from .project import ReelError

log = logging.getLogger("reel.post")
SITE = "https://api.upload-post.com/api"
NAMES = {"youtube": "YouTube", "tiktok": "TikTok", "instagram": "Instagram", "facebook": "Facebook"}
offers: dict[str, dict] = {}          # what was shown and not answered yet
_lock = threading.Lock()


class _Stay(urllib.request.HTTPRedirectHandler):
    """A key must never travel on to another address."""
    def redirect_request(self, *a, **k):
        return None


_open = urllib.request.build_opener(_Stay).open


class NotSure(ReelError):
    """The service may or may not have it."""


def _said(body: str) -> str:
    try:
        d = json.loads(body)
        return " ".join(str(d.get("message") or d.get("error") or "").split())[:240]
    except (ValueError, AttributeError):
        return ""


def _ask(path: str, method: str = "GET", key: str | None = None, data=None, timeout: float = 40, **head) -> dict:
    request = urllib.request.Request(SITE + path, data, {"User-Agent": "local-video-maker", "Accept": "application/json", "Authorization": f"Apikey {key or keys.get('post') or ''}", **{k.replace("_", "-"): v for k, v in head.items()}}, method=method)
    try:
        with _open(request, timeout=timeout) as reply:
            return json.loads(reply.read(20_000_000) or b"{}")
    except urllib.error.HTTPError as exc:
        body = exc.read(4000).decode("utf-8", "replace")
        log.warning("The posting service answered %s to %s: %s", exc.code, path.split("?")[0], body[:300])
        said = _said(body)
        if exc.code >= 500:
            raise NotSure("The posting service had a problem of its own.") from None
        error = ReelError({401: "The posting service refused the key. Put in a new one under Posting.", 429: f"Your posting account is at its limit. {said}".strip()}.get(exc.code) or f"The posting service said no: {said or exc.code}")
        error.status = exc.code
        raise error from None
    except (OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, (ConnectionRefusedError,)) or type(reason).__name__ == "gaierror":          # it never got there
            raise ReelError("The posting service could not be reached. Check the internet connection.") from exc
        raise NotSure("The connection broke off.") from exc


# ---- the account ----
def people(key: str | None = None) -> list[dict]:
    """The profiles of the account, and which places are connected to each."""
    out = []
    for p in _ask("/uploadposts/users", key=key).get("profiles") or []:
        found = {}
        for where, a in (p.get("social_accounts") or {}).items():
            if where in planner.PLACES and a:          # an empty one is not connected
                a = a if isinstance(a, dict) else {"display_name": str(a)}
                found[where] = {"name": str(a.get("handle") or a.get("display_name") or a.get("username") or NAMES[where])[:80], "again": a.get("reauth_required") is True}
        out.append({"name": str(p.get("username", ""))[:80], "places": found})
    return out


def connect(key: str) -> list[dict]:
    key = key.strip()
    if not key:
        keys.put("post", None)
        return []
    if not (20 <= len(key) <= 2000 and key.isascii() and key.isprintable() and " " not in key):
        raise ReelError("That does not look like a key. Copy the whole key from upload-post.com.")
    try:
        found = people(key)
    except NotSure:
        raise ReelError("The posting service could not be reached. Try again in a minute.") from None
    keys.put("post", key)
    return found


# ---- handing over ----
def when(post: dict) -> datetime:
    return datetime.fromisoformat(post["date"]).astimezone()


def _ready(pid: str, now: bool) -> dict:
    """Everything that would be sent. Says in plain words what is missing."""
    data = planner.load()
    post = next((p for p in data["posts"] if p["id"] == pid), None)
    if post is None:
        raise ReelError("That video is no longer in the calendar.")
    if (post.get("auto") or {}).get("state") in planner.OUT_THERE:
        raise ReelError("This one is already handed over.")
    path = planner.video(post)
    if path is None:
        raise ReelError("There is no finished video yet. Make the film first, or add a video file.")
    channel = next(c for c in data["channels"] if c["id"] == post["channel"])
    if not channel.get("profile"):
        raise ReelError(f"“{channel['name']}” is not connected yet. Choose its profile in the channel's window.")
    if not now:
        if len(post["date"]) < 11:
            raise ReelError("Give it a day and a time first.")
        if not timedelta(minutes=3) < when(post) - datetime.now().astimezone() < timedelta(days=364):
            raise ReelError("That time is over or too close. Choose a later one, or post it now.")
    places = [k for k, o in post["out"].items() if o["use"] and not o["done"]]
    if not places:
        raise ReelError("Choose at least one place where it goes.")
    found = next((p for p in people() if p["name"] == channel["profile"]), None)
    if found is None:
        raise ReelError(f"The profile “{channel['profile']}” is not in your posting account any more.")
    for k in places:
        if k not in found["places"]:
            raise ReelError(f"{NAMES[k]} is not connected to this profile. Connect it on upload-post.com, or take {NAMES[k]} out of this video.")
        if found["places"][k]["again"]:
            raise ReelError(f"{NAMES[k]} wants you to sign in again. Do that on upload-post.com.")
        if len(planner.caption(data, post, k)) > planner.MOST[k]:
            raise ReelError(f"The words for {NAMES[k]} are too long: {planner.MOST[k]} letters at most.")
    if "youtube" in places and not post["out"]["youtube"]["title"].strip():
        raise ReelError("YouTube needs a title.")
    said = {k: planner.caption(data, post, k) for k in places}
    title = post["out"]["youtube"]["title"].strip() if "youtube" in places else ""
    fields = [("user", channel["profile"]), *(("platform[]", k) for k in places), ("is_ai_generated", str(post.get("ai", True)).lower())]
    if "youtube" in places:
        fields += [("title", title), ("youtube_title", title)]
        said = {k: words or title for k, words in said.items()}          # where there are no words the service takes the title, so say so
        if "facebook" in places:
            fields.append(("facebook_title", title))
    fields += [(field, said[k]) for k, field in (("youtube", "youtube_description"), ("tiktok", "tiktok_title"), ("instagram", "instagram_description"), ("facebook", "facebook_description")) if said.get(k)]
    if not now:
        fields.append(("scheduled_date", when(post).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
    stat = path.stat()
    print_ = hashlib.sha256(json.dumps([fields, str(path), stat.st_size, stat.st_mtime_ns]).encode()).hexdigest()
    return {"post": post, "path": path, "fields": fields, "print": print_, "places": [{"id": k, "account": found["places"][k]["name"], "title": title if k in ("youtube", "facebook") else "", "text": said[k]} for k in places]}


def look(pid: str, now: bool = False) -> dict:
    """What the person is asked to say yes to. The code is good once, for exactly this."""
    r = _ready(pid, now)
    code = secrets.token_urlsafe(12)
    for old in [c for c, o in offers.items() if o["until"] < time.time()]:
        offers.pop(old, None)
    offers[code] = {"id": pid, "now": now, "print": r["print"], "until": time.time() + 900}
    return {"code": code, "now": now, "date": r["post"]["date"], "file": r["path"].name, "mb": round(r["path"].stat().st_size / 1e6, 1), "ai": r["post"].get("ai", True), "places": r["places"]}


def _body(fields: list[tuple[str, str]], path: Path, edge: str):
    """The form, read from the disk in pieces, so a big video does not fill the memory."""
    head = "".join(f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{v}\r\n' for k, v in fields)
    head += f'--{edge}\r\nContent-Disposition: form-data; name="video"; filename="video{path.suffix}"\r\nContent-Type: {mimetypes.guess_type(path.name)[0] or "video/mp4"}\r\n\r\n'
    head, tail = head.encode(), f"\r\n--{edge}--\r\n".encode()

    def pieces():
        yield head
        with path.open("rb") as f:
            while block := f.read(1 << 20):
                yield block
        yield tail
    return pieces(), len(head) + path.stat().st_size + len(tail)


def go(code: str) -> dict:
    """The yes. Sending goes on in the background; the calendar shows how it went."""
    with _lock:
        offer = offers.pop(code, None)
        if offer is None or offer["until"] < time.time():
            raise ReelError("That question is too old. Press the button again.")
        r = _ready(offer["id"], offer["now"])
        if r["print"] != offer["print"]:
            raise ReelError("Something was changed in the meantime. Look at it again.")
        run = uuid.uuid4().hex
        auto = {"state": "sending", "run": run, "now": offer["now"], "at": time.time(), "job": "", "note": "", "wrong": {}}
        planner.mark(offer["id"], auto=auto)
    threading.Thread(target=_send, args=(offer["id"], r, auto), daemon=True).start()
    return planner.load()


def _send(pid: str, r: dict, auto: dict) -> None:
    fields = [*r["fields"], ("external_id", f"{pid}-{auto['run']}"), ("request_id", auto["run"]), *([("async_upload", "true")] if auto["now"] else [])]
    edge = uuid.uuid4().hex
    try:
        body, size = _body(fields, r["path"], edge)
        d = _ask("/upload", "POST", data=body, timeout=1800, Content_Type=f"multipart/form-data; boundary={edge}", Content_Length=str(size), Idempotency_Key=auto["run"])
        if d.get("success") is False:
            raise ReelError(f"The posting service said no: {_said(json.dumps(d)) or 'no reason given'}")
        auto.update(state="waiting", job=str(d.get("job_id") or ""), note="It waits for your approval on upload-post.com." if d.get("pending_approval") else "")
    except NotSure as exc:
        auto.update(state="unsure", at=time.time(), note=f"{exc} The studio is finding out whether it arrived.")
    except ReelError as exc:
        auto.update(state="failed", note=str(exc))
    except Exception as exc:          # nobody waits for this thread, so nothing may be lost
        log.exception("Handing over broke")
        auto.update(state="unsure", at=time.time(), note=f"{type(exc).__name__}. The studio is finding out whether it arrived.")
    planner.mark(pid, auto=auto)


def back(pid: str) -> dict:
    """Takes it back before it goes out."""
    post = next((p for p in planner.load()["posts"] if p["id"] == pid), None)
    auto = (post or {}).get("auto") or {}
    if auto.get("state") not in ("waiting", "unsure") or not auto.get("job"):
        raise ReelError("This one cannot be taken back here. Look on upload-post.com.")
    try:
        _ask(f"/uploadposts/schedule/{urllib.parse.quote(auto['job'], safe='')}", "DELETE")
    except NotSure:
        raise ReelError("The posting service did not answer, so it may still go out. Try again in a minute.") from None
    except ReelError as exc:
        if getattr(exc, "status", 0) == 409:
            raise ReelError("Too late: it is going out right now.") from None
        if getattr(exc, "status", 0) == 404:
            check_one(post)
            raise ReelError("The posting service does not have it waiting any more. Look on the platforms whether it went out.") from None
        raise
    planner.mark(pid, auto={})
    return planner.load()


def let_go(pid: str) -> dict:
    """The person looked and it is not there. The service is asked once more, because a video that waits for its hour cannot be seen anywhere yet."""
    post = next((p for p in planner.load()["posts"] if p["id"] == pid), None)
    if ((post or {}).get("auto") or {}).get("state") != "unsure":
        raise ReelError("Its state has changed. Look at it again.")
    found = _find(post, post["auto"])
    if found is None:
        raise ReelError("The posting service does not answer, so it may still have it. Try again in a few minutes.")
    if found:
        raise ReelError("The posting service does have it. It goes out as planned; you can take it back.")
    planner.mark(pid, auto={})
    return planner.load()


# ---- how it went ----
def _find(post: dict, auto: dict) -> bool | None:
    """After a broken connection: does the service have it? None when it does not say."""
    mine = f"{post['id']}-{auto['run']}"
    for one in _ask("/uploadposts/schedule?limit=500").get("scheduled_posts") or []:
        if one.get("external_id") == mine:
            planner.mark(post["id"], auto={**auto, "state": "waiting", "job": str(one.get("job_id", "")), "note": ""})
            return True
    try:
        d = _ask(f"/uploadposts/status?request_id={auto['run']}")
        if d.get("status") and d["status"] != "not_found":
            planner.mark(post["id"], auto={**auto, "state": "waiting", "note": ""})
            return True
    except NotSure:
        return None
    except ReelError as exc:
        if getattr(exc, "status", 0) != 404:
            return None
    if not auto["now"] and when(post).timestamp() < time.time():          # its hour is over: it may be online and gone from the list
        planner.mark(post["id"], auto={**auto, "note": "Its hour is over and the posting service does not say what became of it. Look at the platforms."})
    elif time.time() - auto["at"] > 1200:          # long enough for a slow upload to show up
        planner.mark(post["id"], auto={**auto, "state": "failed", "note": "It did not arrive. Look at the platforms before you hand it over again."})
    return False


def check_one(post: dict) -> None:
    auto = post["auto"]
    if auto["state"] == "unsure":
        _find(post, auto)
        return
    by = f"job_id={urllib.parse.quote(auto['job'], safe='')}" if auto.get("job") else f"request_id={auto['run']}"
    due = auto["at"] if auto["now"] else when(post).timestamp()
    try:
        d = _ask(f"/uploadposts/status?{by}")
    except NotSure:
        return
    except ReelError as exc:
        if getattr(exc, "status", 0) == 404 and time.time() - due > 3600:
            planner.mark(post["id"], auto={**auto, "state": "failed", "note": "The posting service does not know it any more. Look at the platforms whether it went out."})
        return
    done, wrong = {}, {}
    for one in d.get("results") or []:
        where = one.get("platform")
        if where in NAMES and one.get("success") is True:
            url = str(one.get("post_url") or one.get("url") or "")
            done[where] = {"done": True, **({"url": url[:500]} if url.startswith("https://") else {})}
        elif where in NAMES and one.get("success") is False:
            wrong[where] = " ".join(str(one.get("message") or one.get("error") or "No reason given.").split())[:240]
    over = d.get("status") in ("completed", "failed")
    if done or wrong or over:
        state = "waiting" if not over else "failed" if wrong or not done else "posted"
        planner.mark(post["id"], out=done, auto={**auto, "state": state, "wrong": wrong, "note": "" if state != "failed" else " ".join(f"{NAMES[k]}: {v}" for k, v in wrong.items()) or _said(json.dumps(d)) or "The posting service could not post it."})
        if over:
            tell("It is online" if state == "posted" else "A video did not go out everywhere", post["title"] or "Your video")


def check() -> None:
    for post in planner.load()["posts"]:
        auto = post.get("auto") or {}
        if auto.get("state") == "unsure" or auto.get("state") == "waiting" and (auto["now"] or when(post).timestamp() < time.time()):
            try:
                check_one(post)
            except ReelError as exc:
                log.warning("Could not ask about a post: %s", exc)


# ---- the reminder ----
def tell(title: str, text: str, tag: str = "") -> None:
    """A message in the corner of the screen. The words travel as values, never as part of a command. With a tag it stays until it is answered, and the next one with that tag takes its place."""
    try:
        if sys.platform == "win32":
            stays = "<actions><action content='Open the plan' activationType='protocol' arguments=''/><action content='Later' activationType='system' arguments='dismiss'/></actions>"
            script = ("$null=[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime];$null=[Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom,ContentType=WindowsRuntime];"
                      "$x=New-Object Windows.Data.Xml.Dom.XmlDocument;"
                      f"$x.LoadXml(\"<toast{' scenario=' + chr(39) + 'reminder' + chr(39) if tag else ''}><visual><binding template='ToastGeneric'><text/><text/></binding></visual>{stays if tag else ''}</toast>\");"
                      "$t=$x.GetElementsByTagName('text');$null=$t.Item(0).AppendChild($x.CreateTextNode($env:REEL_SAY_1));$null=$t.Item(1).AppendChild($x.CreateTextNode($env:REEL_SAY_2));"
                      "$n=[Windows.UI.Notifications.ToastNotification];"
                      "if($env:REEL_SAY_TAG){$x.GetElementsByTagName('action').Item(0).SetAttribute('arguments',$env:REEL_SAY_URL)};"
                      "$n=$n::new($x);if($env:REEL_SAY_TAG){$n.Tag=$env:REEL_SAY_TAG};"
                      "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show($n)")
            command, flags = ["powershell", "-NoProfile", "-NonInteractive", "-Command", script], {"creationflags": subprocess.CREATE_NO_WINDOW}
        elif sys.platform == "darwin":
            command, flags = ["osascript", "-e", "on run a", "-e", "display notification (item 2 of a) with title (item 1 of a)", "-e", "end run", title, text], {}
        else:
            command, flags = ["notify-send", *(["--urgency=critical"] if tag else []), "--", title, text], {}
        subprocess.run(command, env={**os.environ, "REEL_SAY_1": title[:120], "REEL_SAY_2": text[:200], "REEL_SAY_TAG": tag[:16], "REEL_SAY_URL": f"{config.URL}/#/plan"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, **flags)
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("No message could be shown: %s", exc)


RINGS = (-10, 0, 15, 45, 120, 240)          # minutes from the time of a post. One message is easy to miss, so it comes back until the post is out


def rung(post: dict) -> int:
    """How many of the rings of this date are behind us. Another date starts again."""
    told = post.get("told")
    if isinstance(told, dict):
        return told.get("rings", 0) if told.get("date") == post["date"] else 0
    return 2 if told == post["date"] else 0          # written by an older version, which rang once


def due(data: dict, now: datetime | None = None) -> list[tuple[dict, int]]:
    """What has to be posted by hand, with the number of its ring. A computer that was off rings once for all it slept through, at most a day later. A film that is not finished rings once."""
    now, found = now or datetime.now(), []
    for p in data["posts"]:
        if p["stage"] == "posted" or len(p["date"]) < 11 or (p.get("auto") or {}).get("state") in planner.OUT_THERE:
            continue
        past = now - datetime.fromisoformat(p["date"])
        ring = sum(past >= timedelta(minutes=m) for m in RINGS)
        if past < timedelta(days=1) and ring > rung(p) and (planner.video(p) or (ring > 1 and rung(p) < 2)):
            found.append((p, ring))
    return found


def remind() -> None:
    if not config.load().get("remind", True):
        return
    for post, ring in due(planner.load()):
        planner.mark(post["id"], told={"date": post["date"], "rings": ring})
        name, at = post["title"] or "your video", post["date"][11:]
        places = ", ".join(NAMES[k] for k, o in post["out"].items() if o["use"] and not o["done"])
        if planner.video(post) is None:
            tell(f"Time to post: {name}", "The film is not finished yet.", post["id"])
        else:
            tell(f"{'Goes out at ' + at if ring == 1 else 'Time to post' if ring == 2 else 'Still not posted'}: {name}", f"{places}. " + ("The video and the words are ready." if ring < 3 else f"It was planned for {at}. You can still post it now, or move the plan."), post["id"])


def begin() -> None:
    for post in planner.load()["posts"]:          # the studio was closed in the middle of sending
        if (post.get("auto") or {}).get("state") == "sending":
            planner.mark(post["id"], auto={**post["auto"], "state": "unsure", "at": time.time(), "note": "The studio was closed while it was sending. It is finding out whether it arrived."})

    def rounds() -> None:
        while True:
            for job in (remind, check):
                try:
                    job()
                except Exception:
                    log.exception("The calendar's clock stumbled")
            time.sleep(30)
    threading.Thread(target=rounds, daemon=True, name="calendar").start()
