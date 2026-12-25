"""Tests for the shared drawing helpers and their deprecated names."""

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest

from moordiag.array_drawing import draw_array_mooring_line
from moordiag.drawing import draw_mooring_line, label_and_serial
from moordiag.page_generator import add_mooring_backbone_line, generate_single_page


def _layout() -> dict[str, Any]:
    """Two stacked elements: an anchor at y=1 and a float at y=5, each 1 in tall."""
    return {
        "center_x": 3.0,
        "elements": [
            {
                "element": {"hardware_type": "anchor_weight"},
                "x": 3.0,
                "y": 1.0,
                "height_inches": 1.0,
            },
            {
                "element": {"hardware_type": "float"},
                "x": 3.0,
                "y": 5.0,
                "height_inches": 1.0,
            },
        ],
    }


@pytest.mark.parametrize(
    ("start", "expected_y"),
    [("top", [1.5, 4.5]), ("center", [1.0, 4.5]), ("below", [0.2, 4.5])],
)
def test_draw_mooring_line_start(start: str, expected_y: list[float]) -> None:
    """The line ends at the bottom of the top element and starts where asked."""
    fig, ax = plt.subplots()
    draw_mooring_line(ax, _layout(), start=start)
    (line,) = ax.lines
    plt.close(fig)
    assert list(line.get_ydata()) == pytest.approx(expected_y)


@pytest.mark.parametrize(
    ("old", "kwargs"),
    [
        (draw_array_mooring_line, {}),
        (add_mooring_backbone_line, {"start": "center", "alpha": 0.7}),
    ],
)
def test_deprecated_line_functions_match(old, kwargs: dict[str, Any]) -> None:
    """The deprecated names warn and draw the same line as ``draw_mooring_line``."""
    fig, (ax_old, ax_new) = plt.subplots(1, 2)
    with pytest.warns(DeprecationWarning, match="removed in 0.4.0"):
        old(ax_old, _layout())
    draw_mooring_line(ax_new, _layout(), **kwargs)
    old_line, new_line = ax_old.lines[0], ax_new.lines[0]
    plt.close(fig)
    assert list(old_line.get_ydata()) == list(new_line.get_ydata())
    assert old_line.get_alpha() == new_line.get_alpha()


@pytest.mark.parametrize(
    ("element", "expected"),
    [
        ({"label": "MicroCAT", "serial": 26202}, ("MicroCAT", "26202")),
        ({"label": "Release", "serial": "0000"}, ("Release", "_______")),
        ({"label": "Float"}, ("Float", "")),
        ({"label": "rope", "hardware_type": "rope", "length": 10}, ("rope (10m)", "")),
    ],
)
def test_label_and_serial(element: dict[str, Any], expected: tuple[str, str]) -> None:
    """Serials print as given, a blank ``0000`` as a line, and ropes show their length."""
    assert label_and_serial(element) == expected


def test_label_and_serial_with_sample_interval() -> None:
    """The sample interval follows the serial number when asked for."""
    element = {"label": "MicroCAT", "serial": 26202, "sample_interval_seconds": 600}
    assert label_and_serial(element, show_sample_interval=True) == (
        "MicroCAT",
        "26202 (600)",
    )


def test_array_labels_keep_ropes_plain() -> None:
    """Array labels leave out the rope length and sit at the rope's middle."""
    from moordiag.array_drawing import add_array_element_labels

    layout = {
        "center_x": 1.0,
        "elements": [
            {
                "element": {"label": "Dyneema", "hardware_type": "rope", "length": 500},
                "x": 1.0,
                "y": 5.0,
                "height_inches": 2.0,
            }
        ],
    }
    fig, ax = plt.subplots()
    add_array_element_labels(ax, layout)
    (text,) = ax.texts
    plt.close(fig)
    assert text.get_text() == "Dyneema"
    assert text.get_position()[1] == pytest.approx(5.0)


def _float_only_layout() -> dict[str, Any]:
    """The two-element layout with the anchor replaced by a second float."""
    layout = _layout()
    layout["elements"][0]["element"] = {"hardware_type": "float"}
    return layout


@pytest.mark.parametrize(
    ("layout", "legacy", "expected_y"),
    [
        (_layout(), {"is_anchor_column": True, "config": {}}, [1.5, 4.5]),
        (
            _layout(),
            {"is_anchor_column": True, "config": {"HARDWARE_MODE": True}},
            None,
        ),
        (_float_only_layout(), {"is_topmost_column": True}, [0.2, 4.5]),
    ],
)
def test_draw_mooring_line_old_arguments(
    layout: dict[str, Any], legacy: dict[str, Any], expected_y: list[float] | None
) -> None:
    """The pre-0.2.0 arguments warn and draw the line the one-column page drew."""
    fig, ax = plt.subplots()
    with pytest.warns(DeprecationWarning, match="removed in 0.4.0") as record:
        draw_mooring_line(ax, layout, **legacy)
    plt.close(fig)
    assert "differs" not in str(record[0].message)
    if expected_y is None:
        assert len(ax.lines) == 0
    else:
        (line,) = ax.lines
        assert list(line.get_ydata()) == pytest.approx(expected_y)


def test_generate_single_page_old_arguments(tmp_path: Path) -> None:
    """The pre-0.2.0 call warns and writes the same PNG as the new call."""
    elements = _float_only_layout()["elements"]
    config = {"name": "old", "HARDWARE_MODE": True}
    old_dir, new_dir = tmp_path / "old", tmp_path / "new"
    old_dir.mkdir()
    new_dir.mkdir()
    page_data = {"left": elements, "right": [], "has_anchor": False}
    with pytest.warns(DeprecationWarning, match="removed in 0.4.0"):
        old_png = generate_single_page(
            page_data, config, {}, 1, 1, str(old_dir), 100, skip_metadata=True
        )
    new_png = generate_single_page(
        {"elements": elements}, config, {}, str(new_dir), 100
    )
    assert np.array_equal(plt.imread(old_png), plt.imread(new_png))
