#!/usr/bin/env python3
"""Array-specific calculation and processing tools for mooring diagram generator."""

import re
from pathlib import Path

from .tools import calculate_layout_positions


def load_array_config(array_config_path):
    """Load array configuration from YAML file."""
    from .tools import validate_array_config

    try:
        import yaml

        with Path(array_config_path).open() as f:
            config = yaml.safe_load(f)
        validate_array_config(config)
        return config
    except FileNotFoundError:
        print(f"Error: Array configuration file {array_config_path} not found")
        raise


def filter_elements(elements, filter_config=None):
    """Apply user-defined filters to element list.

    Args:
        elements: List of mooring elements
        filter_config: Dict with filtering rules:
            - remove_labels: List of label patterns to remove
            - remove_na_serial: Boolean to remove elements with serial 'n/a'
            - keep_anchors: Boolean (default True) to always preserve structural
              hardware regardless of other filters
            - remove_instruments: List of instrument types to remove

    Returns:
        Filtered list of elements

    Note:
        When ``keep_anchors`` is True (the default), anchors, glass spheres,
        and mooring backbone lines/ropes are **always** kept, even if their
        label matches a pattern in ``remove_labels``.  This prevents accidental
        removal of structural hardware from array diagrams.  Glass sphere
        images may be removed in a future option to reclaim horizontal space,
        but that is not yet implemented.

    """
    if filter_config is None:
        return elements

    filtered_elements = []

    for element in elements:
        should_keep = True
        label = (element.get("label") or "").lower()
        serial = str(element.get("serial", "") or "")
        instrument = element.get("instrument", "")

        # Always keep anchors, glass spheres, and ropes/lines if specified
        is_anchor = "anchor" in label
        is_glass = "glass" in label
        is_rope = (
            "line" in label
            or "rope" in label
            or element.get("image", "") == "top_rope.png"
        )
        if (is_anchor or is_glass or is_rope) and filter_config.get(
            "keep_anchors", True
        ):
            filtered_elements.append(element)
            continue

        # Filter by label patterns
        remove_labels = filter_config.get("remove_labels", [])
        for pattern in remove_labels:
            if pattern.lower() in label:
                should_keep = False
                break

        # Filter by serial number
        if (
            should_keep
            and filter_config.get("remove_na_serial", False)
            and serial
            and serial.lower() == "n/a"
        ):
            should_keep = False

        # Filter by instrument type
        remove_instruments = filter_config.get("remove_instruments", [])
        if should_keep and instrument in remove_instruments:
            should_keep = False

        if should_keep:
            filtered_elements.append(element)

    return filtered_elements


def apply_vocabulary_substitution(elements, vocab_list):
    """Apply vocabulary substitutions to element labels.

    Args:
        elements: List of elements with 'label' field
        vocab_list: List of substitution rules [{'instrument_in': '...', 'instrument_out': '...'}]

    Returns:
        Elements with substituted labels

    """
    if not vocab_list:
        return elements

    # Create substitution mapping
    substitutions = {}
    for rule in vocab_list:
        substitutions[rule["instrument_in"].lower()] = rule["instrument_out"]

    # Apply substitutions
    substituted_elements = []
    for element in elements:
        new_element = element.copy()
        label = element.get("label") or ""

        # Check for exact matches first, then partial matches
        label_lower = label.lower()
        for original, replacement in substitutions.items():
            if original in label_lower:
                # Simple replacement - just replace the matched pattern regardless of case
                pattern = re.compile(re.escape(original), re.IGNORECASE)
                new_element["label"] = pattern.sub(replacement, label)
                print(f"  Vocab: '{label}' -> '{new_element['label']}'")
                break

        substituted_elements.append(new_element)

    return substituted_elements


def get_effective_vocabulary(array_vocab, mooring_vocab, override_with_array=False):
    """Combine array and mooring vocabularies with proper precedence.

    Args:
        array_vocab: Array-level vocabulary rules
        mooring_vocab: Mooring-level vocabulary rules
        override_with_array: If True, array vocab overrides mooring vocab

    Returns:
        Combined vocabulary list with proper precedence

    """
    if override_with_array:
        # Array vocabulary takes precedence
        combined = (array_vocab or []) + (mooring_vocab or [])
    else:
        # Mooring vocabulary takes precedence (default)
        combined = (mooring_vocab or []) + (array_vocab or [])

    # Remove duplicates, keeping first occurrence (higher priority)
    seen_inputs = set()
    unique_vocab = []
    for rule in combined:
        input_key = rule["instrument_in"].lower()
        if input_key not in seen_inputs:
            unique_vocab.append(rule)
            seen_inputs.add(input_key)

    return unique_vocab


def calculate_array_layout_positions(
    elements, image_metadata, config, plot_config_overrides=None
):
    """Calculate tight vertical layout positions for array display.

    Uses much tighter spacing than individual mooring diagrams

    Args:
        elements: List of mooring elements
        image_metadata: Image dimension metadata
        config: Global configuration parameters
        plot_config_overrides: Per-mooring config overrides (list of dicts)

    """
    if not elements:
        return []

    # Create array-specific config with tight spacing
    array_config = config.copy()
    array_config.update(
        {
            "SPACING_PX": config.get("ARRAY_SPACING_PX", 15),
            "CLOSE_SPACING_PX": config.get("ARRAY_CLOSE_SPACING_PX", 8),
            "REPEAT_SPACING_PX": config.get("ARRAY_REPEAT_SPACING_PX", 5),
            "SCALE_FACTOR": config.get("ARRAY_SCALE_FACTOR", 0.003),
            "CLOSE_THRESHOLD_M": config.get("CLOSE_THRESHOLD_M", 5),
        }
    )

    # Apply plot_config overrides if provided
    if plot_config_overrides:
        for override_dict in plot_config_overrides:
            for key, value in override_dict.items():
                # Map array-specific parameter names to underlying parameter names
                if key == "ARRAY_SPACING_PX":
                    array_config["SPACING_PX"] = value
                elif key == "ARRAY_CLOSE_SPACING_PX":
                    array_config["CLOSE_SPACING_PX"] = value
                elif key == "ARRAY_REPEAT_SPACING_PX":
                    array_config["REPEAT_SPACING_PX"] = value
                elif key == "ARRAY_SCALE_FACTOR":
                    array_config["SCALE_FACTOR"] = value
                else:
                    # For other parameters, use as-is
                    array_config[key] = value

    return calculate_layout_positions(elements, image_metadata, array_config)
