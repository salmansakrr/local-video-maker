"""Downloading models. The installer and the page use the same code, and the page also sees a download somebody started in a terminal."""
from __future__ import annotations

import hashlib
import logging
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path
from typing import Callable

from . import config, models

log = logging.getLogger("reel.get")
STILL = 45          # seconds without a new byte before a download counts as resting


def root() -> Path:
    return Path(config.load()["models_dir"])


def place(key: str) -> Path:
    return root() / models.FILES[key][0] / models.filename(key)


def part(key: str) -> Path:
    return root() / "partial" / models.filename(key)


def present(key: str) -> bool:
    """Here, in our own folder or in the folders of the ComfyUI we use, and complete."""
    folder, _, size, _ = models.FILES[key]
    also = Path(config.load()["engine_dir"]) / "models"
    return any(_size(base / name / models.filename(key)) == size for base in (root(), also) for name in {folder, {"unet": "diffusion_models", "text_encoders": "clip"}.get(folder, folder)})


def _size(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:
        return 0


def moving(key: str) -> bool:
    """Is something writing this file now?"""
    try:
        return time.time() - part(key).stat().st_mtime < STILL
    except OSError:
        return False


def fingerprint(path: Path) -> str:
    """sha256 of a file. About a minute for the largest."""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1 << 22):
            digest.update(block)
    return digest.hexdigest()


def fetch(key: str, say: Callable[[str], None] = print, stopped: Callable[[], bool] = lambda: False) -> None:
    """Gets one file. It goes on where it stopped, and only counts when it has exactly the right size."""
    _, address, size, known = models.FILES[key]
    final, half = place(key), part(key)
    if present(key):
        return say(f"  {final.name} is here")
    if moving(key):
        raise RuntimeError(f"{final.name} is already being downloaded.")
    final.parent.mkdir(parents=True, exist_ok=True)
    half.parent.mkdir(parents=True, exist_ok=True)
    have, free = _size(half), shutil.disk_usage(root()).free
    if free < size - have + 2e9:
        raise RuntimeError(f"{final.name} needs {(size - have) / 1e9:.0f} GB and {root()} has {free / 1e9:.0f} GB free. Use --models-dir with a bigger drive.")
    failures, told = 0, 0.0
    while (have := _size(half)) < size:
        try:
            request = urllib.request.Request(models.HF + address, headers={"Range": f"bytes={have}-", "User-Agent": "local-video-maker"})
            with urllib.request.urlopen(request, timeout=60) as reply, half.open("ab") as out:
                if have and reply.status != 206:
                    raise OSError("the server would not continue the download")
                while block := reply.read(1 << 20):
                    out.write(block)
                    have += len(block)
                    failures = 0
                    if stopped():
                        return
                    if time.time() - told > 15:
                        told = time.time()
                        say(f"  {final.name}  {have / 1e9:.1f} of {size / 1e9:.1f} GB")
        except (urllib.error.URLError, OSError) as exc:
            failures += 1
            if failures > 20:
                raise RuntimeError(f"{final.name} could not be downloaded: {exc}") from exc
            say(f"  The connection dropped ({exc}); trying again")
            for _ in range(min(60, 5 * failures)):
                if stopped():
                    return
                time.sleep(1)
        if stopped():
            return
    if _size(half) != size:
        half.unlink()
        raise RuntimeError(f"{final.name} arrived with the wrong size. Run this again.")
    say(f"  Checking {final.name}")
    if fingerprint(half) != known:
        half.unlink()
        raise RuntimeError(f"{final.name} is not the file we know: its fingerprint is different, so it was thrown away. Try again, and if it happens twice, tell us.")
    half.replace(final)
    say(f"  {final.name} is here")


class Downloads:
    """The line of downloads the page starts, one file at a time."""

    def __init__(self) -> None:
        self.line: list[str] = []
        self.now, self.note, self.off = "", "", False
        self.lock = threading.Lock()
        self.seen: dict[str, deque] = {}

    def want(self, group: str, choice: str) -> None:
        with self.lock:
            self.note, self.off = "", False
            self.line += [k for k in models.SETS[group][choice]["files"] if k != self.now and k not in self.line and not present(k) and not moving(k)]
            if not self.now and self.line:
                self.now = self.line.pop(0)
                threading.Thread(target=self._run, daemon=True).start()

    def stop(self) -> None:
        with self.lock:
            self.off, self.line = True, []

    def _run(self) -> None:
        while self.now:
            try:
                fetch(self.now, log.info, lambda: self.off)
            except (RuntimeError, OSError) as exc:
                self.note = str(exc)
            with self.lock:
                self.now = self.line.pop(0) if self.line and not self.off else ""

    def speed(self, key: str, have: int) -> float:
        """Bytes a second over the last half minute or so."""
        old = self.seen.setdefault(key, deque(maxlen=60))
        if not old or time.time() - old[-1][0] > .9:
            old.append((time.time(), have))
        while len(old) > 2 and old[-1][0] - old[0][0] > 40:
            old.popleft()
        return max(0.0, (old[-1][1] - old[0][1]) / (old[-1][0] - old[0][0])) if len(old) > 1 else 0.0

    def files(self) -> dict:
        """Every file: here, coming, waiting, half done or not here."""
        out = {}
        for key, (_, _, size, _) in models.FILES.items():
            have = size if present(key) else min(size, _size(part(key)))
            state = "here" if have == size and present(key) else "coming" if key == self.now or moving(key) else "waiting" if key in self.line else "half" if have else "no"
            out[key] = {"file": models.filename(key), "size": size, "have": have, "state": state, "ours": key == self.now}
            if state == "coming":
                out[key]["speed"] = round(self.speed(key, have))
        return out

    def brief(self) -> dict | None:
        """For the line at the top of every page. None when nothing is coming."""
        coming = [f for k in models.FILES if k == self.now or moving(k) for f in [self.files()[k]] if f["state"] == "coming"]
        if not coming and not self.note:
            return None
        waiting = sum(models.FILES[k][2] - _size(part(k)) for k in self.line)
        return {"files": len(coming) + len(self.line), "name": coming[0]["file"] if coming else "", "size": sum(f["size"] for f in coming) + waiting, "have": sum(f["have"] for f in coming), "speed": sum(f["speed"] for f in coming), "note": self.note}


class Install:
    """The installer, started from the page, so nobody has to open a terminal. The same command can be run by hand and carries on where this stopped."""

    def __init__(self) -> None:
        self.process, self.began, self.stopped = None, 0.0, False

    def start(self) -> None:
        if self.running():
            return
        self.stopped, self.began = False, time.time()
        with (config.HOME / "install.log").open("w", encoding="utf-8") as out:
            self.process = subprocess.Popen([sys.executable, "-X", "utf8", "-u", str(config.HOME / "install.py"), "--auto"], cwd=config.HOME, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), start_new_session=sys.platform != "win32")

    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def stop(self) -> None:
        if not self.running():
            return
        self.stopped = True
        if sys.platform == "win32":          # the installer and what it started, nothing else
            subprocess.run(["taskkill", "/PID", str(self.process.pid), "/T", "/F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            os.killpg(self.process.pid, signal.SIGTERM)

    def state(self) -> dict | None:
        if self.process is None:
            return None
        try:
            said = [t for t in (config.HOME / "install.log").read_text(encoding="utf-8", errors="replace").splitlines() if t.strip()]
        except OSError:
            said = []
        steps = [t for t in said if not t.startswith(" ")]
        done = self.process.poll()
        return {"running": done is None, "ok": done == 0, "stopped": self.stopped, "minutes": round((time.time() - self.began) / 60), "step": steps[-1] if steps else "Starting", "last": said[-3:] if done else []}


line = Downloads()
install = Install()
