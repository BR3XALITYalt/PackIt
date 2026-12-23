"""Geometry checks for custom widgets."""

from __future__ import annotations

from packit.widgets import text_field_geometry


def test_text_field_geometry_matches_default_layout():
    standard = text_field_geometry(16, 14, 15)
    assert standard == {
        "height": 52,
        "label_y": 7,
        "label_x": 16,
        "pad_x": 12,
        "entry_y": 26,
        "entry_h": 24,
        "radius": 8,
        "helper_gap": 4,
        "underline_width": 1,
        "focus_width": 2,
        "insert_width": 2,
    }
    dense = text_field_geometry(16, 14, 15, dense=True)
    assert dense["height"] == 48
    assert dense["label_y"] == 5
    assert dense["entry_y"] == 22
    assert dense["entry_h"] == 24
    assert dense["pad_x"] == 12
    assert dense["label_x"] == 16


def test_text_field_geometry_scales_from_font_metrics():
    samples = [
        (16, 14, 15),  # 100 percent
        (23, 19, 21),  # about 150 percent
        (31, 25, 28),  # about 200 percent
    ]
    standard = [text_field_geometry(*sample) for sample in samples]
    dense = [text_field_geometry(*sample, dense=True) for sample in samples]

    for previous, current in zip(standard, standard[1:]):
        for key in ("height", "label_y", "label_x", "pad_x", "entry_y", "entry_h",
                    "radius", "helper_gap", "underline_width", "focus_width"):
            assert current[key] >= previous[key], key
        assert current["height"] > previous["height"]

    for geometry, (entry_ls, label_ls, _helper_ls) in zip(standard, samples):
        assert geometry["entry_h"] >= entry_ls
        assert geometry["entry_y"] >= geometry["label_y"] + label_ls
        assert geometry["height"] >= geometry["entry_y"] + geometry["entry_h"] + 2
        assert geometry["height"] - (geometry["entry_y"] + geometry["entry_h"]) >= 2
        assert geometry["helper_gap"] >= 2

    for compact, (entry_ls, label_ls, _helper_ls) in zip(dense, samples):
        assert compact["height"] < text_field_geometry(entry_ls, label_ls, _helper_ls)["height"]
        assert compact["entry_h"] >= entry_ls
        assert compact["entry_y"] >= compact["label_y"] + label_ls
