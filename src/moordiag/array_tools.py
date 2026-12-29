#!/usr/bin/env python3
"""Array-specific calculation and processing tools for mooring diagram generator."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .tools import calculate_layout_positions


def load_array_config(array_config_path: str | Path) -> dict[str, Any]:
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


def filter_elements(
    elements: list[dict[str, Any]], filter_config: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Apply user-defined filters to element list.

    Parameters
    ----------
    elements : list of dict
        Mooring elements.
    filter_config : dict, optional
        Filtering rules; elements are returned unchanged if None. Keys:

        - ``remove_labels``: label substrings to remove (case-insensitive).
        - ``remove_na_serial``: remove elements whose serial is ``n/a``.
        - ``keep_anchors``: keep structural hardware whatever the other rules say (default True).
        - ``remove_instruments``: instrument types to remove.

    Returns
    -------
    list of dict
        The elements that pass the filters.

    Notes
    -----
    When ``keep_anchors`` is True (the default), anchors, glass spheres, and
    mooring backbone lines/ropes are always kept, even if their label matches a
    pattern in ``remove_labels``.  This prevents accidental removal of
    structural hardware from array diagrams.  Glass sphere images may be removed
    in a future option to reclaim horizontal space, but that is not yet
    implemented.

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


def apply_vocabulary_substitution(
    elements: list[dict[str, Any]], vocab_list: list[dict[str, str]]
) -> list[dict[str, Any]]:
    """Apply vocabulary substitutions to element labels.

    Parameters
    ----------
    elements : list of dict
        Elements with a ``label`` field.
    vocab_list : list of dict
        Substitution rules, each ``{'instrument_in': ..., 'instrument_out': ...}``.

    Returns
    -------
    list of dict
        Copies of the elements with the first matching rule applied to each label.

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


def get_effective_vocabulary(
    array_vocab: list[dict[str, str]] | None,
    mooring_vocab: list[dict[str, str]] | None,
    override_with_array: bool = False,
) -> list[dict[str, str]]:
    """Combine array and mooring vocabularies with proper precedence.

    Parameters
    ----------
    array_vocab : list of dict or None
        Array-level vocabulary rules.
    mooring_vocab : list of dict or None
        Mooring-level vocabulary rules.
    override_with_array : bool, default False
        Give the array rules precedence over the mooring rules.

    Returns
    -------
    list of dict
        The rules with duplicate ``instrument_in`` keys removed, higher-precedence rule kept.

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


# Array spacing and scale keys and the standard keys they stand in for.
ARRAY_LAYOUT_KEYS = {
    "ARRAY_SPACING_PX": "SPACING_PX",
    "ARRAY_CLOSE_SPACING_PX": "CLOSE_SPACING_PX",
    "ARRAY_REPEAT_SPACING_PX": "REPEAT_SPACING_PX",
    "ARRAY_SCALE_FACTOR": "SCALE_FACTOR",
}


def array_layout_positions(
    elements: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
    plot_config_overrides: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Lay out one mooring of an array, with the array's tighter spacing.

    Parameters
    ----------
    elements : list of dict
        Mooring elements.
    image_metadata : dict
        Image sizes from ``images.yaml``, keyed by file name.
    config : dict
        Layout configuration; its ``ARRAY_*`` keys replace the standard spacing and scale keys.
    plot_config_overrides : list of dict, optional
        Per-mooring overrides, applied in order; ``ARRAY_*`` keys are mapped as in ``config``.

    Returns
    -------
    list of dict
        Positioned elements with ``element``, ``y`` and ``height_inches``.

    """
    layout_config = {**config}
    for array_key, key in ARRAY_LAYOUT_KEYS.items():
        layout_config[key] = config[array_key]
    for override in plot_config_overrides or []:
        for key, value in override.items():
            layout_config[ARRAY_LAYOUT_KEYS.get(key, key)] = value
    return calculate_layout_positions(elements, image_metadata, layout_config)
