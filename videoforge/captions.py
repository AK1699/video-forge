"""Caption timings.

Two outputs, one timeline:
- video/captions.json : word-level timings (Remotion/Motion Canvas consume this)
- video/captions.srt  : one cue per scene, full caption (the ffmpeg renderer burns this)

The scene durations in the image package are authoritative for the timeline;
word timings are distributed within each scene. mock = deterministic split
weighted by word length; whisper = faster-whisper alignment on the narration.
"""

import json
from pathlib import Path

from .ffutil import srt_timestamp

CAPTIONS_JSON_REL = Path("video") / "captions.json"
CAPTIONS_SRT_REL = Path("video") / "captions.srt"


def _even_words(caption, start, end):
    words = caption.split()
    if not words:
        return []
    span = end - start
    weights = [max(1, len(w)) for w in words]
    total = sum(weights)
    out, t = [], start
    for w, wt in zip(words, weights):
        dt = span * wt / total
        out.append({"word": w, "start": round(t, 3), "end": round(t + dt, 3)})
        t += dt
    out[-1]["end"] = round(end, 3)
    return out


def build(project_dir, image_package, voice_package=None, mode="mock"):
    """Build caption timings across the full timeline. Returns the captions dict.
    `mode`: 'mock' (even split) or 'whisper' (align on narration audio)."""
    project_dir = Path(project_dir)
    scenes, t = [], 0.0
    for img in image_package["images"]:
        dur = img["duration_seconds"]
        start, end = t, t + dur
        if mode == "whisper" and voice_package is not None:
            words = _whisper_words(project_dir, voice_package, img["scene_id"],
                                   img["caption"], start, end)
        else:
            words = _even_words(img["caption"], start, end)
        scenes.append({
            "scene_id": img["scene_id"],
            "scene_number": img["scene_number"],
            "caption": img["caption"],
            "start": round(start, 3),
            "end": round(end, 3),
            "words": words,
        })
        t = end

    captions = {"mode": mode, "total_seconds": round(t, 3), "scenes": scenes}
    (project_dir / CAPTIONS_JSON_REL).parent.mkdir(parents=True, exist_ok=True)
    with open(project_dir / CAPTIONS_JSON_REL, "w") as f:
        json.dump(captions, f, indent=2, ensure_ascii=False)
        f.write("\n")
    _write_srt(project_dir, scenes)
    return captions


def _write_srt(project_dir, scenes):
    lines = []
    for i, s in enumerate(scenes, start=1):
        lines.append(str(i))
        lines.append(f"{srt_timestamp(s['start'])} --> {srt_timestamp(s['end'])}")
        lines.append(s["caption"])
        lines.append("")
    with open(project_dir / CAPTIONS_SRT_REL, "w") as f:
        f.write("\n".join(lines))


def _whisper_words(project_dir, voice_package, scene_id, caption, start, end):
    """faster-whisper word timings for one scene's narration, shifted onto the
    global timeline. Any failure (model missing, audio missing, decoder/version
    mismatch) falls back to the even split, so a run never hard-fails on
    alignment."""
    try:
        from faster_whisper import WhisperModel
        voice = next((v for v in voice_package["voices"]
                      if v["scene_id"] == scene_id), None)
        if voice is None:
            return _even_words(caption, start, end)
        audio = project_dir / voice["file"]
        if not audio.exists():
            return _even_words(caption, start, end)
        model = _whisper_model()
        segments, _ = model.transcribe(str(audio), word_timestamps=True)
        words = []
        for seg in segments:
            for w in (seg.words or []):
                words.append({"word": w.word.strip(),
                              "start": round(start + w.start, 3),
                              "end": round(start + w.end, 3)})
        return words or _even_words(caption, start, end)
    except Exception:
        return _even_words(caption, start, end)


_WHISPER_MODEL = None


def _whisper_model():
    """Load the model once per process (reused across scenes)."""
    global _WHISPER_MODEL
    if _WHISPER_MODEL is None:
        from faster_whisper import WhisperModel
        _WHISPER_MODEL = WhisperModel("base", device="cpu", compute_type="int8")
    return _WHISPER_MODEL
