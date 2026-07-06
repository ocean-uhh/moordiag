from pathlib import Path

import pytest

from mooring_diagram.readers import load_mooring_config

CONFIG_DIR = Path(__file__).parent.parent / "config"


def test_load_simple_mooring():
    config = load_mooring_config(CONFIG_DIR / "test_simple.mooring.yaml")
    assert config["name"] == "simple"
    assert config["waterdepth"] == 700
    assert len(config["elements"]) == 3


def test_load_preserves_element_positions():
    config = load_mooring_config(CONFIG_DIR / "test_simple.mooring.yaml")
    positions = [e["position"] for e in config["elements"]]
    assert positions == ["1", "2", "3"]


def test_load_depth_order_mooring():
    config = load_mooring_config(CONFIG_DIR / "test_depth_order.mooring.yaml")
    assert config["name"] == "test_depth_order"
    assert len(config["elements"]) == 5


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_mooring_config(tmp_path / "does_not_exist.yaml")
