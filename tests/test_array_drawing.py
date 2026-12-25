import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

from moordiag.array_drawing import (
    add_array_depth_labels,
    add_array_element_labels,
    add_array_metadata_table,
    count_instruments_by_type,
    draw_array_mooring,
    parse_and_format_coordinate,
)

# ---------------------------------------------------------------------------
# count_instruments_by_type
# ---------------------------------------------------------------------------


def test_count_instruments_by_type_adcp():
    """WH75 in label → ADCP count incremented."""
    elements = [{"label": "WH75 down", "serial": "abc"}]
    counts = count_instruments_by_type(elements)
    assert counts["ADCP"] == 1
    assert counts["MC"] == 0


def test_count_instruments_by_type_null_label():
    """Element with label=None must not crash and must leave counts unchanged."""
    elements = [{"label": None, "serial": "123"}]
    counts = count_instruments_by_type(elements)
    assert counts == {"MC": 0, "Aqd": 0, "TR": 0, "ADCP": 0}


def test_count_instruments_by_type_instrument_field_adcp():
    """instrument='ADCP' field (not label) also counts as ADCP."""
    elements = [{"label": "down-looking", "instrument": "ADCP", "serial": "abc"}]
    counts = count_instruments_by_type(elements)
    assert counts["ADCP"] == 1


def test_count_instruments_by_type_mixed():
    """Mixed bag: WH75→ADCP, SM-p→MC, Aqd→Aqd, TR→TR."""
    elements = [
        {"label": "WH75", "serial": "1"},
        {"label": "SM-p", "serial": "2"},
        {"label": "Aqd600", "serial": "3"},
        {"label": "TR RBR", "serial": "4"},
    ]
    counts = count_instruments_by_type(elements)
    assert counts["ADCP"] == 1
    assert counts["MC"] == 1
    assert counts["Aqd"] == 1
    assert counts["TR"] == 1


# ---------------------------------------------------------------------------
# parse_and_format_coordinate
# ---------------------------------------------------------------------------


def test_parse_and_format_coordinate_decimal_latitude():
    """Float decimal degrees → formatted DDM string."""
    result = parse_and_format_coordinate(65.5, is_longitude=False)
    assert result == "65 30.000 N"


def test_parse_and_format_coordinate_decimal_longitude():
    """Negative float → formatted DDM string with W suffix."""
    result = parse_and_format_coordinate(-30.5, is_longitude=True)
    assert result == "030 30.000 W"


def test_parse_and_format_coordinate_none():
    """None input → 'N/A'."""
    assert parse_and_format_coordinate(None) == "N/A"


def test_parse_and_format_coordinate_empty_string():
    """Empty string → 'N/A'."""
    assert parse_and_format_coordinate("") == "N/A"


def test_parse_and_format_coordinate_already_formatted():
    """Already-formatted string passes through unchanged."""
    already = "65 35.679 N"
    result = parse_and_format_coordinate(already, is_longitude=False)
    assert result == already


# ---------------------------------------------------------------------------
# add_array_depth_labels — correctness targets
# ---------------------------------------------------------------------------


def _make_single_element_layout(element_dict, x=1.0, y=1.0, height_inches=0.2):
    return {
        "center_x": x,
        "elements": [
            {
                "element": element_dict,
                "x": x,
                "y": y,
                "height_inches": height_inches,
            }
        ],
    }


def test_add_array_depth_labels_use_hab_true_shows_hab():
    """With use_hab=True (default), label shows HAB value directly."""
    fig, ax = plt.subplots()
    layout = _make_single_element_layout({"hab": 200, "label": "Float"})
    add_array_depth_labels(ax, layout, use_hab=True, waterdepth=500)
    texts = [t.get_text() for t in ax.texts]
    plt.close(fig)
    assert "200" in texts


def test_add_array_depth_labels_use_hab_false_shows_depth():
    """With use_hab=False, label shows waterdepth - hab (depth below surface), not hab."""
    fig, ax = plt.subplots()
    layout = _make_single_element_layout({"hab": 200, "label": "Float"})
    # waterdepth=500, hab=200 → depth = 500 - 200 = 300
    add_array_depth_labels(ax, layout, use_hab=False, waterdepth=500)
    texts = [t.get_text() for t in ax.texts]
    plt.close(fig)
    assert "300" in texts
    assert "200" not in texts


def test_add_array_depth_labels_uses_explicit_depth_field():
    """With use_hab=False and explicit depth field, use abs(depth) not waterdepth-hab."""
    fig, ax = plt.subplots()
    # depth=-300 → abs = 300;  waterdepth-hab = 500-100 = 400 (different, so we can tell them apart)
    layout = _make_single_element_layout({"depth": -300, "hab": 100, "label": "Inst"})
    add_array_depth_labels(ax, layout, use_hab=False, waterdepth=500)
    texts = [t.get_text() for t in ax.texts]
    plt.close(fig)
    assert "300" in texts, f"expected '300' (from abs(depth)), got: {texts}"
    assert "400" not in texts, "should not have fallen back to waterdepth-hab path"


# ---------------------------------------------------------------------------
# add_array_element_labels — serial=None must not display "None"
# ---------------------------------------------------------------------------


def test_add_array_element_labels_serial_null_no_crash():
    """Element with serial=None: no exception and the text 'None' never appears."""
    fig, ax = plt.subplots()
    layout = _make_single_element_layout({"label": "microcat", "serial": None})
    add_array_element_labels(ax, layout)
    texts = [t.get_text() for t in ax.texts]
    plt.close(fig)
    # Should not crash; the string "None" should never appear in labels
    assert not any("None" in t for t in texts)


def test_add_array_element_labels_serial_null_shows_label_only():
    """Element with serial=None: only the instrument label is shown."""
    fig, ax = plt.subplots()
    layout = _make_single_element_layout({"label": "microcat", "serial": None})
    add_array_element_labels(ax, layout)
    texts = [t.get_text() for t in ax.texts]
    plt.close(fig)
    assert any("microcat" in t for t in texts)


def test_draw_array_mooring_without_images_raises():
    """A clamp-only mooring (no inline design) gives a config error, not a KeyError."""
    mooring = {
        "elements": [{"serial": 8102, "hab": 23}],
        "config": {"name": "dune1_1_2026"},
    }
    _, ax = plt.subplots()
    with pytest.raises(ValueError, match="dune1_1_2026"):
        draw_array_mooring(ax, mooring, 1.0, {}, {})
    plt.close("all")


def test_place_array_images_is_deprecated(monkeypatch) -> None:
    """``place_array_images`` warns and hands its arguments to ``place_images``."""
    import moordiag.array_drawing as array_drawing

    calls = []
    monkeypatch.setattr(array_drawing, "place_images", lambda *args: calls.append(args))
    with pytest.warns(DeprecationWarning, match="removed in 0.4.0"):
        array_drawing.place_array_images("ax", {"elements": []}, {})
    assert calls == [("ax", {"elements": []}, {})]


def test_array_metadata_table_falls_back_to_deployment_position() -> None:
    """An empty seabed position falls back to the deployment position."""
    config = {
        "name": "dsG1_1_2026",
        "waterdepth": 685,
        "seabed_latitude": "",
        "deployment_latitude": 65.5,
        "deployment_longitude": -31.25,
    }
    fig, ax = plt.subplots()
    add_array_metadata_table(ax, config, [], x_center=1.0, y_bottom=2.0)
    texts = [tt.get_text() for tt in ax.texts]
    plt.close(fig)
    assert any(
        parse_and_format_coordinate(65.5, is_longitude=False) in tt for tt in texts
    )
    assert not any("N/A" in tt for tt in texts)
