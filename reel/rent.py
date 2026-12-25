"""Filming on a graphics card rented by the hour. The studio stays here; only the drawing and filming happen there, on a ComfyUI the provider has ready.
This writes the one command that gets such a machine ready. It is made from the same list of files as everything else, so it cannot fall behind."""
from __future__ import annotations

from . import models

FOLDER = {"unet": "diffusion_models"}
BEST = {"film": "int8", "pictures": "qwen-int8", "music": "ace"}          # for cards of 24 GB and more, which is what is worth renting

TOP = r"""#!/usr/bin/env bash
# Local Video Maker: gets a rented machine with ComfyUI ready. Paste it into that machine's terminal.
# Safe to run again: finished files are kept, broken downloads go on where they stopped.
set -u
say() { echo "[Local Video Maker] $*"; }
C=""
for d in "${COMFY_HOME:-}" /workspace/runpod-slim/ComfyUI /workspace/ComfyUI /opt/ComfyUI /root/ComfyUI "$HOME/ComfyUI" /ComfyUI; do
  [ -n "$d" ] && [ -f "$d/main.py" ] && C="$d" && break
done
[ -n "$C" ] || C=$(find / -maxdepth 6 -name main.py -path '*ComfyUI/main.py' -printf '%h\n' 2>/dev/null | head -1)
[ -n "$C" ] || { say "No ComfyUI was found here. Rent a machine with a ComfyUI template, or set COMFY_HOME to its folder."; exit 1; }
say "ComfyUI is in $C"
cd "$C" || exit 1

HAVE=$(sed -n 's/^__version__ *= *"\([0-9.]*\)".*/\1/p' comfyui_version.py 2>/dev/null)
NEW=0
if [ "$(printf '%s\n%s\n' "${HAVE:-0}" "@VERSION@" | sort -V | head -1)" != "@VERSION@" ]; then
  say "Updating ComfyUI from ${HAVE:-an old version} to @VERSION@"
  if git fetch -q --depth 1 origin tag "v@VERSION@" && git checkout -q "v@VERSION@"; then
    PY=python3
    for p in "$C/venv/bin/python" "$C/.venv/bin/python" "$C/.venv-cu128/bin/python" "$C/../venv/bin/python" /venv/main/bin/python /opt/venv/bin/python; do [ -x "$p" ] && PY="$p" && break; done
    "$PY" -m pip install -q -r requirements.txt || say "Something went wrong while updating; read the lines above."
    NEW=1
  else
    say "It could not be updated by itself. Choose a newer ComfyUI template if filming fails."
  fi
fi

NEED=@NEED@
FREE=$(( $(df -Pk "$C" | awk 'NR==2 {print $4}') / 1000000 ))
mkdir -p models
HERE=$(( $(du -sk models | awk '{print $1}') / 1000000 ))
[ $(( FREE + HERE )) -ge "$NEED" ] || { say "The files need about $NEED GB and only $FREE GB are free. Give the machine a bigger volume and run this again."; exit 1; }

BAD=0
size() { if [ -f "$1" ]; then echo $(( $(wc -c < "$1") )); else echo 0; fi; }
get() {  # folder, address, bytes, sha256
  local f="models/$1/${2##*/}"
  mkdir -p "models/$1"
  if [ "$(size "$f")" != "$3" ] || [ ! -f "$f.ok" ]; then
    say "Getting ${2##*/} ($(( $3 / 1000000 )) MB)"
    [ "$(size "$f")" -gt "$3" ] && rm -f "$f"
    if [ "$(size "$f")" != "$3" ]; then
      curl -fL --retry 8 --retry-delay 3 -C - --progress-bar -o "$f" "$2" || { say "It broke off. Run this again to go on."; BAD=1; return; }
    fi
    if [ "$(sha256sum < "$f" | cut -c1-64)" = "$4" ]; then touch "$f.ok"; else say "${2##*/} arrived broken and was removed. Run this again."; rm -f "$f"; BAD=1; fi
  fi
}
"""
END = r"""
[ "$BAD" = 0 ] || { say "Not everything is here yet. Run this again."; exit 1; }
say "Everything is here."
[ "$NEW" = 0 ] || say "ComfyUI was updated: restart this machine once from its page at your provider."
say "Now go back to the studio, put in this machine's address and press Connect."
say "It costs money as long as it runs. Stop it at your provider when you are done."
"""


def script(parts=("film", "pictures", "music"), files: list | None = None) -> str:
    if files is None:
        wanted = [k for part in ("film", "pictures", "music") if part in parts for k in models.SETS[part][BEST[part]]["files"]]
        files = [(FOLDER.get(f, f), models.HF + at, size, sha) for f, at, size, sha in (models.FILES[k] for k in wanted)]
    need = round(sum(f[2] for f in files) / 1e9) + 5
    lines = "\n".join(f'get {folder} "{at}" {size} {sha}' for folder, at, size, sha in files)
    return TOP.replace("@VERSION@", models.COMFY.lstrip("v")).replace("@NEED@", str(need)) + lines + "\n" + END


def about(parts=("film", "pictures", "music")) -> dict:
    return {"gb": round(sum(models.size_gb(p, BEST[p]) for p in parts)), "parts": list(parts)}
