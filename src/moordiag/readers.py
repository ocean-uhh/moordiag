#!/usr/bin/env python3
"""Configuration and image loading functions for mooring diagram generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_image_metadata() -> dict[str, Any]:
    """Load image dimensions from images.yaml."""
    images_yaml_path = Path(__file__).resolve().parent / "images.yaml"
    with images_yaml_path.open() as f:
        return yaml.safe_load(f)


def load_mooring_config(config_path: str | Path) -> dict[str, Any]:
    """Load and validate a mooring YAML config. Raises FileNotFoundError or ValueError on bad input."""
    from .tools import validate_mooring_config

    with Path(config_path).open() as f:
        config = yaml.safe_load(f)
    validate_mooring_config(config)
    return config
