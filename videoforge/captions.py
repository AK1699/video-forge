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


# Breath held after a spoken line ends before the scene cuts — gives the
# viewer a beat to absorb it, and keeps the rhythm even instead of lurching.
SPOKEN_TAIL_SECONDS = 1.1


def _voice_seconds(voice_package, scene_id):
    """Actual narration length for a scene, or None if unknown/silent."""
    if not voice_package:
        return None
    v = next((v for v in voice_package["voices"]
              if v["scene_id"] == scene_id), None)
    return v.get("duration_seconds") if v else None


def _scene_duration(img, voice_package):
    """Cut the edit TO the audio: a spoken scene holds for its narration plus a
    fixed breath, so the voice is never chopped mid-sentence and the pauses are
    consistent. Silent/held beats keep their designed (deliberately long)
    duration — the plant and summit are meant to linger."""
    designed = img["duration_seconds"]
    if not (img["caption"] or "").strip():
        return designed  # intentional silent beat — hold as authored
    vdur = _voice_seconds(voice_package, img["scene_id"])
    if not vdur or vdur <= 0.5:
        return designed  # no usable narration length — fall back to designed
    return round(vdur + SPOKEN_TAIL_SECONDS, 3)


def build(project_dir, image_package, voice_package=None, mode="mock"):
    """Build caption timings across the full timeline. Returns the captions dict.
    `mode`: 'mock' (even split) or 'whisper' (align on narration audio)."""
    project_dir = Path(project_dir)
    scenes, t = [], 0.0
    for img in image_package["images"]:
        dur = _scene_duration(img, voice_package)
        start, end = t, t + dur
        # Intentionally caption-less scenes (the direction's silent beats) carry
        # no words — never run whisper on their silent narration, which would
        # otherwise hallucinate phantom words (e.g. "You") onto the screen.
        if not (img["caption"] or "").strip():
            words = []
        elif mode == "whisper" and voice_package is not None:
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
    """Align the *authored* caption to the narration's real speech span.

    faster-whisper locates where speech actually begins and ends in the scene's
    narration; we then distribute the authored caption words across that span
    (shifted onto the global timeline). Deliberately NOT using whisper's own
    transcript as the on-screen text — that would surface mishearings and
    silence-hallucinations. On any failure (model/audio missing, version
    mismatch) we fall back to the voice clip's actual duration, so the words
    still finish when the narration does rather than stretching to the full
    image-hold, and only as a last resort to the even split over the slot."""
    voice = next((v for v in voice_package["voices"]
                  if v["scene_id"] == scene_id), None)
    audio = (project_dir / voice["file"]) if voice else None
    # Preferred fallback span: the real narration length, if we know it.
    vdur = voice.get("duration_seconds") if voice else None
    fb_end = min(end, start + vdur) if vdur else end
    try:
        if audio is None or not audio.exists():
            return _even_words(caption, start, fb_end)
        model = _whisper_model()
        segments, _ = model.transcribe(str(audio), word_timestamps=True)
        starts, ends = [], []
        for seg in segments:
            for w in (seg.words or []):
                starts.append(w.start)
                ends.append(w.end)
        if not starts:
            return _even_words(caption, start, fb_end)
        # Clamp the detected speech span inside the scene window.
        sp_start = max(0.0, min(starts))
        sp_end = min(end - start, max(ends))
        if sp_end <= sp_start:
            return _even_words(caption, start, fb_end)
        return _even_words(caption, start + sp_start, start + sp_end)
    except Exception:
        return _even_words(caption, start, fb_end)


_WHISPER_MODEL = None


def _whisper_model():
    """Load the model once per process (reused across scenes)."""
    global _WHISPER_MODEL
    if _WHISPER_MODEL is None:
        from faster_whisper import WhisperModel
        _WHISPER_MODEL = WhisperModel("base", device="cpu", compute_type="int8")
    return _WHISPER_MODEL
