"""Material Design 3 tokens for the PackIt wizard.

Light scheme seeded from PackIt teal. Roles follow the M3 color system so
widgets ask for meaning (primary, surface container, outline) instead of
hard-coded hex values.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ColorScheme:
    primary: str = "#006A60"
    on_primary: str = "#FFFFFF"
    primary_container: str = "#9CF2E3"
    on_primary_container: str = "#00201C"
    secondary: str = "#4A635F"
    on_secondary: str = "#FFFFFF"
    secondary_container: str = "#CCE8E2"
    on_secondary_container: str = "#05201C"
    tertiary: str = "#456179"
    on_tertiary: str = "#FFFFFF"
    tertiary_container: str = "#CCE5FF"
    on_tertiary_container: str = "#001D33"
    error: str = "#BA1A1A"
    on_error: str = "#FFFFFF"
    error_container: str = "#FFDAD6"
    on_error_container: str = "#410002"
    warning: str = "#7A5900"
    on_warning: str = "#FFFFFF"
    warning_container: str = "#FFDEA6"
    on_warning_container: str = "#261A00"
    background: str = "#F5FAF8"
    on_background: str = "#171D1B"
    surface: str = "#F5FAF8"
    on_surface: str = "#171D1B"
    surface_variant: str = "#DAE5E1"
    on_surface_variant: str = "#3F4946"
    surface_container_lowest: str = "#FFFFFF"
    surface_container_low: str = "#EFF5F2"
    surface_container: str = "#E9EFEC"
    surface_container_high: str = "#E3EAE7"
    surface_container_highest: str = "#DDE4E1"
    outline: str = "#6F7976"
    outline_variant: str = "#BEC9C5"
    inverse_surface: str = "#2C3231"
    inverse_on_surface: str = "#ECF2EF"
    inverse_primary: str = "#80D5C7"
    scrim: str = "#000000"


COLORS = ColorScheme()

# M3 shape scale, in pixels.
RADIUS = {
    "xs": 4,
    "sm": 8,
    "md": 12,
    "lg": 16,
    "xl": 28,
}

# 4dp spacing grid.
SPACE = {
    "xs": 4,
    "sm": 8,
    "md": 12,
    "lg": 16,
    "xl": 24,
    "xxl": 32,
}

# Type roles as (point size, weight). The app resolves the family at runtime.
TYPE_SCALE: dict[str, tuple[int, str]] = {
    "headline": (20, "bold"),
    "title_large": (14, "bold"),
    "title_medium": (11, "bold"),
    "title_small": (10, "bold"),
    "body_large": (10, "normal"),
    "body_medium": (10, "normal"),
    "body_small": (9, "normal"),
    "label_large": (10, "bold"),
    "label_medium": (9, "normal"),
    "label_small": (8, "normal"),
}


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    color = value.strip().lstrip("#")
    if len(color) == 3:
        color = "".join(ch * 2 for ch in color)
    if len(color) != 6:
        raise ValueError(f"Expected a 6-digit hex color, got {value!r}")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{max(0, min(255, round(channel))):02X}" for channel in rgb)


def blend(base: str, overlay: str, weight: float) -> str:
    """Mix overlay into base. weight 0.08 is a standard M3 state layer."""
    weight = max(0.0, min(1.0, weight))
    base_rgb = _hex_to_rgb(base)
    overlay_rgb = _hex_to_rgb(overlay)
    return _rgb_to_hex(tuple(b + (o - b) * weight for b, o in zip(base_rgb, overlay_rgb)))


def _linear_channel(channel: int) -> float:
    value = channel / 255.0
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def relative_luminance(color: str) -> float:
    r, g, b = (_linear_channel(channel) for channel in _hex_to_rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(foreground: str, background: str) -> float:
    lighter = max(relative_luminance(foreground), relative_luminance(background))
    darker = min(relative_luminance(foreground), relative_luminance(background))
    return (lighter + 0.05) / (darker + 0.05)
