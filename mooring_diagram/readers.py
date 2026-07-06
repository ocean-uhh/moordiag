#!/usr/bin/env python3
"""Configuration and image loading functions for mooring diagram generator."""

import sys
import yaml
import os


def load_image_metadata():
    """Load image dimensions from images.yaml"""
    try:
        # Get the directory where this module is located
        module_dir = os.path.dirname(os.path.abspath(__file__))
        images_yaml_path = os.path.join(module_dir, "images.yaml")

        with open(images_yaml_path, "r") as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print(f"Error: images.yaml not found at {images_yaml_path}")
        sys.exit(1)


def load_mooring_config(config_path):
    """Load mooring configuration from YAML file"""
    from .tools import validate_mooring_config

    try:
        with open(config_path, "r") as f:
            config = yaml.safe_load(f)
        validate_mooring_config(config)
        return config
    except FileNotFoundError:
        print(f"Error: Configuration file {config_path} not found")
        sys.exit(1)
