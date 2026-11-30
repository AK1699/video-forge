"""Renderers: assemble per-scene clips + audio stems + caption timings into the
final MP4.

- ffmpeg : concat clips, build a voice bed, duck music under it, burn the SRT
           captions. Works today; the tested default.
- remotion: hand the clips/audio/captions.json to the Remotion scaffold in
            video-forge/remotion and `npx remotion render`. Gated on
            `npm install` having been run there (node_modules present).
"""

from abc import ABC, abstractmethod
from pathlib import Path
import shutil
import subprocess

import textwrap

from .ffutil import run, probe_duration, has_filter, find_font

_SUB_STYLE = "Alignment=2,MarginV=70,Fontsize=18,Outline=2,Shadow=1,BorderStyle=1"


class CapabilityGap(Exception):
    pass


def _esc_path(p):
    return str(Path(p).resolve()).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _subtitles_filter(srt_path):
    """libass path: one filter, SRT with styling. Escape the path and the
    comma-separated force_style (commas are filtergraph separators)."""
    style = _SUB_STYLE.replace(",", "\\,")
    return f"subtitles={_esc_path(srt_path)}:force_style={style}"


def _drawtext_chain(project_dir, captions, canvas, font):
    """libfreetype path: one time-gated drawtext per scene, each reading its
    pre-wrapped caption from a textfile. Returns the filter chain string."""
    W, H = canvas
    fontsize = max(22, W // 24)
    wrap = max(16, W // (fontsize * 6 // 10))
    capdir = Path(project_dir) / "video" / "_cap"
    capdir.mkdir(parents=True, exist_ok=True)
    parts = []
    for s in captions["scenes"]:
        tf = capdir / f"{s['scene_id']}.txt"
        tf.write_text("\n".join(textwrap.wrap(s["caption"], wrap)) or s["caption"])
        parts.append(
            f"drawtext=fontfile={_esc_path(tf)}:textfile={_esc_path(tf)}"
            f":fontcolor=white:fontsize={fontsize}:x=(w-text_w)/2:y=h-text_h-{H//12}"
            f":box=1:boxcolor=black@0.45:boxborderw=18:line_spacing=8"
            f":enable='between(t\\,{s['start']}\\,{s['end']})'"
        )
    return ",".join(parts)


def caption_plan(project_dir, captions, canvas, srt_path, font_override=None):
    """Pick the best caption-burn strategy available. Returns (kind, payload,
    warning):
      - ("vf", filter_string, None)          libass subtitles or libfreetype drawtext
      - ("overlay", [(png,start,end)], None) Pillow PNGs over the `overlay` filter
      - ("none", None, warning)              no text support anywhere; skip + warn
    Order: subtitles (best typography) > PIL overlay (works on any ffmpeg with
    `overlay`) > drawtext > skip."""
    from . import pilcap

    if has_filter("subtitles"):
        return "vf", _subtitles_filter(srt_path), None
    font = find_font(font_override)
    if pilcap.available() and font and has_filter("overlay"):
        try:
            pngs = pilcap.render_caption_pngs(project_dir, captions, canvas, font)
            return "overlay", pngs, None
        except Exception as e:  # never fail the whole render over captions
            last_resort = f"PIL caption render failed ({e}); "
        else:
            last_resort = ""
    else:
        last_resort = ""
    if has_filter("drawtext") and font:
        return "vf", _drawtext_chain(project_dir, captions, canvas, font), None
    reason = ("this ffmpeg has no 'subtitles'/'drawtext' filter and Pillow is "
              "unavailable (run video-forge/bootstrap.sh for PNG captions)")
    return "none", None, (
        f"{last_resort}captions not burned — {reason}. The edit still renders "
        "with motion + audio; use --renderer remotion or a full ffmpeg. Timings "
        "are in video/captions.json and video/captions.srt.")


def _overlay_cmd_parts(pngs, base_idx):
    """Build (extra_inputs, filter_complex, out_label) chaining one timed
    overlay per caption PNG onto [0:v]."""
    inputs, chain, last = [], [], "0:v"
    for n, (png, start, end) in enumerate(pngs):
        inputs += ["-i", str(png)]
        idx = base_idx + n
        lbl = f"cap{n}"
        chain.append(f"[{last}][{idx}:v]overlay=0:0:"
                     f"enable=between(t\\,{start}\\,{end})[{lbl}]")
        last = lbl
    return inputs, ";".join(chain), last


class Renderer(ABC):
    name = "base"

    @abstractmethod
    def render(self, project_dir, clips, voice_files, music_file,
               captions, captions_srt, canvas, out_path, font=None):
        """Assemble to out_path. Returns (duration_seconds, warnings list)."""

    def preflight(self):
        pass


def _concat_clips(clips, out_path):
    listing = out_path.parent / "_clips.txt"
    listing.write_text("".join(f"file '{Path(c).resolve()}'\n" for c in clips))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-c", "copy", str(out_path)])
    listing.unlink(missing_ok=True)


def _build_audio(voice_files, music_file, out_path):
    """Voice bed (concatenated per-scene narration) with the score ducked under
    it. Returns the mixed WAV path, or None if there is no audio at all."""
    voice_bed = None
    if voice_files:
        inputs = []
        for v in voice_files:
            inputs += ["-i", str(v)]
        n = len(voice_files)
        concat = "".join(f"[{i}:a]" for i in range(n))
        voice_bed = out_path.parent / "_voice_bed.wav"
        run(["ffmpeg", "-y", *inputs, "-filter_complex",
             f"{concat}concat=n={n}:v=0:a=1,aresample=44100,"
             f"aformat=channel_layouts=stereo[a]",
             "-map", "[a]", str(voice_bed)])

    if voice_bed and music_file:
        run(["ffmpeg", "-y", "-i", str(voice_bed), "-i", str(music_file),
             "-filter_complex",
             "[1:a]volume=0.30,aresample=44100,aformat=channel_layouts=stereo[m];"
             "[0:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]",
             "-map", "[a]", str(out_path)])
        voice_bed.unlink(missing_ok=True)
        return out_path
    if voice_bed:
        voice_bed.replace(out_path)
        return out_path
    if music_file:
        run(["ffmpeg", "-y", "-i", str(music_file),
             "-filter_complex", "aresample=44100,aformat=channel_layouts=stereo[a]",
             "-map", "[a]", str(out_path)])
        return out_path
    return None


class FfmpegRenderer(Renderer):
    name = "ffmpeg"

    def render(self, project_dir, clips, voice_files, music_file,
               captions, captions_srt, canvas, out_path, font=None):
        work = out_path.parent
        work.mkdir(parents=True, exist_ok=True)
        silent = work / "_clips.mp4"
        _concat_clips(clips, silent)
        mixed = _build_audio(voice_files, music_file, work / "_mixed.wav")

        kind, payload, warning = caption_plan(project_dir, captions, canvas,
                                              captions_srt, font)
        cmd = ["ffmpeg", "-y", "-i", str(silent)]
        if mixed:
            cmd += ["-i", str(mixed)]
        amap = (["-map", "1:a", "-c:a", "aac", "-b:a", "192k", "-shortest"]
                if mixed else [])

        if kind == "overlay":
            base_idx = 2 if mixed else 1
            inputs, fc, last = _overlay_cmd_parts(payload, base_idx)
            cmd += inputs + ["-filter_complex", fc, "-map", f"[{last}]"]
            cmd += amap + ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
        elif kind == "vf":
            cmd += ["-map", "0:v"] + (["-map", "1:a"] if mixed else [])
            cmd += ["-vf", payload, "-c:v", "libx264", "-pix_fmt", "yuv420p"]
            cmd += (["-c:a", "aac", "-b:a", "192k", "-shortest"] if mixed else [])
        else:  # none — keep clip video as-is
            cmd += ["-map", "0:v"] + (["-map", "1:a"] if mixed else [])
            cmd += ["-c:v", "copy"]
            cmd += (["-c:a", "aac", "-b:a", "192k", "-shortest"] if mixed else [])
        cmd += [str(out_path)]
        run(cmd)

        silent.unlink(missing_ok=True)
        if mixed:
            Path(mixed).unlink(missing_ok=True)
        if kind == "overlay":
            import shutil as _sh
            _sh.rmtree(Path(project_dir) / "video" / "_capng", ignore_errors=True)
        return probe_duration(out_path), ([warning] if warning else [])


class RemotionRenderer(Renderer):
    """Render through the Remotion scaffold shipped in video-forge/remotion.
    Captions animate from video/captions.json. Gated on `npm install`."""

    name = "remotion"

    def __init__(self):
        self.root = Path(__file__).resolve().parent.parent / "remotion"

    def preflight(self):
        if shutil.which("npx") is None:
            raise CapabilityGap("npx (Node.js) not on PATH — needed for Remotion.")
        if not (self.root / "node_modules").exists():
            raise CapabilityGap(
                f"Remotion deps not installed. Run `npm install` in {self.root}, "
                "or use --renderer ffmpeg.")

    def render(self, project_dir, clips, voice_files, music_file,
               captions, captions_srt, canvas, out_path, font=None):
        self.preflight()
        import json
        import shutil
        W, H = canvas
        project_id = Path(project_dir).resolve().name

        # Remotion loads assets only from its public/ dir (via staticFile) — it
        # rejects file:// URLs. Stage this project's clips + music there.
        pub = self.root / "public" / project_id
        shutil.rmtree(pub, ignore_errors=True)
        pub.mkdir(parents=True, exist_ok=True)
        clip_names = []
        for c in clips:
            shutil.copy(c, pub / Path(c).name)
            clip_names.append(f"{project_id}/{Path(c).name}")
        music_name = ""
        if music_file:
            shutil.copy(music_file, pub / Path(music_file).name)
            music_name = f"{project_id}/{Path(music_file).name}"

        # Per-scene narration, aligned to each scene's start so the voice-over
        # tracks the timeline (not bunched at t=0). voice_files is in scene order,
        # matching captions["scenes"]; fall back to t=0 if a start is missing.
        scenes = captions.get("scenes", [])
        voice_items = []
        for i, v in enumerate(voice_files):
            shutil.copy(v, pub / Path(v).name)
            start = scenes[i]["start"] if i < len(scenes) else 0.0
            voice_items.append({"src": f"{project_id}/{Path(v).name}",
                                "start": start})

        props = {
            "fps": 30, "width": W, "height": H,
            "captions": captions,  # inlined; the composition needs no file read
            "clips": clip_names,
            "music": music_name,
            "voice": voice_items,
        }
        props_path = out_path.parent / "_remotion_props.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        props_path.write_text(json.dumps(props))
        try:
            subprocess.run(
                ["npx", "remotion", "render", "src/index.ts", "FinalEdit",
                 str(out_path.resolve()), f"--props={props_path}"],
                cwd=self.root, check=True)
        finally:
            props_path.unlink(missing_ok=True)
            shutil.rmtree(pub, ignore_errors=True)
        return probe_duration(out_path), []


_REGISTRY = {"ffmpeg": FfmpegRenderer, "remotion": RemotionRenderer}


def get_renderer(name):
    if name not in _REGISTRY:
        raise ValueError(f"unknown renderer '{name}' "
                         f"(available: {', '.join(_REGISTRY)})")
    return _REGISTRY[name]()
