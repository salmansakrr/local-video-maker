"""A pretend posting service on this computer, so handing videos over can be tried without an account and without putting anything online."""
from __future__ import annotations

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

KEY = "post-key-0123456789abcdef0123456789"


class Service:
    """`sent` is every video that arrived. `lose`: the answer never comes back. `refuse`: (status, message)."""

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.waiting: dict[str, dict] = {}
        self.status: dict[str, dict] = {}
        self.lose, self.refuse, self.places = False, None, {"youtube": {"handle": "@mine"}, "tiktok": {"handle": "@mine"}, "instagram": "", "facebook": {"display_name": "Mine", "reauth_required": True}}
        me = self

        class Talk(BaseHTTPRequestHandler):
            def log_message(self, *a) -> None:
                pass

            def say(self, body: dict, status: int = 200) -> None:
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def known(self) -> bool:
                if self.headers.get("Authorization") == f"Apikey {KEY}":
                    return True
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.say({"success": False, "message": "Invalid or expired token"}, 401)
                return False

            def do_GET(self) -> None:
                if not self.known():
                    return
                at, q = urlparse(self.path), {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
                if at.path == "/uploadposts/users":
                    return self.say({"success": True, "profiles": [{"username": "me", "social_accounts": me.places}]})
                if at.path == "/uploadposts/schedule":
                    return self.say({"scheduled_posts": list(me.waiting.values())})
                found = me.status.get(q.get("job_id") or q.get("request_id"))
                self.say(found or {"status": "not_found"}, 200 if found else 404)

            def do_DELETE(self) -> None:
                if self.known():
                    gone = me.waiting.pop(self.path.rsplit("/", 1)[1], None)
                    self.say({"success": bool(gone)}, 200 if gone else 404)

            def do_POST(self) -> None:
                if not self.known():
                    return
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                if me.refuse:
                    return self.say({"success": False, "message": me.refuse[1]}, me.refuse[0])
                edge = re.search(r"boundary=(\S+)", self.headers["Content-Type"])[1].encode()
                form: dict = {"video": b"", "again": self.headers.get("Idempotency-Key")}
                for part in raw.split(b"--" + edge)[1:-1]:
                    head, _, value = part[2:-2].partition(b"\r\n\r\n")
                    name = re.search(rb'name="([^"]+)"', head)[1].decode()
                    if name == "platform[]":
                        form.setdefault("places", []).append(value.decode())
                    else:
                        form[name] = value if name == "video" else value.decode()
                me.sent.append(form)
                job = f"job{len(me.sent)}"
                if form.get("scheduled_date"):
                    me.waiting[job] = {"job_id": job, "scheduled_date": form["scheduled_date"], "external_id": form["external_id"]}
                if me.lose:
                    return self.connection.close()
                self.say({"success": True, "job_id": job} if form.get("scheduled_date") else {"success": True, "request_id": form["request_id"]}, 202 if form.get("scheduled_date") else 200)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Talk)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
