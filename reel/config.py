"""Where things live. Everything personal stays in `projects/` and `config.json`, which git ignores."""
from __future__ import annotations

import json
import os
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
FONT = Path(__file__).resolve().parent / "fonts" / "Manrope-ExtraBold.ttf"
CONFIG = HOME / "config.json"
PROJECTS = Path(os.environ.get("REEL_PROJECTS") or HOME / "projects")
PORT = int(os.environ.get("REEL_PORT", 5350))
URL = f"http://127.0.0.1:{PORT}"

DEFAULTS = {
    "engine_url": "http://127.0.0.1:8188",      # a ComfyUI that is already running is used as it is
    "engine_dir": str(HOME / "engine" / "ComfyUI"),
    "models_dir": str(HOME / "models"),
    "engine_flags": ["--reserve-vram", "1.0"],
    "whisper": "small.en",
    "claude_model": "",                         # empty: the one Claude Code uses by itself
    "use": {},                                  # which models: {"film": "q8", "pictures": "qwen-q4"}; empty means the best that is here
    "paid": {},                                 # paid models: {"with": {"film": "kling/..."}, "limit": 10}; the key itself is not here, see keys.py
    "remind": True,                             # a message on the screen when a video has to be posted by hand
    "film_frame": "full",                       # full: 1920 x 1088, hd: 1280 x 704 for smaller cards
}


def load() -> dict:
    try:
        saved = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        saved = {}
    out = {**DEFAULTS, **saved}
    if os.environ.get("REEL_ENGINE_URL"):
        out["engine_url"] = os.environ["REEL_ENGINE_URL"]
    return out


def save(**changes) -> dict:
    try:
        saved = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        saved = {}
    saved.update(changes)
    CONFIG.write_text(json.dumps(saved, indent=1), encoding="utf-8")
    return load()
