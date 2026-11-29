# video-forge

Post-production — the terminal module of the Creative Minds pipeline. Turns
scene stills + narration + score into the final emotional edit (MP4).

**Input:** `reports/image-package.json` (+ `voice-package.json`, `music-package.json` if present)
**Output:** `video/clips/scene-NNN.mp4`, `video/captions.json`, `video/captions.srt`, `video/final.mp4`, `reports/video-package.json`

```bash
python3 -m videoforge run <project_dir> \
    [--clip mock|wan] [--renderer ffmpeg|remotion] [--captions mock|whisper]
python3 -m videoforge captions <project_dir> [--captions mock|whisper]
```

ffmpeg is the one hard runtime dependency. The orchestrator invokes the `./vf`
launcher, which uses `video-forge/.venv` (Pillow, for PNG caption overlay) when
present and falls back to system `python3` otherwise. Set the venv up once with
`./bootstrap.sh` (optional — captions degrade gracefully without it).

## Three abstractions

**ClipProvider** — still → motion clip (`clips.py`)

| provider | engine | status |
|----------|--------|--------|
| `mock`   | ffmpeg Ken Burns (slow zoom) | works offline, default |
| `wan`    | ComfyUI + [Wan 2.2](https://github.com/Wan-Video) image-to-video | adapter wired, needs a running ComfyUI + i2v workflow |

**captions** — word-level timings (`captions.py`), written to `captions.json` (Remotion) and `captions.srt` (ffmpeg)

| mode      | engine | status |
|-----------|--------|--------|
| `mock`    | deterministic even split weighted by word length | works offline, default |
| `whisper` | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) alignment on the narration | adapter wired, needs `pip install faster-whisper` |

**Renderer** — clips + audio + captions → MP4 (`render.py`)

| renderer   | engine | status |
|------------|--------|--------|
| `ffmpeg`   | concat + voice bed + ducked music + burned captions | works offline, default |
| `remotion` | the scaffold in `remotion/` (animated word-by-word captions) | verified; needs `npm install` in `remotion/` |

The Remotion renderer stages the clips + music into `remotion/public/<project_id>/`
and references them via `staticFile` (Remotion rejects `file://` URLs), then
`npx remotion render`s the `FinalEdit` composition, which animates captions
word-by-word from `video/captions.json`.

### Captions and your ffmpeg build

The ffmpeg renderer burns captions with the best strategy available, in order:

1. **`subtitles`** filter (libass) — styled SRT, if your ffmpeg has it.
2. **Pillow PNG overlay** — renders each caption to a transparent PNG and
   composites it with the near-universal `overlay` filter. Works on *any*
   ffmpeg (needs `video-forge/.venv` via `./bootstrap.sh`). This is what makes
   captions burn on minimal ffmpeg builds that lack libass/libfreetype.
3. **`drawtext`** filter (libfreetype) — time-gated per-scene text.
4. **Skip + warn** — if none of the above is available, the edit still renders
   with motion + audio; timings remain in `video/captions.*` for Remotion.

## Security note

Reads/writes only inside the given `projects/<id>/` directory. The mock/ffmpeg
path makes no network calls; the `wan` adapter talks only to a local ComfyUI
server (default 127.0.0.1:8188). All models run on-device — nothing leaves the
machine. No auth; not a network service. Output is a local MP4 of your own
story — safe to keep in the project.
