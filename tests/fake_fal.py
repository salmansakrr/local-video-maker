"""A pretend fal.ai on this computer, so everything about paid models can be tried without a key and without money."""
from __future__ import annotations

import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = "test-key-0123456789abcdef:0123456789"


def described(fields: dict, needs=("prompt",)) -> dict:
    return {"paths": {"/x/requests/{id}": {"get": {}}, "/x": {"post": {"requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/XInput"}}}}}}},
            "components": {"schemas": {"XInput": {"properties": fields, "required": list(needs)}, "XOutput": {"properties": {}}}}}


TEXT, LINK = {"type": "string", "maxLength": 5000}, {"anyOf": [{"type": "string"}, {"type": "null"}]}
FILM = {"prompt": TEXT, "image_url": LINK, "end_image_url": LINK, "duration": {"type": "integer", "minimum": 3, "maximum": 15, "default": 5}, "aspect_ratio": {"enum": ["16:9", "9:16"], "type": "string", "default": "16:9"},
        "resolution": {"enum": ["720p", "1080p", "4k"], "type": "string", "default": "720p"}, "generate_audio": {"type": "boolean", "default": True}}
STILL = {"prompt": TEXT, "image_urls": {"type": "array", "items": {"type": "string"}, "maxItems": 10}, "aspect_ratio": {"enum": ["9:16", "16:9", "1:1"], "type": "string"}, "resolution": {"enum": ["1K", "2K"], "type": "string"}, "output_format": {"enum": ["jpeg", "png"], "type": "string"}}
TUNE = {"prompt": TEXT, "music_length_ms": {"type": "integer"}, "force_instrumental": {"type": "boolean"}}


class Fal:
    """`video`, `picture`, `sound` are the bytes it gives back. `sent` is everything it was asked to make, which is what would have cost money."""

    def __init__(self, video: bytes = b"", picture: bytes = b"", sound: bytes = b"", cost: float | None = .5) -> None:
        self.video, self.picture, self.sound, self.cost = video, picture, sound, cost
        self.sent: list[dict] = []
        self.uploads, self.cancelled, self.keys, self.slow, self.refuse, self.broken = 0, 0, [], 0, 0, False
        fal = self

        class Talk(BaseHTTPRequestHandler):
            def log_message(self, *a) -> None:
                pass

            def say(self, body, status: int = 200) -> None:
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def body(self) -> bytes:
                return self.rfile.read(int(self.headers.get("Content-Length") or 0))

            def allowed(self) -> bool:
                key = self.headers.get("Authorization", "")
                fal.keys.append((self.path.split("?")[0], key))
                if key != f"Key {KEY}":
                    self.say({"detail": "no"}, 401)
                return key == f"Key {KEY}"

            def do_GET(self) -> None:
                p = self.path
                if "/openapi.json" in p:
                    fields = TUNE if "music" in p or "lyria" in p else STILL if any(w in p for w in ("edit", "image%2F", "banana", "seedream", "flux-3.1", "text-to-image")) and "to-video" not in p else FILM
                    return self.say(described(fields) if "nothing" not in p else {"detail": "?"}, 200 if "nothing" not in p else 404)
                if p.startswith("/api/models?"):
                    return self.say({"models": [{"endpoint_id": "somebody/new-model/image-to-video", "metadata": {"display_name": "New model", "description": "It films."}}]})
                if p.startswith("/file/"):
                    return self.say(self.fal_file(p))
                if not self.allowed():
                    return None
                if "/pricing" in p:
                    return self.say({"prices": []})
                n = int(p.split("/")[-2] if p.endswith("/status") else p.split("/")[-1])
                if p.endswith("/status"):
                    fal.slow -= 1
                    return self.say({"status": "IN_PROGRESS" if fal.slow >= 0 else "COMPLETED"})
                if fal.broken:
                    return self.say({"detail": [{"msg": "The model could not do this."}]}, 422)
                kind = fal.sent[n]["id"]
                at = f"http://127.0.0.1:{fal.port}/file/"
                return self.say({"audio": {"url": at + "a.mp3"}} if "music" in kind or "lyria" in kind else {"video": {"url": at + "v.mp4"}} if "to-video" in kind or "veo" in kind else {"images": [{"url": "data:image/png;base64," + base64.b64encode(fal.picture).decode()}]})

            def fal_file(self, p: str) -> bytes:
                return fal.sound if p.endswith(".mp3") else fal.video

            def do_POST(self) -> None:
                data = json.loads(self.body() or b"{}")
                if not self.allowed():
                    return None
                if "estimate" in self.path:
                    known = fal.cost is not None
                    return self.say({"status": "complete" if known else "partial", "cost_total": f"{fal.cost:.9f}" if known else None, "items": [{"status": "complete" if known else "unavailable", "cost_subtotal": None}]})
                if "/storage/" in self.path:
                    return self.say({"upload_url": f"http://127.0.0.1:{fal.port}/put/1", "file_url": f"http://127.0.0.1:{fal.port}/file/p.png"})
                if fal.refuse:
                    return self.say({"detail": "User is locked. Reason: Exhausted balance."}, fal.refuse)
                n = len(fal.sent)
                fal.sent.append({"id": self.path.removeprefix("/queue/"), **data})
                at = f"http://127.0.0.1:{fal.port}/queue/requests/{n}"
                return self.say({"request_id": str(n), "status_url": at + "/status", "response_url": at, "cancel_url": at + "/cancel"})

            def do_PUT(self) -> None:
                self.body()
                if self.path.startswith("/put/"):
                    fal.uploads += 1
                    fal.keys.append(("/put", self.headers.get("Authorization", "")))
                    return self.say(b"")
                if self.allowed():
                    fal.cancelled += 1
                    self.say({"status": "CANCELLATION_REQUESTED"}, 202)
                return None

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Talk)
        self.port = self.server.server_port
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def places(self) -> dict:
        """What to put over the addresses in reel/paid.py."""
        at = f"http://127.0.0.1:{self.port}"
        return {"QUEUE": at + "/queue/", "REST": at + "/rest", "API": at + "/api", "SITE": at + "/site", "SAFE": ("https://", at + "/")}

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
