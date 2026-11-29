"""PNG caption rendering (Pillow).

The reliable caption path for ffmpeg builds without libass/libfreetype: render
one transparent full-canvas PNG per scene with the wrapped caption over a
translucent band, then let the renderer overlay each PNG during its time
window via the near-universal `overlay` filter. Imported only when Pillow is
available (video-forge's .venv), so the module stays optional.
"""

from pathlib import Path


def available():
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


def _wrap(draw, text, font, max_width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def render_caption_pngs(project_dir, captions, canvas, font_path):
    """Return [(png_path, start, end)] — one full-canvas RGBA caption per scene."""
    from PIL import Image, ImageDraw, ImageFont

    W, H = canvas
    fontsize = max(30, W // 22)
    font = ImageFont.truetype(font_path, fontsize)
    line_h = int(fontsize * 1.3)
    capdir = Path(project_dir) / "video" / "_capng"
    capdir.mkdir(parents=True, exist_ok=True)

    out = []
    for s in captions["scenes"]:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        lines = _wrap(d, s["caption"], font, int(W * 0.84))
        block_h = line_h * len(lines)
        y0 = int(H * 0.82) - block_h
        pad = int(fontsize * 0.7)
        d.rounded_rectangle(
            [int(W * 0.05), y0 - pad, int(W * 0.95), y0 + block_h + pad],
            radius=int(fontsize * 0.5), fill=(0, 0, 0, 140))
        for i, line in enumerate(lines):
            tw = d.textlength(line, font=font)
            x = (W - tw) / 2
            y = y0 + i * line_h
            # soft shadow then white fill
            d.text((x + 2, y + 2), line, font=font, fill=(0, 0, 0, 190))
            d.text((x, y), line, font=font, fill=(255, 255, 255, 255))
        p = capdir / f"{s['scene_id']}.png"
        img.save(p)
        out.append((p, s["start"], s["end"]))
    return out
