from pathlib import Path

import pytest

from mooring_diagram.readers import load_mooring_config

CONFIG_DIR = Path(__file__).parent.parent / "config"


def test_load_simple_mooring():
    config = load_mooring_config(CONFIG_DIR / "test_simple.mooring.yaml")
    assert config["name"] == "simple_2026"
    assert config["waterdepth"] == 700
    assert len(config["inline"]) == 3


def test_load_preserves_element_positions():
    config = load_mooring_config(CONFIG_DIR / "test_simple.mooring.yaml")
    positions = [e["position"] for e in config["inline"]]
    assert positions == ["1", "2", "3"]


def test_load_depth_order_mooring():
    config = load_mooring_config(CONFIG_DIR / "test_depth_order.mooring.yaml")
    assert config["name"] == "test_depth_order"
    assert len(config["inline"]) == 5


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_mooring_config(tmp_path / "does_not_exist.yaml")


def test_load_mooring_with_clamp():
    """test_simple.mooring.yaml now has a clamp: section; verify it loads correctly."""
    config = load_mooring_config(CONFIG_DIR / "test_simple.mooring.yaml")
    clamp = config.get("clamp")
    assert clamp is not None, "clamp section should be present"
    assert len(clamp) == 2
    # First clamp element has a numeric serial; second has null serial
    assert clamp[0]["serial"] == 12345
    assert clamp[1]["serial"] is None
