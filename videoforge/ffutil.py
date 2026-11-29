"""ffmpeg / ffprobe helpers. ffmpeg is the one hard runtime dependency of
video-forge (the mock clip provider and the ffmpeg renderer both use it)."""

import json
import shutil
import subprocess
from pathlib import Path


class FfmpegMissing(Exception):
    pass


def require_ffmpeg():
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise FfmpegMissing(
                f"{tool} not found on PATH. Install it (`brew install ffmpeg`) "
                "to assemble video.")


_FILTERS_CACHE = None
_FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Helvetica.ttc",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/Library/Fonts/Arial.ttf",
]


def has_filter(name):
    """True if the local ffmpeg build exposes the named filter. Cached.
    Filter lines look like ' TS overlay  VV->V  Overlay...' — the first token
    is a flags column drawn from [.TSVAN], the second is the filter name."""
    global _FILTERS_CACHE
    if _FILTERS_CACHE is None:
        import re
        out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"],
                             capture_output=True, text=True).stdout
        _FILTERS_CACHE = set()
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2 and re.fullmatch(r"[.TSVAN]{1,3}", parts[0]):
                _FILTERS_CACHE.add(parts[1])
    return name in _FILTERS_CACHE


def find_font(override=None):
    for cand in ([override] if override else []) + _FONT_CANDIDATES:
        if cand and Path(cand).exists():
            return cand
    return None


def run(args):
    """Run an ffmpeg/ffprobe command, raising with stderr on failure."""
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{args[0]} failed:\n{proc.stderr.strip()[-1500:]}")
    return proc.stdout


def probe_duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "json", str(path)])
    return float(json.loads(out)["format"]["duration"])


# Canonical render canvas for an aspect ratio string "W:H".
_PRESETS = {
    "9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080),
    "4:5": (1080, 1350), "5:4": (1350, 1080), "2:3": (1080, 1620),
    "3:2": (1620, 1080),
}


def canvas_for(aspect):
    if aspect in _PRESETS:
        return _PRESETS[aspect]
    try:
        w, h = (float(x) for x in aspect.split(":"))
        if h >= w:
            H, W = 1920, int(round(1920 * w / h))
        else:
            W, H = 1920, int(round(1920 * h / w))
        return (W - W % 2, H - H % 2)
    except Exception:
        return (1080, 1920)


def srt_timestamp(seconds):
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
