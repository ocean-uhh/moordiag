#!/usr/bin/env python3
"""
Configuration and image loading functions for mooring diagram generator.
"""

import sys
import yaml


def load_image_metadata():
    """Load image dimensions from config/images.yaml"""
    try:
        with open('config/images.yaml', 'r') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print("Error: config/images.yaml not found")
        sys.exit(1)


def load_mooring_config(config_path):
    """Load mooring configuration from YAML file"""
    try:
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print(f"Error: Configuration file {config_path} not found")
        sys.exit(1)