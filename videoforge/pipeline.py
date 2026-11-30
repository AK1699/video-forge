"""Video Forge pipeline: image/voice/music packages -> final.mp4 + video-package.json.

Order: per-scene clips (ClipProvider) -> caption timings (captions) ->
assembled edit (Renderer). Voice and music are optional; if their packages are
absent the edit is still produced (silent / music-only). ffmpeg is required.
"""

import datetime
import json
from pathlib import Path

from . import captions as captions_mod
from .clips import get_clip_provider, CapabilityGap as ClipGap
from .ffutil import require_ffmpeg, canvas_for, probe_duration
from .render import get_renderer, CapabilityGap as RenderGap

IMAGE_PACKAGE_REL = Path("reports") / "image-package.json"
VOICE_PACKAGE_REL = Path("reports") / "voice-package.json"
MUSIC_PACKAGE_REL = Path("reports") / "music-package.json"
VIDEO_PACKAGE_REL = Path("reports") / "video-package.json"
CLIPS_DIR_REL = Path("video") / "clips"
FINAL_REL = Path("video") / "final.mp4"


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _load(project_dir, rel, required=True, what=""):
    path = Path(project_dir) / rel
    if not path.exists():
        if required:
            raise FileNotFoundError(f"{rel} not found — {what}")
        return None
    with open(path) as f:
        return json.load(f)


def run(project_dir, clip_provider="mock", renderer="ffmpeg",
        caption_mode="mock"):
    project_dir = Path(project_dir)
    require_ffmpeg()

    img = _load(project_dir, IMAGE_PACKAGE_REL, True, "run image-forge first")
    voice = _load(project_dir, VOICE_PACKAGE_REL, False)
    music = _load(project_dir, MUSIC_PACKAGE_REL, False)

    canvas = canvas_for(img.get("aspect_ratio", "9:16"))
    provider = get_clip_provider(clip_provider)
    provider.preflight()

    # 1. per-scene motion clips
    clip_records, clip_paths = [], []
    for scene in img["images"]:
        sid = scene["scene_id"]
        src = project_dir / scene["file"]
        rel = CLIPS_DIR_REL / f"{sid}.{provider.ext}"
        out = project_dir / rel
        if not src.exists():
            raise FileNotFoundError(f"scene image {scene['file']} missing")
        actual = provider.clip(src, scene["duration_seconds"], canvas, out)
        ok = out.exists() and out.stat().st_size > 0
        clip_paths.append(out)
        clip_records.append({
            "scene_id": sid,
            "scene_number": scene["scene_number"],
            "file": str(rel),
            "duration_seconds": round(actual, 3),
            "source_image": scene["file"],
            "motion": provider.name,
            "status": "pass" if ok else "fail",
        })

    # 2. caption timings (captions.json for Remotion, captions.srt for ffmpeg)
    captions = captions_mod.build(project_dir, img, voice, mode=caption_mode)
    captions_srt = project_dir / captions_mod.CAPTIONS_SRT_REL

    # 3. assemble
    voice_files = ([project_dir / v["file"] for v in voice["voices"]]
                   if voice else [])
    music_file = (project_dir / music["file"]) if music else None
    rend = get_renderer(renderer)
    rend.preflight()
    final = project_dir / FINAL_REL
    duration, warnings = rend.render(project_dir, clip_paths, voice_files,
                                     music_file, captions, captions_srt,
                                     canvas, final)

    status = ("pass" if final.exists() and all(c["status"] == "pass" for c in clip_records)
              else "fail")
    package = {
        "project_id": img["project_id"],
        "story_id": img["story_id"],
        "title": img["title"],
        "generated": _now(),
        "status": status,
        "aspect_ratio": img.get("aspect_ratio", "9:16"),
        "duration_seconds": round(duration, 3),
        "final_video": str(FINAL_REL),
        "renderer": rend.name,
        "captions_file": str(captions_mod.CAPTIONS_JSON_REL),
        "clips": clip_records,
        "audio": {
            "voice": str(VOICE_PACKAGE_REL) if voice else "",
            "music": music["file"] if music else "",
        },
        "warnings": warnings,
        "next_modules": [],
    }
    out_path = project_dir / VIDEO_PACKAGE_REL
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(package, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return package
