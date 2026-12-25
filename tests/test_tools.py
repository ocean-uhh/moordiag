import logging

import pytest

from moordiag.tools import (
    calculate_element_spacing,
    calculate_layout_positions,
    calculate_missing_depth_or_hab,
    expand_repeats,
    expand_repeats_hardware,
    get_deploy_status,
    resolve_position,
    sort_elements_by_depth,
    validate_array_config,
    validate_mooring_config,
)

# ---------------------------------------------------------------------------
# calculate_missing_depth_or_hab (pre-existing)
# ---------------------------------------------------------------------------


def test_hab_given_calculates_depth():
    element = {"hab": 500, "position": "1"}
    result = calculate_missing_depth_or_hab(element, waterdepth=700)
    assert result["depth"] == -200


def test_depth_given_calculates_hab():
    element = {"depth": -200, "position": "1"}
    result = calculate_missing_depth_or_hab(element, waterdepth=700)
    assert result["hab"] == 500


def test_hab_takes_priority_over_depth():
    element = {"hab": 400, "depth": -999, "position": "1"}
    result = calculate_missing_depth_or_hab(element, waterdepth=700)
    assert result["depth"] == -300


# ---------------------------------------------------------------------------
# sort_elements_by_depth (pre-existing)
# ---------------------------------------------------------------------------


def test_sort_by_depth_shallow_first():
    elements = [
        {"depth": -500, "position": "3"},
        {"depth": -100, "position": "1"},
        {"depth": -300, "position": "2"},
    ]
    sorted_elems = sort_elements_by_depth(elements)
    depths = [e["depth"] for e in sorted_elems]
    assert depths == [-100, -300, -500]


def test_sort_by_hab_low_to_high():
    elements = [
        {"hab": 400, "depth": -100, "position": "1"},
        {"hab": 100, "depth": -400, "position": "2"},
        {"hab": 200, "depth": -300, "position": "3"},
    ]
    sorted_elems = sort_elements_by_depth(elements, use_hab=True)
    habs = [e["hab"] for e in sorted_elems]
    assert habs == [100, 200, 400]


# ---------------------------------------------------------------------------
# validate_mooring_config — new tests
# ---------------------------------------------------------------------------


def test_validate_mooring_config_missing_name():
    config = {"waterdepth": 500}
    with pytest.raises(ValueError, match="name"):
        validate_mooring_config(config)


def test_validate_mooring_config_missing_waterdepth():
    config = {"name": "TestMooring"}
    with pytest.raises(ValueError, match="waterdepth"):
        validate_mooring_config(config)


def test_validate_mooring_config_negative_waterdepth():
    config = {"name": "TestMooring", "waterdepth": -100}
    with pytest.raises(ValueError, match="waterdepth"):
        validate_mooring_config(config)


def test_validate_mooring_config_valid_passes():
    config = {"name": "TestMooring", "waterdepth": 500, "inline": []}
    validate_mooring_config(config)  # no exception expected


def test_validate_mooring_config_warns_hab_out_of_range(caplog):
    config = {
        "name": "TestMooring",
        "waterdepth": 500,
        "inline": [{"hab": 600, "label": "TooHigh", "position": "1"}],
    }
    with caplog.at_level(logging.WARNING, logger="mooring_diagram.tools"):
        validate_mooring_config(config)
    # caplog.messages is a pytest shortcut: list of getMessage() strings
    assert any("hab" in m.lower() for m in caplog.messages)


def test_validate_mooring_config_non_numeric_hab(caplog):
    config = {
        "name": "TestMooring",
        "waterdepth": 500,
        "inline": [{"hab": "bad_value", "label": "BadHab", "position": "1"}],
    }
    with caplog.at_level(logging.WARNING, logger="mooring_diagram.tools"):
        validate_mooring_config(config)
    assert any("non-numeric" in m.lower() for m in caplog.messages)


# ---------------------------------------------------------------------------
# validate_array_config — new tests
# ---------------------------------------------------------------------------


def test_validate_array_config_missing_name(caplog):
    config = {"moorings": [{"mooring": "A", "config": "a.yaml", "position": "1"}]}
    with caplog.at_level(logging.WARNING, logger="mooring_diagram.tools"):
        validate_array_config(config)
    assert any("name" in m.lower() for m in caplog.messages)


def test_validate_array_config_null_moorings(caplog):
    config = {"name": "TestArray", "moorings": None}
    with caplog.at_level(logging.WARNING, logger="mooring_diagram.tools"):
        validate_array_config(config)
    assert any("moorings" in m.lower() for m in caplog.messages)


def test_validate_array_config_mooring_missing_config_key(caplog):
    config = {
        "name": "TestArray",
        "moorings": [{"mooring": "A", "position": "1"}],  # no "config" key
    }
    with caplog.at_level(logging.WARNING, logger="mooring_diagram.tools"):
        validate_array_config(config)
    assert any("config" in m.lower() for m in caplog.messages)


# ---------------------------------------------------------------------------
# calculate_layout_positions — ordering test
# ---------------------------------------------------------------------------

_LAYOUT_CONFIG = {
    "SCALE_FACTOR": 0.008,
    "IMAGE_DPI": 3.0,
    "SPACING_PX": 200,
    "CLOSE_SPACING_PX": 100,
    "REPEAT_SPACING_PX": 50,
    "CLOSE_THRESHOLD_M": 5,
    "USE_HAB": True,
}

_LAYOUT_IMAGE_METADATA = {
    "top_float.png": {"width": 100, "height": 100},
    "anchor_wheel.png": {"width": 100, "height": 100},
}


def test_calculate_layout_positions_ordering():
    """Element with higher HAB should have a higher y position than anchor."""
    elements = [
        {
            "hab": 500,
            "depth": -200,
            "position": "1",
            "image": "top_float.png",
            "label": "Float",
        },
        {
            "hab": 0,
            "depth": -700,
            "position": "2",
            "image": "anchor_wheel.png",
            "label": "Anchor",
        },
    ]
    positions = calculate_layout_positions(
        elements, _LAYOUT_IMAGE_METADATA, _LAYOUT_CONFIG
    )
    float_pos = next(p for p in positions if p["element"]["label"] == "Float")
    anchor_pos = next(p for p in positions if p["element"]["label"] == "Anchor")
    assert float_pos["y"] > anchor_pos["y"]


# ---------------------------------------------------------------------------
# get_deploy_status
# ---------------------------------------------------------------------------


def _cfg(status=None, seabed_latitude=None):
    c = {"name": "x", "waterdepth": 100}
    if status is not None:
        c["status"] = status
    if seabed_latitude is not None:
        c["seabed_latitude"] = seabed_latitude
    return c


def test_get_deploy_status_deployed():
    assert get_deploy_status(_cfg(status="deployed")) == "as deployed"


def test_get_deploy_status_planned():
    assert get_deploy_status(_cfg(status="planned")) == "as planned"


def test_get_deploy_status_recovered():
    assert get_deploy_status(_cfg(status="recovered")) == "as recovered"


def test_get_deploy_status_custom_value():
    assert get_deploy_status(_cfg(status="in_transit")) == "as in_transit"


def test_get_deploy_status_fallback_seabed_latitude():
    """No status field but seabed_latitude present → backwards-compat 'as deployed'."""
    assert get_deploy_status(_cfg(seabed_latitude="65 35.679 N")) == "as deployed"


def test_get_deploy_status_fallback_no_status_no_seabed():
    assert get_deploy_status(_cfg()) == "as planned"


def test_validate_mooring_config_warns_unknown_status(caplog):
    config = {"name": "TestMooring", "waterdepth": 500, "status": "lost_at_sea"}
    with caplog.at_level(logging.WARNING, logger="mooring_diagram.tools"):
        validate_mooring_config(config)
    assert any("unrecognised status" in m.lower() for m in caplog.messages)


def test_validate_mooring_config_known_status_no_warning(caplog):
    config = {"name": "TestMooring", "waterdepth": 500, "status": "deployed"}
    with caplog.at_level(logging.WARNING, logger="mooring_diagram.tools"):
        validate_mooring_config(config)
    assert not any("status" in m.lower() for m in caplog.messages)


def test_validate_clamp_without_hab_or_depth_raises():
    """A clamp with ``hab: null`` and no depth gives a config error naming it."""
    config = {
        "name": "ds2_28_2026",
        "waterdepth": 577,
        "clamp": [{"label": "MicroCAT", "hab": None, "repeat": 3}],
    }
    with pytest.raises(ValueError, match="MicroCAT"):
        validate_mooring_config(config)
    config["clamp"] = [{"clamp_id": "5", "hab": None, "depth": 555}]
    with pytest.raises(ValueError, match="'5'"):
        validate_mooring_config(config)
    config["clamp"] = [{"clamp_id": "6"}]
    with pytest.raises(ValueError, match="'6'"):
        validate_mooring_config(config)


def test_element_height_above_bottom_prefers_hab_bottom() -> None:
    """Inline elements use ``hab_bottom``, clamped instruments ``hab``."""
    from moordiag.drawing import element_height_above_bottom

    assert element_height_above_bottom({"hab_bottom": 12.5, "hab": 3}) == 12.5
    assert element_height_above_bottom({"hab": 3}) == 3.0
    assert element_height_above_bottom({"label": "x"}) is None


def test_depth_labels_from_heights_above_bottom() -> None:
    """With ``USE_DEPTH``, labels are the water depth less the height above bottom."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from moordiag.drawing import add_depth_labels

    layout = {
        "elements": [
            {
                "element": {"hardware_type": "release", "hab_bottom": 6.0},
                "x": 1.0,
                "y": 1.0,
                "height_inches": 0.2,
            },
            {
                "element": {"category": "clamp", "hab": 100.0},
                "x": 1.0,
                "y": 2.0,
                "height_inches": 0.2,
            },
            {
                "element": {"category": "clamp", "depth": -42.0},
                "x": 1.0,
                "y": 4.0,
                "height_inches": 0.2,
            },
            {
                "element": {"hardware_type": "float", "hab_bottom": 500.0},
                "x": 1.0,
                "y": 3.0,
                "height_inches": 0.2,
            },
        ]
    }
    config = {"USE_DEPTH": True, "WATERDEPTH": 685, "HARDWARE_MODE": True}
    fig, ax = plt.subplots()
    add_depth_labels(ax, layout, use_hab=False, config=config)
    labels = {t.get_text().replace(" ", "") for t in ax.texts}
    plt.close(fig)
    assert labels == {"-679m", "-585m", "-42m", "-185m"}


def test_split_rope_manually_scales_without_instruments() -> None:
    """Segments keep the rope's length whether or not instruments are clamped on it."""
    from moordiag.hardware import split_rope_manually

    rope = {"position": "3", "length": 100, "hardware_type": "rope", "calc_hab": 0}
    segments = split_rope_manually(rope, [], [30, 30], start_position=3)
    assert sum(seg["length"] for seg in segments) == pytest.approx(100)


def test_split_rope_manually_without_length_keeps_split_lengths() -> None:
    """A rope with no length keeps the split lengths as given."""
    from moordiag.hardware import split_rope_manually

    rope = {"position": "3", "hardware_type": "rope", "calc_hab": 0}
    segments = split_rope_manually(rope, [], [200, 300], start_position=3)
    assert [seg["length"] for seg in segments] == [200, 300]


# ---------------------------------------------------------------------------
# expand_repeats and resolve_position
# ---------------------------------------------------------------------------


def test_expand_repeats_tags_copies() -> None:
    """Copies of a repeat keep their ``hab`` and share one ``original_element_id``."""
    expanded = expand_repeats([{"hab": 20.0, "repeat": 3}, {"hab": 5.0}])
    assert [ee["hab"] for ee in expanded] == [20.0, 20.0, 20.0, 5.0]
    assert [ee["original_element_id"] for ee in expanded] == [0, 0, 0, 1]
    assert [ee.get("repeat_index") for ee in expanded] == [0, 1, 2, None]


def test_expand_repeats_hardware_is_deprecated() -> None:
    """The old hardware name warns and matches ``expand_repeats``."""
    elements = [{"hab": 20.0, "repeat": 2}, {"label": "anchor"}]
    with pytest.warns(DeprecationWarning, match="removed in 0.4.0"):
        old = expand_repeats_hardware(elements)
    assert old == expand_repeats(elements)
    assert [ee.get("hab") for ee in old] == [20.0, 20.0, None]


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        (
            {
                "seabed_latitude": 65.1,
                "deployment_latitude": 65.2,
                "seabed_longitude": -31.3,
            },
            (65.1, -31.3),
        ),
        (
            {
                "seabed_latitude": None,
                "deployment_latitude": "",
                "planned_latitude": 65.3,
            },
            (65.3, None),
        ),
        ({"latitude": 0.0, "longitude": -31.0}, (0.0, -31.0)),
        ({}, (None, None)),
    ],
)
def test_resolve_position(config: dict, expected: tuple) -> None:
    """Seabed, deployment, planned, then plain keys; None and "" are skipped."""
    assert resolve_position(config) == expected


def test_repeat_copies_get_repeat_spacing() -> None:
    """Copies of one repeat at the same ``hab`` get repeat spacing; others at one depth get none."""
    config = {
        "SPACING_PX": 30,
        "CLOSE_SPACING_PX": 10,
        "REPEAT_SPACING_PX": 5,
        "CLOSE_THRESHOLD_M": 2,
        "USE_HAB": True,
    }
    first, second = expand_repeats([{"hab": 20.0, "repeat": 2}])
    other = {"hab": 20.0, "original_element_id": 7}
    assert calculate_element_spacing(second, first, config) == 5
    assert calculate_element_spacing(other, first, config) == 0
