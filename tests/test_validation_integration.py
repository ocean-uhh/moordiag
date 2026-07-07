"""Integration tests: load real YAML configs and verify they pass validation.

These tests catch regressions where a real config drifts out of sync with the
validation rules.  They do NOT mock anything — they open the actual files.
"""

from pathlib import Path

from mooring_diagram.array_tools import load_array_config
from mooring_diagram.readers import load_mooring_config

CONFIG_DIR = Path(__file__).parent.parent / "config"


def test_dsG1_passes_validation():
    """dsG1_manual.mooring.yaml must load and validate without raising."""
    config = load_mooring_config(CONFIG_DIR / "dsG1_manual.mooring.yaml")
    assert config["name"] == "dsG1_1_2026"
    assert config["waterdepth"] == 685


def test_dsG1_has_clamp_and_inline():
    """dsG1_manual.mooring.yaml must have both clamp and inline sections."""
    config = load_mooring_config(CONFIG_DIR / "dsG1_manual.mooring.yaml")
    assert config.get("clamp"), "expected non-empty clamp section"
    assert config.get("inline"), "expected non-empty inline section"


def test_triangles_array_passes_validation():
    """dsTriangles_2026.array.yaml must load and validate without raising.

    validate_array_config only inspects the array YAML itself; it does not
    open the referenced per-mooring config files, so this test does not
    require all mooring YAMLs to be present.
    """
    config = load_array_config(CONFIG_DIR / "dsTriangles_2026.array.yaml")
    assert config["name"] == "MIXSED"
    assert len(config["moorings"]) == 6
