"""Token and contrast checks for the Material Design 3 theme."""

from __future__ import annotations

import pytest

from packit.theme import COLORS, SPACE, TYPE_SCALE, blend, contrast_ratio


TEXT_PAIRS = [
    ("on_primary", "primary"),
    ("primary", "surface"),
    ("primary", "surface_container_low"),
    ("primary", "secondary_container"),
    ("primary", "primary_container"),
    ("on_surface", "surface"),
    ("on_surface", "surface_container_low"),
    ("on_surface", "surface_container_lowest"),
    ("on_surface_variant", "surface"),
    ("on_surface_variant", "surface_container_low"),
    ("on_surface_variant", "surface_container_lowest"),
    ("on_secondary_container", "secondary_container"),
    ("on_primary_container", "primary_container"),
    ("on_error_container", "error_container"),
    ("error", "surface"),
    ("error", "surface_container_low"),
    ("warning", "surface_container_lowest"),
]


@pytest.mark.parametrize(("fg", "bg"), TEXT_PAIRS)
def test_text_tokens_meet_wcag_aa(fg, bg):
    ratio = contrast_ratio(getattr(COLORS, fg), getattr(COLORS, bg))
    assert ratio >= 4.5, f"{fg} on {bg} has contrast {ratio:.2f}"


def test_outline_meets_non_text_contrast():
    for background in ("surface", "surface_container_low", "surface_container_lowest"):
        ratio = contrast_ratio(COLORS.outline, getattr(COLORS, background))
        assert ratio >= 3.0, f"outline on {background} has contrast {ratio:.2f}"


def test_state_layer_blend_moves_toward_overlay():
    mixed = blend("#000000", "#FFFFFF", 0.08)
    assert mixed == "#141414"
    assert blend(COLORS.primary, COLORS.on_primary, 0.0) == COLORS.primary
    assert blend(COLORS.primary, COLORS.on_primary, 1.0) == COLORS.on_primary


def test_spacing_and_type_scales_are_ordered():
    assert SPACE["xs"] < SPACE["sm"] < SPACE["md"] < SPACE["lg"] < SPACE["xl"] < SPACE["xxl"]
    assert TYPE_SCALE["headline"][0] > TYPE_SCALE["title_large"][0] > TYPE_SCALE["title_medium"][0]
    assert TYPE_SCALE["body_medium"][0] >= TYPE_SCALE["body_small"][0] >= 9
    assert TYPE_SCALE["label_small"][0] >= 8
