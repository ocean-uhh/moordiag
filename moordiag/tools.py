#!/usr/bin/env python3
"""Calculation and data processing tools for mooring diagram generator."""

from __future__ import annotations

import logging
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


def validate_mooring_config(config: object) -> None:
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
    direction: str = "bottom_up",  # noqa: ARG001  # reserved for future layout modes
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


def calculate_plotted_height(
    elements: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
) -> float:
    """Calculate height span from layout positions using bottom_up (standard)."""
    # Check if elements are already expanded (have original_element_id)
    # If so, don't expand again to avoid double-expansion
    if (
        elements
        and hasattr(elements[0], "get")
        and "original_element_id" in elements[0]
    ):
        # Elements are already expanded, calculate positions directly
        use_hab = config.get("USE_HAB", False)
        sorted_elements = sort_elements_by_depth(elements, use_hab)
        positions = []

        scale_factor = config["SCALE_FACTOR"]
        image_dpi = config["IMAGE_DPI"]
        current_y_inches = 0.0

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
                element_y = height_inches / 2
            else:
                prev_element = sorted_elements[i - 1]
                if config.get("HARDWARE_MODE"):
                    move_distance = calculate_hardware_move_distance(
                        element, prev_element, image_metadata, config
                    )
                else:
                    move_distance = calculate_move_distance(
                        element, prev_element, image_metadata, config
                    )
                element_y = current_y_inches + move_distance

            positions.append(
                {"element": element, "y": element_y, "height_inches": height_inches}
            )

            current_y_inches = element_y + height_inches / 2
    else:
        # Elements are not expanded, use appropriate layout calculation
        if config.get("HARDWARE_MODE"):
            positions = calculate_layout_positions_hardware(
                elements, image_metadata, config
            )
        else:
            positions = calculate_layout_positions(
                elements, image_metadata, config, direction="bottom_up"
            )

    if not positions:
        return 0

    # Calculate total height span
    max_y = max(pos["y"] + pos["height_inches"] / 2 for pos in positions)
    min_y = min(pos["y"] - pos["height_inches"] / 2 for pos in positions)

    return max_y - min_y


def group_elements_for_splitting(
    elements: list[dict[str, Any]],
) -> list[list[dict[str, Any]]]:
    """Group elements by their original element ID to keep repeat groups together."""
    element_groups = []
    current_group = []
    prev_orig_id = None

    for item in elements:
        orig_id = item["element"].get("original_element_id")

        if prev_orig_id is not None and orig_id != prev_orig_id:
            element_groups.append(current_group)
            current_group = [item]
        else:
            current_group.append(item)

        prev_orig_id = orig_id

    if current_group:
        element_groups.append(current_group)

    return element_groups


def find_column_breaks_with_positions(
    elements: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
    column_height_limit: float,
) -> list[list[dict[str, Any]]]:
    """Find where to break elements into columns and return with calculated positions."""
    if not elements:
        return []

    # First group elements to keep repeat groups together
    element_groups = group_elements_for_splitting(elements)

    breaks = []
    current_break = []

    for group in element_groups:
        # Calculate height of current break + this group
        current_elements = [item["element"] for item in current_break]
        group_elements = [item["element"] for item in group]
        test_elements = current_elements + group_elements
        test_height = calculate_plotted_height(test_elements, image_metadata, config)

        if test_height <= column_height_limit:
            # Group fits, add entire group to current break
            current_break.extend(group)
        else:
            # Group doesn't fit, start new break with this group
            if current_break:
                # Calculate positions for this break and add to breaks (always bottom_up for splitting)
                current_elements = [item["element"] for item in current_break]
                positions = calculate_layout_positions(
                    current_elements, image_metadata, config, direction="bottom_up"
                )
                breaks.append(positions)
            current_break = list(group)  # Start new break with this group

    # Add final break with positions
    if current_break:
        current_elements = [item["element"] for item in current_break]
        positions = calculate_layout_positions(
            current_elements, image_metadata, config, direction="bottom_up"
        )
        breaks.append(positions)

    return breaks


def split_elements_into_pages(
    layout_elements: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Split elements into multiple pages based on actual height calculations."""
    use_hab = config.get("USE_HAB", False)

    # Sort elements based on HAB or depth mode using consistent logic
    # Create a list with index mapping to maintain layout structure
    indexed_elements = [(i, x["element"]) for i, x in enumerate(layout_elements)]

    def sort_key_with_index(item: tuple[int, dict[str, Any]]) -> tuple[float, int]:
        index, element = item
        pos_value = get_element_position_value(element, use_hab)
        position = int(element.get("position", 0))

        if use_hab:
            # For HAB: sort from low to high HAB (bottom to top)
            # For same HAB, lower position numbers should appear higher on diagram
            return (pos_value, -position)
        # For depth: sort by depth (deep to shallow for top-to-bottom display)
        # For same depth, lower position numbers should appear higher on diagram
        return (pos_value, position)

    if use_hab:
        sorted_indexed = sorted(indexed_elements, key=sort_key_with_index)
    else:
        sorted_indexed = sorted(indexed_elements, key=sort_key_with_index, reverse=True)

    # Rebuild sorted_elements using original indices
    sorted_elements = [layout_elements[index] for index, _ in sorted_indexed]

    # Available height per column (leaving space for extensions, margins, and metadata box)
    # Metadata box occupies space from -1.3 to -0.5 (height of 0.8 inches)
    metadata_box_height = 0.8
    safe_bottom_margin = max(
        0.5, metadata_box_height + 0.2
    )  # At least 0.2" clearance above metadata box
    base_limit = config["Y_LIMIT_TOP"] - config["Y_LIMIT_BOTTOM"] - safe_bottom_margin
    column_height_limit = base_limit + 4.5  # Add 4.5" to try for better consolidation
    # column_height_limit = config['Y_LIMIT_TOP'] - config['Y_LIMIT_BOTTOM'] - safe_bottom_margin
    print(f'Column height limit: {column_height_limit:.2f}"')

    # Find all column breaks with calculated positions
    column_positions = find_column_breaks_with_positions(
        sorted_elements, image_metadata, config, column_height_limit
    )
    print(f"Found {len(column_positions)} columns needed")

    for i, positions in enumerate(column_positions):
        max_y = (
            max(pos["y"] + pos["height_inches"] / 2 for pos in positions)
            if positions
            else 0
        )
        min_y = (
            min(pos["y"] - pos["height_inches"] / 2 for pos in positions)
            if positions
            else 0
        )
        height = max_y - min_y
        print(f'  Column {i + 1}: {len(positions)} elements, height {height:.2f}"')

    # Group columns into pages (2 columns per page)
    # Note: For proper anchor placement, we need to ensure anchor (deepest elements) end up on right column of last page
    pages = []

    # For hardware diagrams, reverse the column order since position-based sorting puts anchor elements first
    if config.get("HARDWARE_MODE"):
        column_positions.reverse()

    for i in range(0, len(column_positions), 2):
        # Assign columns based on position in the list
        # Later columns contain deeper elements, so they should go to the right
        left_positions = column_positions[i]  # First column of pair - goes to LEFT
        right_positions = (
            column_positions[i + 1] if i + 1 < len(column_positions) else []
        )  # Second column of pair - goes to RIGHT

        # Safety check: prevent severe imbalances that cause overlapping (hardware diagrams only)
        if config.get("HARDWARE_MODE"):
            max_elements_per_column = 20  # Reasonable limit
            if (
                len(left_positions) > max_elements_per_column
                or len(right_positions) > max_elements_per_column
            ):
                print(
                    f"WARNING: Column imbalance detected - Left: {len(left_positions)}, Right: {len(right_positions)}"
                )
                print(
                    "This may cause overlapping columns. Consider adjusting manual breaks."
                )

            # If left column is empty but right column is huge, redistribute
            if (
                len(left_positions) == 0
                and len(right_positions) > max_elements_per_column
            ):
                # Move half of right elements to left
                split_point = len(right_positions) // 2
                left_positions = right_positions[split_point:]
                right_positions = right_positions[:split_point]
                print(
                    f"Auto-redistributed: Left: {len(left_positions)}, Right: {len(right_positions)}"
                )

        # Reverse left elements so they display shallow to deep (top to bottom)
        left_positions.reverse()

        pages.append(
            {
                "left": left_positions,
                "right": right_positions,
                "has_anchor": False,  # Will be set after all pages are created
            }
        )

    # Set anchor flag on the last page (where deepest elements should be)
    if pages:
        pages[-1]["has_anchor"] = True

    print(f"Created {len(pages)} pages")
    for i, page in enumerate(pages):
        print(
            f"  Page {i + 1}: {len(page['left'])} left, {len(page['right'])} right, has_anchor: {page['has_anchor']}"
        )

    # DEBUG: Compare breaking heights vs final positioning heights
    print("\nDEBUG - Height Comparison:")
    for i, positions in enumerate(column_positions):
        if positions:
            # Calculate height using final positioning logic (what we actually get)
            max_y = max(pos["y"] + pos["height_inches"] / 2 for pos in positions)
            min_y = min(pos["y"] - pos["height_inches"] / 2 for pos in positions)
            final_height = max_y - min_y

            # Calculate height using breaking algorithm logic (what breaking used to decide)
            elements = [pos["element"] for pos in positions]
            breaking_height = calculate_plotted_height(elements, image_metadata, config)

            print(
                f'  Column {i + 1}: Breaking calc: {breaking_height:.2f}", Final calc: {final_height:.2f}", Diff: {final_height - breaking_height:+.2f}"'
            )

    return pages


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
        positions = calculate_layout_positions(
            elements, image_metadata, config or {}, direction="bottom_up"
        )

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


def expand_repeats_hardware(elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expand hardware elements that have 'repeat' field into multiple elements."""
    expanded = []
    for orig_index, element in enumerate(elements):
        repeat_count = element.get("repeat", 1)
        for i in range(repeat_count):
            expanded_element = element.copy()
            if repeat_count > 1:
                expanded_element["is_repeat"] = True
                expanded_element["repeat_index"] = i
                expanded_element["original_element_id"] = orig_index
            else:
                expanded_element["original_element_id"] = orig_index
            expanded.append(expanded_element)
    return expanded


def sort_elements_by_position(elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort hardware elements by position number (inline first, then clamp)."""
    return sorted(
        elements,
        key=lambda x: (
            x.get("element_type")
            == "clamp",  # inline elements (False) before clamp (True)
            int(x.get("position", 0)),
        ),
    )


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


def calculate_layout_positions_hardware(
    elements: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Calculate layout positions for hardware elements."""
    if not elements:
        return []

    # Sort by position (elements should already be expanded)
    sorted_elements = sort_elements_by_position(elements)
    current_y_inches = 0.0
    positions = []

    for i, element in enumerate(sorted_elements):
        # Use hardware-specific height calculation
        height_inches = get_hardware_plot_height(element, image_metadata, config)

        # Special case: anchor always goes at seafloor level (y=0)
        if element.get("hardware_type") == "anchor_weight":
            element_y = height_inches / 2  # Bottom of anchor at y=0
        elif i == 0:
            # First element: center at half-height above y=0
            element_y = height_inches / 2
        else:
            # Use hardware move distance calculation from previous element
            prev_element = sorted_elements[i - 1]
            move_distance = calculate_hardware_move_distance(
                element, prev_element, image_metadata, config
            )
            element_y = current_y_inches + move_distance

        positions.append(
            {"element": element, "y": element_y, "height_inches": height_inches}
        )

        current_y_inches = element_y + height_inches / 2

    return positions
