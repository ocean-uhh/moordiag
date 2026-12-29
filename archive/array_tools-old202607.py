#!/usr/bin/env python3
"""Array-specific calculation and processing tools for mooring diagram generator."""

from .readers import load_mooring_config
from .tools import expand_repeats, calculate_layout_positions, sort_elements_by_depth


def load_array_config(array_config_path):
    """Load array configuration from YAML file"""
    from .tools import validate_array_config

    try:
        import yaml

        with open(array_config_path, "r") as f:
            config = yaml.safe_load(f)
        validate_array_config(config)
        return config
    except FileNotFoundError:
        print(f"Error: Array configuration file {array_config_path} not found")
        raise


def load_moorings_with_depths(array_config):
    """Load all mooring configs and extract water depths for ordering"""
    moorings_data = []

    for mooring_entry in array_config.get("moorings", []):
        config_path = f"config/{mooring_entry['config']}"
        mooring_config = load_mooring_config(config_path)

        moorings_data.append(
            {
                "position": int(mooring_entry["position"]),
                "name": mooring_entry["mooring"],
                "config_path": config_path,
                "config": mooring_config,
                "waterdepth": mooring_config.get("waterdepth", 0),
                "vocab": mooring_entry.get("vocab", []),  # Mooring-level vocabulary
                "y_offset": mooring_entry.get(
                    "y_offset", mooring_entry.get("x_offset", 0)
                ),  # Optional Y offset for positioning
                "plot_config": mooring_entry.get(
                    "plot_config", []
                ),  # Per-mooring config overrides
            }
        )

    # Sort by water depth (shallow to deep, left to right)
    return sorted(moorings_data, key=lambda x: x["waterdepth"])


def filter_elements(elements, filter_config=None):
    """Apply user-defined filters to element list

    Args:
        elements: List of mooring elements
        filter_config: Dict with filtering rules:
            - remove_labels: List of label patterns to remove
            - remove_na_serial: Boolean to remove elements with serial 'n/a'
            - keep_anchors: Boolean to always preserve anchors
            - remove_instruments: List of instrument types to remove

    Returns:
        Filtered list of elements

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
        if should_keep and filter_config.get("remove_na_serial", False):
            if serial and serial.lower() == "n/a":
                should_keep = False

        # Filter by instrument type
        remove_instruments = filter_config.get("remove_instruments", [])
        if should_keep and instrument in remove_instruments:
            should_keep = False

        if should_keep:
            filtered_elements.append(element)

    return filtered_elements


def apply_vocabulary_substitution(elements, vocab_list):
    """Apply vocabulary substitutions to element labels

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
                import re

                pattern = re.compile(re.escape(original), re.IGNORECASE)
                new_element["label"] = pattern.sub(replacement, label)
                print(f"  Vocab: '{label}' -> '{new_element['label']}'")
                break

        substituted_elements.append(new_element)

    return substituted_elements


def get_effective_vocabulary(array_vocab, mooring_vocab, override_with_array=False):
    """Combine array and mooring vocabularies with proper precedence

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
    """Calculate tight vertical layout positions for array display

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


def calculate_mooring_dimensions(elements, image_metadata, config):
    """Calculate the total height and width needed for a mooring in array layout"""
    positions = calculate_array_layout_positions(elements, image_metadata, config)

    if not positions:
        return {"height": 0, "width": 0}

    # Calculate height span
    max_y = max(pos["y"] + pos["height_inches"] / 2 for pos in positions)
    min_y = min(pos["y"] - pos["height_inches"] / 2 for pos in positions)
    height = max_y - min_y

    # Calculate width (maximum element width)
    max_width = 0
    scale_factor = config.get("ARRAY_SCALE_FACTOR", 0.003)
    image_dpi = config.get("IMAGE_DPI", 3.0)

    for pos in positions:
        img_file = pos["element"]["image"]
        if img_file in image_metadata:
            img_width_px = image_metadata[img_file]["width"]
            img_width_inches = (img_width_px * scale_factor) / image_dpi
            max_width = max(max_width, img_width_inches)

    return {"height": height, "width": max_width}


def prepare_mooring_for_array(mooring_data, array_config, filter_config=None):
    """Complete processing of a single mooring for array display

    Args:
        mooring_data: Dict with mooring config and metadata
        array_config: Array-level configuration
        filter_config: Filtering rules to apply

    Returns:
        Dict with processed elements, positions, vocab, etc.

    """
    # Get vocabularies with proper precedence
    array_vocab = array_config.get("vocab", [])
    mooring_vocab = mooring_data.get("vocab", [])
    effective_vocab = get_effective_vocabulary(array_vocab, mooring_vocab)

    # Expand repeats and sort by depth
    elements = mooring_data["config"]["elements"]
    expanded_elements = expand_repeats(elements)
    sorted_elements = sort_elements_by_depth(expanded_elements)

    # Apply filtering
    filtered_elements = filter_elements(sorted_elements, filter_config)

    # Apply vocabulary substitutions
    labeled_elements = apply_vocabulary_substitution(filtered_elements, effective_vocab)

    return {
        "name": mooring_data["name"],
        "waterdepth": mooring_data["waterdepth"],
        "config": mooring_data["config"],
        "elements": labeled_elements,
        "vocab": effective_vocab,
        "y_offset": mooring_data.get("y_offset", 0),
        "plot_config": mooring_data.get("plot_config", []),
    }
