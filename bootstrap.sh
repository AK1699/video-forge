#!/bin/sh
# Set up video-forge's optional .venv (Pillow) so the ffmpeg renderer can burn
# captions as PNG overlays on ffmpeg builds that lack libass/libfreetype.
# Safe to skip: without it, captions degrade gracefully (timings still written
# to video/captions.json) and the Remotion renderer burns them instead.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install --quiet --upgrade pip
"$DIR/.venv/bin/pip" install --quiet pillow
echo "✓ video-forge/.venv ready (Pillow installed) — PNG caption overlay enabled"
