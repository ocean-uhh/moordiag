from pathlib import Path

from mooring_diagram.array_tools import (
    apply_vocabulary_substitution,
    filter_elements,
    get_effective_vocabulary,
    load_array_config,
)

CONFIG_DIR = Path(__file__).parent.parent / "config"


# ---------------------------------------------------------------------------
# load_array_config
# ---------------------------------------------------------------------------


def test_load_array_config_loads_fixture():
    """test_depth_order.array.yaml loads without error and has two moorings."""
    config = load_array_config(CONFIG_DIR / "test_depth_order.array.yaml")
    assert config["name"] == "test_array"
    assert len(config["moorings"]) == 2


def test_load_array_config_mooring_names():
    """Mooring names in fixture are the expected test names."""
    config = load_array_config(CONFIG_DIR / "test_depth_order.array.yaml")
    mooring_names = [m["mooring"] for m in config["moorings"]]
    assert "test_depth_order" in mooring_names
    assert "test_mooring_b" in mooring_names


# ---------------------------------------------------------------------------
# filter_elements
# ---------------------------------------------------------------------------


def test_filter_elements_no_filter_returns_all():
    elements = [
        {"label": "Float", "serial": "1"},
        {"label": "microcat", "serial": "2"},
    ]
    result = filter_elements(elements, filter_config=None)
    assert result == elements


def test_filter_elements_exclude_by_label():
    """remove_labels removes matching element; anchor preserved via keep_anchors."""
    elements = [
        {"label": "Anchor", "serial": "abc"},
        {"label": "microcat", "serial": "123"},
        {"label": "Float", "serial": "n/a"},
    ]
    result = filter_elements(
        elements,
        filter_config={"remove_labels": ["microcat"], "keep_anchors": True},
    )
    labels = [e["label"] for e in result]
    assert "Anchor" in labels
    assert "Float" in labels
    assert "microcat" not in labels


def test_filter_elements_remove_na_serial():
    """remove_na_serial=True removes elements whose serial string is 'n/a'."""
    elements = [
        {"label": "Float", "serial": "n/a"},
        {"label": "microcat", "serial": "12345"},
    ]
    result = filter_elements(elements, filter_config={"remove_na_serial": True})
    assert len(result) == 1
    assert result[0]["label"] == "microcat"


def test_filter_elements_keep_anchors_bypasses_label_filter():
    """Anchor is kept even if its label would match remove_labels."""
    elements = [{"label": "Anchor", "serial": "abc"}]
    result = filter_elements(
        elements,
        filter_config={"remove_labels": ["anchor"], "keep_anchors": True},
    )
    assert len(result) == 1


# ---------------------------------------------------------------------------
# apply_vocabulary_substitution
# ---------------------------------------------------------------------------


def test_apply_vocabulary_substitution_basic():
    """Case-insensitive substitution replaces 'MicroCAT' → 'MC'."""
    elements = [{"label": "MicroCAT", "serial": "123"}]
    vocab = [{"instrument_in": "microcat", "instrument_out": "MC"}]
    result = apply_vocabulary_substitution(elements, vocab)
    assert result[0]["label"] == "MC"


def test_apply_vocabulary_substitution_no_match_unchanged():
    """Element whose label doesn't match vocab is returned unchanged."""
    elements = [{"label": "RBR", "serial": "456"}]
    vocab = [{"instrument_in": "microcat", "instrument_out": "MC"}]
    result = apply_vocabulary_substitution(elements, vocab)
    assert result[0]["label"] == "RBR"


def test_apply_vocabulary_substitution_empty_vocab():
    """Empty vocab list returns elements unchanged."""
    elements = [{"label": "MicroCAT", "serial": "123"}]
    result = apply_vocabulary_substitution(elements, [])
    assert result[0]["label"] == "MicroCAT"


# ---------------------------------------------------------------------------
# get_effective_vocabulary
# ---------------------------------------------------------------------------


def test_get_effective_vocabulary_mooring_wins_by_default():
    """When same instrument_in appears in both, mooring vocab takes precedence by default."""
    array_vocab = [{"instrument_in": "MicroCAT", "instrument_out": "MC_array"}]
    mooring_vocab = [{"instrument_in": "MicroCAT", "instrument_out": "MC_mooring"}]
    result = get_effective_vocabulary(
        array_vocab, mooring_vocab, override_with_array=False
    )
    assert len(result) == 1
    assert result[0]["instrument_out"] == "MC_mooring"


def test_get_effective_vocabulary_array_wins_when_overridden():
    """With override_with_array=True, array vocab takes precedence over mooring vocab."""
    array_vocab = [{"instrument_in": "MicroCAT", "instrument_out": "MC_array"}]
    mooring_vocab = [{"instrument_in": "MicroCAT", "instrument_out": "MC_mooring"}]
    result = get_effective_vocabulary(
        array_vocab, mooring_vocab, override_with_array=True
    )
    assert len(result) == 1
    assert result[0]["instrument_out"] == "MC_array"


def test_get_effective_vocabulary_no_conflict_all_rules_present():
    """When there are no duplicate instrument_in values, all rules appear in result."""
    array_vocab = [{"instrument_in": "Aquadopp", "instrument_out": "Aqd"}]
    mooring_vocab = [{"instrument_in": "MicroCAT", "instrument_out": "MC"}]
    result = get_effective_vocabulary(array_vocab, mooring_vocab)
    instrument_outs = {r["instrument_out"] for r in result}
    assert "Aqd" in instrument_outs
    assert "MC" in instrument_outs


def test_get_effective_vocabulary_none_inputs():
    """None vocab inputs are treated as empty lists."""
    result = get_effective_vocabulary(None, None)
    assert result == []
