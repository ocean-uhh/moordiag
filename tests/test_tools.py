from mooring_diagram.tools import (
    calculate_missing_depth_or_hab,
    expand_repeats,
    sort_elements_by_depth,
)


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


def test_expand_repeats_no_repeat():
    elements = [{"position": "1", "label": "Single", "depth": -100}]
    result = expand_repeats(elements)
    assert len(result) == 1
    assert "is_repeat" not in result[0]


def test_expand_repeats_creates_copies():
    elements = [{"position": "1", "label": "Float", "repeat": 3, "depth": -100}]
    result = expand_repeats(elements)
    assert len(result) == 3
    assert all(r["is_repeat"] for r in result)
    assert [r["repeat_index"] for r in result] == [0, 1, 2]


def test_expand_repeats_mixed():
    elements = [
        {"position": "1", "label": "Single", "depth": -50},
        {"position": "2", "label": "Triple", "repeat": 3, "depth": -200},
    ]
    result = expand_repeats(elements)
    assert len(result) == 4
