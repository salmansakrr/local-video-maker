#!/bin/sh
here="$(cd "$(dirname "$0")" && pwd)"
py="$here/venv/bin/python"; [ -x "$py" ] || py="$here/venv/Scripts/python.exe"
PYTHONPATH="$here" exec "$py" -X utf8 -m reel "$@"
