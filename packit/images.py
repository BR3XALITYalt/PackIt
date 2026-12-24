"""Branding artwork: built-in art, custom image fitting, and asset staging."""

from __future__ import annotations

import shutil
import struct
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from .audio import AudioError, convert_to_mp3
from .models import DEFAULT_ACCENT, InstallerConfig

WIZARD_SIZE = (404, 772)   # 164:314 aspect ratio at 2x for sharp high-DPI output
SMALL_SIZE = (256, 256)
ICON_SIZE = (256, 256)
ICON_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
SPEAKER_ICON_SIZE = (64, 64)
SPEAKER_ON_COLOR = (27, 107, 58)
SPEAKER_OFF_COLOR = (179, 38, 30)
SPEAKER_BG = (240, 240, 240)

NAVY = (11, 18, 32)
WHITE = (255, 255, 255)


class AssetError(ValueError):
    """A selected branding or music file could not be used."""


def parse_color(value: str) -> tuple[int, int, int]:
    text = (value or "").strip()
    if not text.startswith("#"):
        text = "#" + text
    if len(text) != 7:
        raise AssetError(f"Invalid brand color: {value!r}")
    try:
        return int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16)
    except ValueError as exc:
        raise AssetError(f"Invalid brand color: {value!r}") from exc


def color_to_hex(color: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*color)


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _luminance(color: tuple[int, int, int]) -> float:
    def channel(value: int) -> float:
        value = value / 255.0
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4

    r, g, b = color
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def _contrast_for(color: tuple[int, int, int]) -> tuple[int, int, int]:
    return (11, 18, 32) if _luminance(color) > 0.45 else WHITE


def _vertical_gradient(size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size, top)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / max(1, height - 1)
        draw.line([(0, y), (width, y)], fill=_mix(top, bottom, t))
    return image


def _draw_cube(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float,
               top: tuple[int, int, int, int], left: tuple[int, int, int, int],
               right: tuple[int, int, int, int]) -> None:
    half = r * 0.86
    top_face = [(cx, cy - r), (cx + half, cy - r * 0.48), (cx, cy), (cx - half, cy - r * 0.48)]
    left_face = [(cx - half, cy - r * 0.48), (cx, cy), (cx, cy + r * 0.92), (cx - half, cy + r * 0.42)]
    right_face = [(cx + half, cy - r * 0.48), (cx, cy), (cx, cy + r * 0.92), (cx + half, cy + r * 0.42)]
    draw.polygon(left_face, fill=left)
    draw.polygon(right_face, fill=right)
    draw.polygon(top_face, fill=top)


def _with_alpha(color: tuple[int, int, int], alpha: int) -> tuple[int, int, int, int]:
    return color[0], color[1], color[2], alpha


def make_default_icon(accent: tuple[int, int, int]) -> Image.Image:
    """Return a rounded-square package icon in the chosen brand color."""
    size = 256
    grad = _vertical_gradient((size, size), _mix(accent, WHITE, 0.12), _mix(accent, NAVY, 0.38)).convert("RGBA")

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([6, 6, size - 6, size - 6], radius=58, fill=255)
    icon = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    icon.paste(grad, (0, 0), mask)

    overlay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    contrast = _contrast_for(_mix(accent, NAVY, 0.2))
    _draw_cube(
        draw, 128, 128, 92,
        _with_alpha(contrast, 245),
        _with_alpha(contrast, 190),
        _with_alpha(contrast, 130),
    )
    # A zipper track, teeth, slider and pull ring give the package a game-archive feel.
    draw.rounded_rectangle([159, 104, 177, 186], radius=5, fill=_with_alpha(NAVY, 205))
    for index in range(7):
        y = 110 + index * 10
        x0 = 156 if index % 2 == 0 else 168
        draw.rounded_rectangle([x0, y, x0 + 12, y + 5], radius=2, fill=_with_alpha(WHITE, 230))
    draw.rounded_rectangle([155, 180, 181, 197], radius=6, fill=_with_alpha(NAVY, 240))
    draw.rounded_rectangle([159, 194, 177, 228], radius=9, fill=_with_alpha(NAVY, 240))
    draw.rounded_rectangle([164, 201, 172, 220], radius=4, fill=(0, 0, 0, 0))
    return Image.alpha_composite(icon, overlay)


def make_default_wizard(accent: tuple[int, int, int]) -> Image.Image:
    """Return the built-in tall side image, colored from the brand color."""
    width, height = WIZARD_SIZE
    top = _mix(accent, NAVY, 0.58)
    bottom = (7, 13, 25)
    base = _vertical_gradient((width, height), top, bottom).convert("RGBA")

    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Soft glow and orbit rings behind the package.
    draw.ellipse([90, 128, 430, 468], fill=_with_alpha(accent, 46))
    for radius, alpha in ((158, 80), (128, 45)):
        draw.ellipse([202 - radius, 292 - radius, 202 + radius, 292 + radius],
                     outline=_with_alpha(accent, alpha), width=2)

    # Small dot grid in the top-left corner.
    for row in range(4):
        for col in range(5):
            x, y = 34 + col * 20, 38 + row * 20
            draw.ellipse([x, y, x + 3, y + 3], fill=_with_alpha(WHITE, 55 - row * 8))

    # Angled light bands.
    draw.polygon([(250, 0), (310, 0), (130, 500), (70, 500)], fill=_with_alpha(WHITE, 10))
    draw.polygon([(322, 0), (344, 0), (164, 500), (142, 500)], fill=_with_alpha(accent, 25))

    # Shadow under the package.
    draw.ellipse([82, 406, 322, 456], fill=(0, 0, 0, 95))

    white = _contrast_for(accent)
    _draw_cube(
        draw, 202, 292, 124,
        _with_alpha(_mix(accent, WHITE, 0.45), 255),
        _with_alpha(accent, 255),
        _with_alpha(_mix(accent, NAVY, 0.42), 255),
    )
    # Highlight edges.
    half = 124 * 0.86
    draw.line([(202 - half, 292 - 124 * 0.48), (202 - half, 292 + 124 * 0.42)],
              fill=_with_alpha(white, 45), width=2)
    draw.line([(202, 292), (202, 292 + 124 * 0.92)], fill=_with_alpha(white, 40), width=2)

    # Archive layers beneath the package.
    layers = [(72, 538, 332 - 20, 228), (84, 572, 332 - 4, 165), (96, 606, 332 + 10, 105)]
    for x1, y1, x2, alpha in layers:
        draw.rounded_rectangle([x1, y1, x2, y1 + 22], radius=11, fill=_with_alpha(accent, alpha))
        draw.rounded_rectangle([x1 + 14, y1 + 7, x1 + 34, y1 + 15], radius=4, fill=_with_alpha(NAVY, 100))
        draw.rounded_rectangle([x2 - 46, y1 + 7, x2 - 16, y1 + 15], radius=4, fill=_with_alpha(WHITE, 70))

    # Footer rule and dots.
    draw.rounded_rectangle([72, 690, 156, 695], radius=2, fill=_with_alpha(accent, 230))
    for i in range(4):
        alpha = 150 - i * 32
        draw.ellipse([72 + i * 20, 716, 80 + i * 20, 724], fill=_with_alpha(WHITE, alpha))

    return Image.alpha_composite(base, overlay).convert("RGB")


def make_speaker_icon(active: bool) -> Image.Image:
    """Return the installer footer music button in the FitGirl style."""
    width, height = SPEAKER_ICON_SIZE
    scale = 4
    image = Image.new("RGB", (width * scale, height * scale), SPEAKER_BG)
    draw = ImageDraw.Draw(image)
    color = SPEAKER_ON_COLOR if active else SPEAKER_OFF_COLOR

    def s(value: float) -> int:
        return round(value * scale)

    stroke = max(1, s(4))
    draw.rounded_rectangle([s(8), s(25), s(21), s(39)], radius=s(3),
                           outline=color, width=stroke)
    cone = [(20, 24), (34, 11), (37, 12), (38, 15), (38, 49), (37, 52), (34, 53), (20, 40)]
    draw.line([(s(x), s(y)) for x, y in cone], fill=color, width=stroke, joint="curve")

    if active:
        for x0, y0, x1, y1 in ((37, 25, 45, 39), (38, 19, 54, 45), (38, 12, 62, 52)):
            draw.arc([s(x0), s(y0), s(x1), s(y1)], start=-52, end=52, fill=color, width=stroke)
    else:
        cross = [((44, 23), (56, 37)), ((56, 23), (44, 37))]
        for (x0, y0), (x1, y1) in cross:
            draw.line([(s(x0), s(y0)), (s(x1), s(y1))], fill=color, width=stroke)
            for x, y in ((x0, y0), (x1, y1)):
                draw.ellipse([s(x) - stroke // 2, s(y) - stroke // 2,
                              s(x) + stroke // 2, s(y) + stroke // 2], fill=color)
    return image.resize(SPEAKER_ICON_SIZE, Image.Resampling.LANCZOS)


def make_default_small(accent: tuple[int, int, int]) -> Image.Image:
    """Return the built-in square header logo as an opaque image."""
    size = 256
    base = _vertical_gradient((size, size), _mix(accent, NAVY, 0.42), (8, 15, 28)).convert("RGBA")
    overlay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.ellipse([40, 38, 216, 214], fill=_with_alpha(accent, 50))
    _draw_cube(
        draw, 128, 128, 82,
        _with_alpha(_mix(accent, WHITE, 0.35), 255),
        _with_alpha(accent, 255),
        _with_alpha(_mix(accent, NAVY, 0.35), 255),
    )
    draw.rounded_rectangle([146, 102, 166, 124], radius=5, fill=(11, 18, 32, 210))
    return Image.alpha_composite(base, overlay).convert("RGB")


_RT_ICON = 3
_RT_GROUP_ICON = 14


def _u16(data: bytes, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


def _u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def _read_exe_icon_data(data: bytes) -> bytes:
    """Return ICO bytes for the largest and deepest icon resource in a Windows .exe."""
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise ValueError("Not a Windows .exe file.")
    pe_offset = _u32(data, 0x3C)
    if pe_offset + 24 > len(data) or data[pe_offset:pe_offset + 4] != b"PE\0\0":
        raise ValueError("Not a Windows .exe file.")
    coff = pe_offset + 4
    section_count = _u16(data, coff + 2)
    optional_size = _u16(data, coff + 16)
    optional = coff + 20
    magic = _u16(data, optional)
    if magic == 0x10B:
        directory_offset = optional + 96
        count_offset = optional + 92
    elif magic == 0x20B:
        directory_offset = optional + 112
        count_offset = optional + 108
    else:
        raise ValueError("Unsupported .exe format.")
    if _u32(data, count_offset) < 3:
        raise ValueError("The .exe has no icon.")
    resource_rva = _u32(data, directory_offset + 16)
    resource_size = _u32(data, directory_offset + 20)
    if not resource_rva or not resource_size:
        raise ValueError("The .exe has no icon.")

    sections: list[tuple[int, int, int]] = []
    table = optional + optional_size
    for index in range(section_count):
        entry = table + index * 40
        virtual_size = _u32(data, entry + 8)
        virtual_address = _u32(data, entry + 12)
        raw_size = _u32(data, entry + 16)
        raw_pointer = _u32(data, entry + 20)
        sections.append((virtual_address, max(virtual_size, raw_size), raw_pointer))

    def rva_to_offset(rva: int) -> int:
        for virtual_address, size, raw_pointer in sections:
            if virtual_address <= rva < virtual_address + size:
                return raw_pointer + (rva - virtual_address)
        raise ValueError("The .exe resource table is damaged.")

    root = rva_to_offset(resource_rva)

    def collect(offset: int, depth: int, path: list[int]) -> list[tuple[list[int], bytes]]:
        pos = root + offset
        named = _u16(data, pos + 12)
        numbered = _u16(data, pos + 14)
        items: list[tuple[list[int], bytes]] = []
        for index in range(named + numbered):
            item = pos + 16 + index * 8
            name = _u32(data, item) & 0x7FFFFFFF
            target = _u32(data, item + 4)
            if target & 0x80000000:
                if depth < 4:
                    items.extend(collect(target & 0x7FFFFFFF, depth + 1, path + [name]))
            else:
                entry_pos = root + target
                start = rva_to_offset(_u32(data, entry_pos))
                size = _u32(data, entry_pos + 4)
                items.append((path + [name], data[start:start + size]))
        return items

    try:
        resources = collect(0, 0, [])
    except (struct.error, ValueError):
        raise ValueError("The .exe resource table is damaged.") from None

    icons: dict[int, bytes] = {}
    groups: list[bytes] = []
    for path, blob in resources:
        if len(path) < 2:
            continue
        if path[0] == _RT_ICON:
            icons.setdefault(path[1], blob)
        elif path[0] == _RT_GROUP_ICON:
            groups.append(blob)

    best: tuple[tuple[int, int, int], int, int, int, int, int, bytes] | None = None
    for group in groups:
        if len(group) < 6 or _u16(group, 2) != 1:
            continue
        count = _u16(group, 4)
        for index in range(count):
            pos = 6 + index * 14
            if pos + 14 > len(group):
                break
            width = group[pos] or 256
            height = group[pos + 1] or 256
            color_count = group[pos + 2]
            planes = _u16(group, pos + 4)
            bit_count = _u16(group, pos + 6)
            size = _u32(group, pos + 8)
            blob = icons.get(_u16(group, pos + 12))
            if blob is None:
                continue
            key = (width * height, bit_count, size)
            if best is None or key > best[0]:
                best = (key, group[pos], group[pos + 1], color_count, planes, bit_count, blob)
    if best is None:
        raise ValueError("The .exe has no icon.")
    _, width_byte, height_byte, color_count, planes, bit_count, blob = best
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack(
        "<BBBBHHII", width_byte, height_byte, color_count, 0, planes, bit_count, len(blob), 6 + 16
    )
    return header + entry + blob


def _frame_from_source(source: Image.Image) -> Image.Image:
    frame = ImageOps.exif_transpose(source.copy())
    if frame.mode in ("RGBA", "LA") or (frame.mode == "P" and "transparency" in frame.info):
        return frame.convert("RGBA")
    return frame.convert("RGB")


def _open_exe_icon(path: Path) -> Image.Image:
    try:
        ico = _read_exe_icon_data(path.read_bytes())
        with Image.open(BytesIO(ico)) as source:
            source.load()
            return _frame_from_source(source)
    except Exception as exc:
        raise AssetError(f"Could not read an icon from {path.name} ({exc})") from exc


def _open_image(path: Path) -> Image.Image:
    if path.suffix.lower() == ".exe":
        return _open_exe_icon(path)
    try:
        with Image.open(path) as source:
            if getattr(source, "format", "") == "ICO":
                try:
                    source.size = max(source.ico.sizes())
                except Exception:
                    pass
            source.seek(0)
            return _frame_from_source(source)
    except Exception as exc:
        raise AssetError(f"Could not read image: {path.name} ({exc})") from exc


def _flatten(image: Image.Image, background: tuple[int, int, int]) -> Image.Image:
    if image.mode == "RGBA":
        canvas = Image.new("RGB", image.size, background)
        canvas.paste(image, (0, 0), image.getchannel("A"))
        return canvas
    return image.convert("RGB")


def _contain(image: Image.Image, size: tuple[int, int], background: tuple[int, int, int]) -> Image.Image:
    flat = _flatten(image, background)
    fitted = ImageOps.contain(flat, size, method=Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", size, background)
    canvas.paste(fitted, ((size[0] - fitted.width) // 2, (size[1] - fitted.height) // 2))
    return canvas


def _fit_icon(image: Image.Image, accent: tuple[int, int, int]) -> Image.Image:
    flat = _flatten(image, accent)
    square = ImageOps.fit(flat, ICON_SIZE, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    return square.convert("RGBA")


def _wizard_from_file(path: Path, accent: tuple[int, int, int]) -> Image.Image:
    return _contain(_open_image(path), WIZARD_SIZE, accent)


def _small_from_file(path: Path, accent: tuple[int, int, int]) -> Image.Image:
    return _contain(_open_image(path), SMALL_SIZE, accent)


def _icon_from_file(path: Path, accent: tuple[int, int, int]) -> Image.Image:
    return _fit_icon(_open_image(path), accent)


@dataclass
class BrandingPreview:
    accent: tuple[int, int, int]
    wizard: Image.Image
    small: Image.Image
    icon: Image.Image


@dataclass(frozen=True)
class BrandingAssets:
    accent_hex: str
    icon_rel: str
    wizard_rel: str
    small_rel: str
    music_rel: str | None = None
    music_ext: str = ""
    speaker_on_rel: str | None = None
    speaker_off_rel: str | None = None
    license_rel: str | None = None


def load_preview(config: InstallerConfig) -> BrandingPreview:
    """Load or generate the artwork that the GUI preview and builder use."""
    try:
        accent = parse_color(config.brand_color)
    except AssetError:
        accent = parse_color(DEFAULT_ACCENT)

    if config.wizard_image:
        wizard = _wizard_from_file(Path(config.wizard_image).expanduser(), accent)
    else:
        wizard = make_default_wizard(accent)

    if config.small_image:
        small = _small_from_file(Path(config.small_image).expanduser(), accent)
    else:
        small = make_default_small(accent)

    if config.icon_file:
        icon = _icon_from_file(Path(config.icon_file).expanduser(), accent)
    else:
        icon = make_default_icon(accent)
    return BrandingPreview(accent=accent, wizard=wizard, small=small, icon=icon)


def _prepare_music(source: Path, dest_dir: Path, level: int) -> tuple[str, str]:
    name = "music.mp3"
    target = dest_dir / name
    try:
        convert_to_mp3(source, target, level=level)
    except AudioError as exc:
        raise AssetError(str(exc)) from exc
    return name, ".mp3"


def _copy_license(source: Path, dest_dir: Path) -> str:
    ext = source.suffix.lower()
    if ext not in {".txt", ".rtf"}:
        raise AssetError("License file must be a .txt or .rtf file.")
    name = f"license{ext}"
    try:
        shutil.copyfile(source, dest_dir / name)
    except OSError as exc:
        raise AssetError(f"Could not copy the license file: {exc}") from exc
    return name


def prepare_branding(config: InstallerConfig, stage_dir: Path) -> BrandingAssets:
    """Create all branding files in stage_dir/assets and return relative names."""
    assets = stage_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    preview = load_preview(config)

    if config.icon_file and Path(config.icon_file).expanduser().suffix.lower() == ".ico":
        try:
            shutil.copyfile(Path(config.icon_file).expanduser(), assets / "icon.ico")
        except OSError as exc:
            raise AssetError(f"Could not copy the icon file: {exc}") from exc
    else:
        try:
            preview.icon.save(assets / "icon.ico", format="ICO", sizes=ICON_SIZES)
        except OSError as exc:
            raise AssetError(f"Could not create the installer icon: {exc}") from exc

    try:
        # 24-bit BMP works in every Inno Setup 6.x release (PNG wizard art is 6.5.2+ only).
        preview.wizard.convert("RGB").save(assets / "wizard.bmp", format="BMP")
        preview.small.convert("RGB").save(assets / "small.bmp", format="BMP")
    except OSError as exc:
        raise AssetError(f"Could not save the wizard artwork: {exc}") from exc

    music_name = None
    music_ext = ""
    speaker_on_rel = None
    speaker_off_rel = None
    if config.music_file:
        music_name, music_ext = _prepare_music(
            Path(config.music_file).expanduser(), assets, config.music_v_level
        )
        try:
            make_speaker_icon(True).save(assets / "speaker_on.bmp", format="BMP")
            make_speaker_icon(False).save(assets / "speaker_off.bmp", format="BMP")
        except OSError as exc:
            raise AssetError(f"Could not save the music button artwork: {exc}") from exc
        speaker_on_rel = r"assets\speaker_on.bmp"
        speaker_off_rel = r"assets\speaker_off.bmp"

    license_name = None
    if config.license_file:
        license_name = _copy_license(Path(config.license_file).expanduser(), assets)

    return BrandingAssets(
        accent_hex=color_to_hex(preview.accent),
        icon_rel="assets\\icon.ico",
        wizard_rel="assets\\wizard.bmp",
        small_rel="assets\\small.bmp",
        music_rel=f"assets\\{music_name}" if music_name else None,
        music_ext=music_ext,
        speaker_on_rel=speaker_on_rel,
        speaker_off_rel=speaker_off_rel,
        license_rel=f"assets\\{license_name}" if license_name else None,
    )


def check_image_file(path: str | Path) -> None:
    """Raise AssetError when an image cannot be opened. Used by the GUI."""
    _open_image(Path(path).expanduser())
