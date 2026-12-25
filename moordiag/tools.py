#!/usr/bin/env python3
"""Calculation and data processing tools for mooring diagram generator."""

from __future__ import annotations

import logging
import warnings
from typing import Any

logger = logging.getLogger(__name__)

KNOWN_STATUSES = {"deployed", "planned", "recovered"}


def get_deploy_status(config: object) -> str:
    """Return a display string for mooring deployment status.

    Uses the 'status' field if present (any string is accepted; unknown values
    trigger a warning at validation time but are still formatted as "as <value>").
    Falls back to checking seabed_latitude for backwards compatibility with
    configs that predate the status field.
    """
    if not isinstance(config, dict):
        return "as planned"
    status = config.get("status")
    if status is not None:
        return f"as {status}"
    if config.get("seabed_latitude"):
        return "as deployed"
    return "as planned"


def validate_mooring_config(config: object) -> None:  # noqa: C901  # to be split in its own branch (diagram layout depends on it)
    """Validate a mooring config dict. Raises ValueError for fatal errors, logs warnings for minor ones."""
    if not isinstance(config, dict):
        raise ValueError(
            "Mooring config must be a mapping/dict (is the YAML file empty or malformed?)"
        )
    name = config.get("name") or ""
    year_val = config.get("year")
    year = str(year_val) if year_val is not None else ""
    waterdepth = config.get("waterdepth")

    if not name:
        raise ValueError("Mooring config is missing 'name' field")

    if year and year not in name:
        logger.warning(
            "Mooring '%s': year '%s' not found in name — possible typo?", name, year
        )

    if (
        waterdepth is None
        or not isinstance(waterdepth, (int, float))
        or waterdepth <= 0
    ):
        raise ValueError(
            f"Mooring '{name}': waterdepth is '{waterdepth}' — expected a positive number"
        )

    status = config.get("status")
    if status is not None:
        if not isinstance(status, str):
            logger.warning(
                "Mooring '%s': 'status' should be a string, got %r",
                name,
                type(status).__name__,
            )
        elif status not in KNOWN_STATUSES:
            logger.warning(
                "Mooring '%s': unrecognised status %r — known values: %s",
                name,
                status,
                ", ".join(sorted(KNOWN_STATUSES)),
            )

    for section in ("inline", "clamp"):
        elems = config.get(section) or []
        if not isinstance(elems, list):
            logger.warning("Mooring '%s': '%s' is not a list", name, section)
            continue
        for elem in elems:
            hab = elem.get("hab")
            if hab is None:
                if section == "clamp" and ("hab" in elem or elem.get("depth") is None):
                    label = (
                        elem.get("label")
                        or elem.get("serial")
                        or elem.get("clamp_id", "?")
                    )
                    raise ValueError(
                        f"Mooring '{name}': clamp element '{label}' needs a numeric hab"
                        " (or no hab key and a depth)"
                    )
                continue
            if not isinstance(hab, (int, float)):
                logger.warning(
                    "Mooring '%s': %s element '%s' has non-numeric hab=%r",
                    name,
                    section,
                    elem.get("label")
                    or elem.get("clamp_id")
                    or elem.get("position", "?"),
                    hab,
                )
                continue
            if not (0 <= hab <= waterdepth):
                logger.warning(
                    "Mooring '%s': %s element '%s' has hab=%.1f outside [0, %.1f]",
                    name,
                    section,
                    elem.get("label")
                    or elem.get("clamp_id")
                    or elem.get("position", "?"),
                    hab,
                    waterdepth,
                )


def validate_array_config(config: object) -> None:
    """Validate an array config dict. Logs warnings for missing or malformed entries."""
    if not isinstance(config, dict):
        logger.warning("Array config is not a mapping/dict: %r", type(config).__name__)
        return
    name = config.get("name") or ""
    moorings = config.get("moorings") or []
    if not isinstance(moorings, list):
        logger.warning("Array config '%s': 'moorings' is not a list", name)
        return

    if not name:
        logger.warning("Array config is missing 'name' field")

    if not moorings:
        logger.warning("Array config '%s' has no moorings", name)

    for entry in moorings:
        if not entry.get("mooring"):
            logger.warning(
                "Array config '%s': mooring entry missing 'mooring' key: %s",
                name,
                entry,
            )
        if not entry.get("config"):
            logger.warning(
                "Array config '%s': mooring entry missing 'config' key: %s", name, entry
            )
        if not entry.get("position"):
            logger.warning(
                "Array config '%s': mooring '%s' missing 'position'",
                name,
                entry.get("mooring", "?"),
            )


def calculate_missing_depth_or_hab(
    element: dict[str, Any], waterdepth: float
) -> dict[str, Any]:
    """Calculate missing depth or HAB values based on waterdepth, or recalculate depth from HAB."""
    if "hab" in element:
        # Always recalculate depth from HAB to ensure consistency with waterdepth
        element["depth"] = -(waterdepth - element["hab"])
    elif "depth" in element:
        # Calculate HAB from depth if HAB is missing
        element["hab"] = waterdepth - abs(element["depth"])
    return element


def get_element_position_value(element: dict[str, Any], use_hab: bool = False) -> float:
    """Get the position value for sorting - either depth or HAB."""
    if use_hab and "hab" in element:
        return element["hab"]
    if "depth" in element:
        return element["depth"]
    # Fallback: if HAB requested but not available, use depth; if depth requested but not available, use HAB
    return element.get("hab", element.get("depth", 0))


def sort_elements_by_depth(
    elements: list[dict[str, Any]], use_hab: bool = False
) -> list[dict[str, Any]]:
    """Sort elements by depth (deep to shallow for top-to-bottom display) - simplified for regular diagrams."""
    if (
        use_hab
        or any("hab" in elem for elem in elements)
        or any("depth" not in elem for elem in elements)
    ):
        # For HAB mode or hardware diagrams: sort from low to high HAB (bottom to top on diagram)
        return sorted(
            elements,
            key=lambda x: (
                get_element_position_value(x, True),
                -int(x.get("position", 0)),
            ),
        )
    # For regular mooring diagrams: simple depth-based sorting (like working version)
    # Sort by depth first, then by position for elements at same depth
    return sorted(
        elements,
        key=lambda x: (x["depth"], int(x.get("position", 0))),
        reverse=True,
    )


def calculate_element_spacing(
    element: dict[str, Any], prev_element: dict[str, Any], config: dict[str, Any]
) -> float:
    """Calculate spacing between two elements based on depth and repeat groups."""
    # Use hardware-specific spacing if in hardware mode
    if config.get("HARDWARE_MODE"):
        return calculate_hardware_spacing(element, prev_element, config)

    spacing_px = config["SPACING_PX"]
    close_spacing_px = config["CLOSE_SPACING_PX"]
    repeat_spacing_px = config["REPEAT_SPACING_PX"]
    close_threshold_m = config["CLOSE_THRESHOLD_M"]
    use_hab = config.get("USE_HAB", False)

    # Get position values (depth or HAB)
    element_pos = get_element_position_value(element, use_hab)
    prev_element_pos = get_element_position_value(prev_element, use_hab)
    depth_diff = abs(element_pos - prev_element_pos)

    # Special case: elements at exactly the same depth have zero spacing
    if depth_diff == 0:
        return 0

    # Check if these are from the same original element (same repeat group)
    current_orig_id = element.get("original_element_id")
    prev_orig_id = prev_element.get("original_element_id")
    same_repeat_group = current_orig_id is not None and current_orig_id == prev_orig_id

    if same_repeat_group:
        return repeat_spacing_px
    if depth_diff <= close_threshold_m:
        return close_spacing_px
    return spacing_px


def calculate_move_distance(
    current_element: dict[str, Any],
    prev_element: dict[str, Any],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
) -> float:
    """Calculate exact move distance between two elements using original spacing logic."""
    scale_factor = config["SCALE_FACTOR"]
    image_dpi = config["IMAGE_DPI"]

    # Current element height
    current_img_file = current_element.get("image")
    if current_img_file and current_img_file in image_metadata:
        current_height_px = image_metadata[current_img_file]["height"]
        current_height_inches = (current_height_px * scale_factor) / image_dpi
    else:
        # Use hardware-specific height for elements without images
        if config.get("HARDWARE_MODE"):
            current_height_inches = get_hardware_plot_height(
                current_element, image_metadata, config
            )
        else:
            current_height_inches = 0.1  # Default fallback

    # Spacing between elements
    spacing_px = calculate_element_spacing(current_element, prev_element, config)
    spacing_inches = (spacing_px * scale_factor) / image_dpi

    # Simplified: move distance is just the spacing between elements
    return spacing_inches + current_height_inches / 2


def calculate_layout_positions(
    elements: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Calculate exact layout positions for elements using bottom_up logic (like original)."""
    if not elements:
        return []

    scale_factor = config["SCALE_FACTOR"]
    image_dpi = config["IMAGE_DPI"]
    use_hab = config.get("USE_HAB", False)

    # Sort based on HAB or depth mode using consistent logic
    sorted_elements = sort_elements_by_depth(elements, use_hab)
    current_y_inches = 0.0
    positions = []

    for i, element in enumerate(sorted_elements):
        img_file = element.get("image")
        if img_file and img_file in image_metadata:
            height_px = image_metadata[img_file]["height"]
            height_inches = (height_px * scale_factor) / image_dpi
        else:
            # Use hardware-specific height for elements without images (like ropes)
            if config.get("HARDWARE_MODE"):
                height_inches = get_hardware_plot_height(
                    element, image_metadata, config
                )
            else:
                height_inches = 0.1  # Default fallback

        if i == 0:
            # First (deepest/anchor) element: place bottom at y=0 (seafloor)
            element_y = height_inches / 2
        else:
            # Use exact move distance calculation
            prev_element = sorted_elements[i - 1]
            move_distance = calculate_move_distance(
                element, prev_element, image_metadata, config
            )
            element_y = current_y_inches + move_distance

        positions.append(
            {"element": element, "y": element_y, "height_inches": height_inches}
        )

        current_y_inches = element_y + height_inches / 2

    return positions


def calculate_subplot_layout(
    positioned_elements: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    direction: str,
    center_x: float,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Use pre-calculated positions and adjust for left/right column placement."""
    if not positioned_elements:
        return {"elements": [], "center_x": center_x}

    y_limit_top = config.get("Y_LIMIT_TOP", 10.5) if config else 10.5
    print(f"calculate_subplot_layout: direction={direction}, center_x={center_x}")

    layout = {"elements": [], "center_x": center_x}

    # Check if we got pre-calculated positions or need to calculate them
    if (
        positioned_elements
        and isinstance(positioned_elements[0], dict)
        and "y" in positioned_elements[0]
    ):
        # Already have positions (calculated with bottom_up)
        positions = positioned_elements
    else:
        # Old format - need to extract elements and calculate positions
        elements = []
        for item in positioned_elements:
            if isinstance(item, dict) and "element" in item:
                elements.append(item["element"])
            else:
                elements.append(item)

        # Calculate positions using bottom_up
        positions = calculate_layout_positions(elements, image_metadata, config or {})

    # If this is the left column (top_down), shift entire column up
    y_shift = 0
    if direction == "top_down" and positions:
        # Check if this column contains an anchor element
        has_anchor = any(
            pos["element"].get("hardware_type") == "anchor_weight" for pos in positions
        )

        if has_anchor:
            # For anchor columns, keep anchor at seafloor (don't shift up)
            anchor_pos = next(
                pos
                for pos in positions
                if pos["element"].get("hardware_type") == "anchor_weight"
            )
            y_shift = -(
                anchor_pos["y"] - anchor_pos["height_inches"] / 2
            )  # Bottom of anchor at y=0
        else:
            # Find the top of the column
            max_y = max(pos["y"] + pos["height_inches"] / 2 for pos in positions)
            # Shift so top element is near Y_LIMIT_TOP
            y_shift = y_limit_top - max_y

    # Add positions with x coordinate and y shift
    for pos in positions:
        final_y = pos["y"] + y_shift
        label = pos["element"].get("label", pos["element"].get("name", "Unknown"))
        depth_or_pos = pos["element"].get(
            "depth", pos["element"].get("position", "N/A")
        )
        print(f"  Element: {label}, depth/pos: {depth_or_pos}, y: {final_y:.2f}")
        layout["elements"].append(
            {
                "element": pos["element"],
                "x": center_x,
                "y": final_y,
                "height_inches": pos["height_inches"],
            }
        )

    return layout


# === Hardware-specific functions ===


# Inline hardware drawn in the single and array diagrams (clamp instruments are always drawn).
KEEP_INLINE = {"recovery_line", "float", "release", "anchor_weight", "sediment_trap"}


def diagram_elements(enriched_config: dict[str, Any]) -> list[dict[str, Any]]:
    """Elements for the single and array diagrams: the kept inline hardware, then all clamp instruments."""
    elements = []
    for elem in enriched_config.get("inline", []):
        if elem.get("hardware_type", "") not in KEEP_INLINE:
            continue
        # HAB midpoint, so inline hardware sorts alongside the clamp instruments
        hab_mid = (elem.get("hab_bottom", 0) + elem.get("hab_top", 0)) / 2
        elements.append({**elem, "hab": hab_mid})
    elements.extend(enriched_config.get("clamp", []))
    return elements


REPEAT_STEP_M = 0.01


def expand_repeats(
    elements: list[dict[str, Any]], step_m: float = REPEAT_STEP_M
) -> list[dict[str, Any]]:
    """Expand ``repeat`` elements into copies, each tagged with its ``original_element_id``.

    Parameters
    ----------
    elements : list of dict
        Elements; ``repeat`` (default 1) is the number of copies.
    step_m : float, default 0.01
        Height (m) added to ``hab`` (from 0 when absent) for each copy after
        the first, so the spacing code sees the copies as distinct and uses
        the repeat spacing. The hardware diagram uses 0.

    Returns
    -------
    list of dict
        The copies, in order, each with ``original_element_id``; copies of a
        repeat also carry ``is_repeat`` and ``repeat_index``.

    """
    expanded = []
    for element_idx, elem in enumerate(elements):
        repeat_count = elem.get("repeat", 1)
        for ii in range(repeat_count):
            copy = elem.copy()
            copy["original_element_id"] = element_idx
            if repeat_count > 1:
                copy["is_repeat"] = True
                copy["repeat_index"] = ii
                if step_m:
                    copy["hab"] = elem.get("hab", 0) + ii * step_m
            expanded.append(copy)
    return expanded


def expand_repeats_hardware(elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expand repeats without a height step (deprecated).

    Use ``expand_repeats(elements, step_m=0)``; this name is removed in 0.4.0.

    Parameters
    ----------
    elements : list of dict
        Elements; ``repeat`` (default 1) is the number of copies.

    Returns
    -------
    list of dict
        The copies, as from ``expand_repeats(elements, step_m=0)``.

    """
    warnings.warn(
        "expand_repeats_hardware is deprecated and is removed in 0.4.0; use"
        " expand_repeats(elements, step_m=0)",
        DeprecationWarning,
        stacklevel=2,
    )
    return expand_repeats(elements, step_m=0)


def resolve_position(config: dict[str, Any]) -> tuple[Any, Any]:
    """Return the latitude and longitude to show for a mooring.

    The first present value is used, in the order seabed, deployment,
    planned, then plain ``latitude`` and ``longitude``; empty strings and
    None count as absent.

    Parameters
    ----------
    config : dict
        Mooring configuration.

    Returns
    -------
    tuple
        Latitude and longitude, each None when no key has a value.

    """
    prefixes = ("seabed_", "deployment_", "planned_", "")
    position = []
    for axis in ("latitude", "longitude"):
        values = [config.get(prefix + axis) for prefix in prefixes]
        position.append(next((vv for vv in values if vv not in (None, "")), None))
    return position[0], position[1]


def calculate_hardware_spacing(
    element: dict[str, Any], prev_element: dict[str, Any], config: dict[str, Any]
) -> float:
    """Calculate spacing between hardware elements - zero spacing except for glass spheres."""
    repeat_spacing_px = config["REPEAT_SPACING_PX"]

    # Check if these are from the same original element (same repeat group)
    current_orig_id = element.get("original_element_id")
    prev_orig_id = prev_element.get("original_element_id")
    same_repeat_group = current_orig_id is not None and current_orig_id == prev_orig_id

    # Give glass spheres some spacing, everything else gets zero spacing
    current_hardware_type = element.get("hardware_type", "")
    prev_hardware_type = prev_element.get("hardware_type", "")

    if same_repeat_group and current_hardware_type == "float":  # Glass spheres
        return repeat_spacing_px
    if current_hardware_type == "float" or prev_hardware_type == "float":
        return 10  # Small spacing around glass spheres
    return 0  # Zero spacing for all other hardware elements


def calculate_instrument_stack_height(
    instruments: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
) -> float:
    """Calculate total height needed for a stack of instruments using mooring spacing logic."""
    if not instruments:
        return 0.0

    scale_factor = config["SCALE_FACTOR"]
    image_dpi = config["IMAGE_DPI"]

    total_height = 0.0
    prev_instrument = None

    for instrument in instruments:
        # Get instrument image height
        img_file = instrument.get("image", "")
        if img_file and img_file in image_metadata:
            height_px = image_metadata[img_file]["height"]
            inst_height = (height_px * scale_factor) / image_dpi
        else:
            inst_height = 0.1

        # Add spacing if not first instrument
        if prev_instrument is not None:
            # Use mooring diagram spacing logic
            hab_diff = abs(instrument.get("hab", 0) - prev_instrument.get("hab", 0))

            if hab_diff <= config.get("INSTRUMENT_CLOSE_THRESHOLD_M", 5):
                spacing_px = config.get("INSTRUMENT_CLOSE_SPACING_PX", 50)
            else:
                spacing_px = config.get("INSTRUMENT_SPACING_PX", 200)

            spacing_inches = (spacing_px * scale_factor) / image_dpi
            total_height += spacing_inches

        total_height += inst_height
        prev_instrument = instrument

    return total_height


def get_hardware_plot_height(
    element: dict[str, Any], image_metadata: dict[str, Any], config: dict[str, Any]
) -> float:
    """Get plotting height for hardware element - use fixed height for ropes + instruments."""
    scale_factor = config["SCALE_FACTOR"]
    image_dpi = config["IMAGE_DPI"]

    hardware_type = element.get("hardware_type", "")

    # For rope elements, check if they have associated instruments
    if hardware_type == "rope":
        base_rope_height = 0.3  # Fixed base height for rope line

        # Find instruments associated with this rope
        rope_associations = element.get("rope_associations", [])
        associated_instruments = []

        # Match by position instead of object reference
        rope_position = element.get("position", "")
        for rope_info in rope_associations:
            rope_info_position = rope_info["element"].get("position", "")
            if rope_info_position == rope_position:
                associated_instruments = rope_info["instruments"]
                break

        # Calculate additional height needed for instruments
        if associated_instruments:
            instrument_height = calculate_instrument_stack_height(
                associated_instruments, image_metadata, config
            )
            # Add extra padding above and below instruments for visual spacing (symmetrical)
            top_padding = 0.4  # 0.4 inches of extra space above instruments
            bottom_padding = 0.4  # 0.4 inches of extra space below instruments
            return base_rope_height + instrument_height + top_padding + bottom_padding
        return base_rope_height

    if hardware_type == "chain":
        return 0.4  # Fixed 0.4 inch plotting height for chains

    # For other hardware, use image dimensions
    img_file = element.get("image", "")
    if img_file and img_file in image_metadata:
        height_px = image_metadata[img_file]["height"]
        return (height_px * scale_factor) / image_dpi
    return 0.1  # Default small height


def calculate_hardware_move_distance(
    current_element: dict[str, Any],
    prev_element: dict[str, Any],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
) -> float:
    """Calculate move distance for hardware elements with fixed rope/chain heights."""
    # Current and previous element heights using hardware-specific logic
    current_height_inches = get_hardware_plot_height(
        current_element, image_metadata, config
    )
    prev_height_inches = get_hardware_plot_height(prev_element, image_metadata, config)

    # Spacing between elements
    spacing_px = calculate_hardware_spacing(current_element, prev_element, config)
    spacing_inches = (spacing_px * config["SCALE_FACTOR"]) / config["IMAGE_DPI"]

    # Move distance is spacing plus half heights
    return spacing_inches + prev_height_inches / 2 + current_height_inches / 2
