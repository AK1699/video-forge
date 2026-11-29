"""Video Forge — post-production for the Creative Minds pipeline.

The terminal module: turns scene stills + narration + score into the final
emotional edit (MP4). Three concerns, three abstractions:

- ClipProvider (clips.py): still -> motion clip. mock = ffmpeg Ken Burns;
  wan = ComfyUI + Wan 2.2 image-to-video (gated).
- captions (captions.py): word-level timings. mock = deterministic even split;
  whisper = faster-whisper forced alignment (gated).
- Renderer (render.py): clips + audio + captions -> MP4. ffmpeg (default,
  works today) or remotion (scaffold provided, gated on `npm install`).

Reads the image/voice/music packages; writes video/final.mp4 and
reports/video-package.json. ffmpeg is the one hard runtime dependency.
"""

__version__ = "0.1.0"
