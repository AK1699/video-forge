"""Video Forge CLI.

Usage:
  python3 -m videoforge run <project_dir>
        [--clip mock|wan] [--renderer ffmpeg|remotion] [--captions mock|whisper]
  python3 -m videoforge captions <project_dir> [--captions mock|whisper]
"""

import argparse
import sys

from . import captions as captions_mod
from . import pipeline
from .clips import CapabilityGap as ClipGap
from .ffutil import FfmpegMissing
from .render import CapabilityGap as RenderGap


def cmd_run(args):
    try:
        pkg = pipeline.run(args.project_dir, args.clip, args.renderer, args.captions)
    except (ClipGap, RenderGap, FfmpegMissing) as e:
        print(f"✗ {e}", file=sys.stderr)
        sys.exit(1)
    except FileNotFoundError as e:
        print(f"✗ {e}", file=sys.stderr)
        sys.exit(1)
    print(f"✓ assembled {pkg['duration_seconds']}s edit "
          f"({len(pkg['clips'])} clips, {pkg['renderer']} renderer, "
          f"{pkg['aspect_ratio']}) [{pkg['status']}]")
    print(f"✓ final video: {pkg['final_video']}")
    for w in pkg.get("warnings", []):
        print(f"  ⚠ {w}")
    print(f"✓ video package: {pipeline.VIDEO_PACKAGE_REL}")


def cmd_captions(args):
    img = pipeline._load(args.project_dir, pipeline.IMAGE_PACKAGE_REL, True,
                         "run image-forge first")
    voice = pipeline._load(args.project_dir, pipeline.VOICE_PACKAGE_REL, False)
    cap = captions_mod.build(args.project_dir, img, voice, mode=args.captions)
    print(f"✓ {len(cap['scenes'])} scene caption blocks, "
          f"{cap['total_seconds']}s ({cap['mode']})")
    print(f"✓ {captions_mod.CAPTIONS_JSON_REL} + {captions_mod.CAPTIONS_SRT_REL}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="videoforge")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("run")
    p.add_argument("project_dir")
    p.add_argument("--clip", default="mock")
    p.add_argument("--renderer", default="ffmpeg")
    p.add_argument("--captions", default="mock")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("captions")
    p.add_argument("project_dir")
    p.add_argument("--captions", default="mock")
    p.set_defaults(func=cmd_captions)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
