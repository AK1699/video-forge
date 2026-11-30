"""Clip providers: turn a scene still into a motion clip.

- mock : ffmpeg Ken Burns (slow zoom) on the still, scaled/padded to the render
         canvas. Produces a real, silent MP4 clip. Works today.
- wan  : ComfyUI + Wan 2.2 image-to-video. Adapter posts an image-to-video
         workflow to a running ComfyUI server; gated on it being reachable.

The provider only makes per-scene clips; final assembly is the renderer's job.
"""

from abc import ABC, abstractmethod
from pathlib import Path

from .ffutil import run, probe_duration


class CapabilityGap(Exception):
    pass


class ClipProvider(ABC):
    name = "base"
    fps = 30
    ext = "mp4"  # output container/extension the pipeline names the clip with

    @abstractmethod
    def clip(self, image_path, duration, canvas, out_path):
        """Render a `duration`-second clip at `canvas` (W, H) from `image_path`
        to `out_path` (silent MP4). Returns actual duration in seconds."""

    def preflight(self):
        pass


class KenBurnsClipProvider(ClipProvider):
    """ffmpeg Ken Burns: the open-source stand-in for Wan 2.2 motion. A gentle
    continuous zoom on the still, letterboxed to the canvas. Deterministic."""

    name = "kenburns-mock"

    def clip(self, image_path, duration, canvas, out_path):
        W, H = canvas
        frames = max(1, int(round(duration * self.fps)))
        # Pre-scale large so zoompan has headroom, pad to canvas, slow zoom in.
        vf = (
            f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,"
            f"zoompan=z='min(zoom+0.0004,1.12)':d={frames}:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={self.fps},"
            f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black,format=yuv420p"
        )
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        run(["ffmpeg", "-y", "-loop", "1", "-i", str(image_path),
             "-t", f"{duration:.3f}", "-vf", vf, "-r", str(self.fps),
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(out_path)])
        return probe_duration(out_path)


class WanClipProvider(ClipProvider):
    """ComfyUI + Wan 2.2 image-to-video. Adapter submits an i2v workflow to a
    ComfyUI server (default http://127.0.0.1:8188) and retrieves the clip.

    Wired but unverified against a live ComfyUI install — validate before
    relying on it. Requires a Wan 2.2 i2v workflow JSON in the forge's
    `workflows/wan22_i2v.json` with {{IMAGE}}, {{FRAMES}}, {{OUT}} placeholders.
    """

    name = "wan2.2"

    def __init__(self, server="http://127.0.0.1:8188"):
        self.server = server

    def preflight(self):
        import urllib.request
        import urllib.error
        try:
            urllib.request.urlopen(f"{self.server}/system_stats", timeout=3)
        except (urllib.error.URLError, OSError) as e:
            raise CapabilityGap(
                f"ComfyUI not reachable at {self.server} ({e}). Start ComfyUI "
                "with the Wan 2.2 i2v nodes, or use --clip mock.")

    def clip(self, image_path, duration, canvas, out_path):
        self.preflight()
        raise CapabilityGap(
            "Wan 2.2 workflow submission is an integration stub: provide "
            "workflows/wan22_i2v.json and a running ComfyUI, then implement the "
            "/prompt POST + /history poll here. Use --clip mock meanwhile.")


class StillClipProvider(ClipProvider):
    """Passthrough: no ffmpeg motion — hands the untouched still to the
    renderer so the renderer animates it. Pair with --renderer remotion, which
    then does the camera move (push-in + drift) and cross-dissolves natively in
    the composition, giving richer, per-scene-varied motion than a baked zoom.
    (With --renderer ffmpeg this yields a static shot, so it is remotion's partner.)"""

    name = "still"
    ext = "png"

    def clip(self, image_path, duration, canvas, out_path):
        import shutil
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(image_path, out_path)
        return float(duration)


_REGISTRY = {"mock": KenBurnsClipProvider, "wan": WanClipProvider,
             "still": StillClipProvider}


def get_clip_provider(name):
    if name not in _REGISTRY:
        raise ValueError(f"unknown clip provider '{name}' "
                         f"(available: {', '.join(_REGISTRY)})")
    return _REGISTRY[name]()
