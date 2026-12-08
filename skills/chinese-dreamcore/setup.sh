#!/bin/bash
# One-time setup: a private Python env with NumPy, Pillow and a bundled ffmpeg.
#   bash setup.sh            grade photos, clips, LUTs, learn looks
#   bash setup.sh --reel     + faster-whisper, to time a reel to a voiceover
#   VENV=/path bash setup.sh use (and fill) an existing venv instead of ./.venv
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
VENV="${VENV:-$DIR/.venv}"
PY3="$(command -v python3 || command -v python || true)"
if [ ! -x "$VENV/bin/python" ]; then
  if [ -z "$PY3" ]; then echo "needs Python 3.9+ (python3 not found)" >&2; exit 1; fi
  "$PY3" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { echo "needs Python 3.9+" >&2; exit 1; }
  "$PY3" -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install -q --disable-pip-version-check -r "$DIR/requirements.txt"
if [ "${1:-}" = "--reel" ]; then
  "$VENV/bin/python" -m pip install -q --disable-pip-version-check -r "$DIR/requirements-reel.txt"
fi
echo "ready: $VENV/bin/python $DIR/scripts/dreamcore.py looks <photo>"
