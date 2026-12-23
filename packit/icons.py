"""Small Material-style outline icons drawn with Pillow."""

from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw

# Drawers paint white strokes on an L mask; the mask is colored at the end.
_MASK = 255


def _draw_folder(d: ImageDraw.ImageDraw, s: float) -> None:
    d.line(
        [(10 * s, 32 * s), (10 * s, 24 * s), (36 * s, 24 * s), (44 * s, 32 * s), (86 * s, 32 * s)],
        fill=_MASK, width=int(7 * s), joint="curve",
    )
    d.rounded_rectangle((10 * s, 30 * s, 86 * s, 80 * s), radius=9 * s, outline=_MASK, width=int(7 * s))


def _draw_archive(d: ImageDraw.ImageDraw, s: float) -> None:
    d.rounded_rectangle((14 * s, 40 * s, 82 * s, 84 * s), radius=8 * s, outline=_MASK, width=int(7 * s))
    d.line([(10 * s, 22 * s), (86 * s, 22 * s)], fill=_MASK, width=int(7 * s))
    d.line([(18 * s, 22 * s), (24 * s, 40 * s)], fill=_MASK, width=int(7 * s))
    d.line([(78 * s, 22 * s), (72 * s, 40 * s)], fill=_MASK, width=int(7 * s))
    d.line([(48 * s, 48 * s), (48 * s, 68 * s)], fill=_MASK, width=int(7 * s))


def _draw_art(d: ImageDraw.ImageDraw, s: float) -> None:
    d.rounded_rectangle((12 * s, 16 * s, 84 * s, 80 * s), radius=11 * s, outline=_MASK, width=int(7 * s))
    d.ellipse((30 * s, 30 * s, 42 * s, 42 * s), fill=_MASK)
    d.line([(20 * s, 68 * s), (42 * s, 48 * s), (56 * s, 60 * s), (68 * s, 50 * s), (78 * s, 62 * s)],
           fill=_MASK, width=int(7 * s), joint="curve")


def _draw_shortcuts(d: ImageDraw.ImageDraw, s: float) -> None:
    d.rounded_rectangle((16 * s, 14 * s, 80 * s, 82 * s), radius=12 * s, outline=_MASK, width=int(7 * s))
    d.line([(30 * s, 44 * s), (42 * s, 56 * s), (64 * s, 32 * s)], fill=_MASK, width=int(7 * s), joint="curve")
    d.line([(32 * s, 66 * s), (64 * s, 66 * s)], fill=_MASK, width=int(7 * s))


def _draw_build(d: ImageDraw.ImageDraw, s: float) -> None:
    d.rounded_rectangle((12 * s, 62 * s, 84 * s, 82 * s), radius=8 * s, outline=_MASK, width=int(7 * s))
    d.line([(48 * s, 14 * s), (48 * s, 54 * s)], fill=_MASK, width=int(7 * s))
    d.line([(32 * s, 40 * s), (48 * s, 56 * s), (64 * s, 40 * s)], fill=_MASK, width=int(7 * s), joint="curve")


_DRAWERS = {
    "game": _draw_folder,
    "compression": _draw_archive,
    "artwork": _draw_art,
    "shortcuts": _draw_shortcuts,
    "build": _draw_build,
}


@lru_cache(maxsize=64)
def draw_step_icon(name: str, color: str, size: int = 24) -> Image.Image:
    """Return an RGBA navigation icon in the requested color."""
    scale = 4
    canvas_size = size * scale
    unit = canvas_size / 96.0
    mask = Image.new("L", (canvas_size, canvas_size), 0)
    _DRAWERS[name](ImageDraw.Draw(mask), unit)
    value = color.lstrip("#")
    rgb = tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    image = Image.new("RGBA", (canvas_size, canvas_size), rgb + (255,))
    image.putalpha(mask)
    return image.resize((size, size), Image.LANCZOS)
