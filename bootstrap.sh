#!/bin/sh
# Set up video-forge's .venv:
#   - Pillow        -> PNG caption overlay on ffmpeg builds without libass/freetype
#   - faster-whisper -> real word-timing captions (`--captions whisper`)
# Uses Python 3.12/3.13 (faster-whisper's CTranslate2/av need it; 3.15 has no wheels).
# av is pinned <15 because faster-whisper 1.2.x breaks on PyAV >=16. Safe to skip:
# without it, captions degrade gracefully and Remotion can burn them instead.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
PY=$(command -v python3.12 || command -v python3.13 || command -v python3)
"$PY" -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install --quiet --upgrade pip
"$DIR/.venv/bin/pip" install --quiet pillow faster-whisper
"$DIR/.venv/bin/pip" install --quiet --only-binary=av 'av==13.1.0'
echo "✓ video-forge/.venv ready (Pillow + faster-whisper) — PNG captions + --captions whisper"
