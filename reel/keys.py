"""Keys and passwords. They live in the person's own folder, outside the studio, so no film, no copy of the studio and no AI helper working inside it carries them along.
They are never shown again, never written to a log, and each one is only sent to the place it belongs to."""
from __future__ import annotations

import json
import os
from pathlib import Path

PLACE = Path(os.environ.get("REEL_KEYS") or Path.home() / ".local-video-maker-keys.json")


def _all() -> dict:
    try:
        return json.loads(PLACE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get(name: str):
    return _all().get(name) or (os.environ.get("FAL_KEY", "").strip() if name == "fal" else None) or None


def put(name: str, value) -> None:
    """Keeps one, or forgets it when it is empty."""
    kept = _all()
    kept.pop(name, None)
    if value:
        kept[name] = value
    part = PLACE.with_suffix(".part")
    part.unlink(missing_ok=True)
    with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:          # nobody else on this computer may read it
        json.dump(kept, out)
    part.replace(PLACE)
