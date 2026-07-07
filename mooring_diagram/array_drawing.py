#!/usr/bin/env python3
"""Array-specific drawing and visualization functions for mooring diagram generator."""

import os
from PIL import Image
from matplotlib.patches import Rectangle
from .coordinates import CoordConverter
from .tools import calculate_layout_positions

try:
    from importlib.resources import files
except ImportError:
    from importlib_resources import files


def get_element_image_path(image_filename):
    """Get the path to an element image file from the package resources."""
    try:
        # Try to use importlib.resources (Python 3.9+)
        element_files = files("mooring_diagram") / "elements"
        return str(element_files / image_filename)
    except:
        # Fallback to relative path for development
        import mooring_diagram

        package_dir = os.path.dirname(mooring_diagram.__file__)
        return os.path.join(package_dir, "elements", image_filename)


def parse_and_format_coordinate(coord_str, is_longitude=False):
    """Parse coordinate string and return in degrees/decimal minutes format

    Args:
        coord_str: Coordinate string - either decimal degrees (float/str) or already formatted
        is_longitude: True if this is longitude (affects formatting)

    Returns:
        str: Coordinate formatted as degrees and decimal minutes

    """
    if coord_str in [None, "N/A", ""]:
        return "N/A"

    # Try to parse as a number (decimal degrees)
    try:
        decimal_degrees = float(coord_str)
        if is_longitude:
            return CoordConverter.format_longitude_decmin(decimal_degrees)
        else:
            return CoordConverter.format_latitude_decmin(decimal_degrees)
    except (ValueError, TypeError):
        # Already formatted or invalid - return as is
        return str(coord_str)


def draw_array_mooring_line(ax, layout):
    """Draw mooring line for array display (from top of bottom element to bottom of top element)

    Args:
        ax: Matplotlib axis
        layout: Layout dict with elements and center_x

    """
    if not layout["elements"]:
        return

    center_x = layout["center_x"]

    # Find top and bottom elements
    bottom_element = min(
        layout["elements"], key=lambda x: x["y"] - x["height_inches"] / 2
    )
    top_element = max(layout["elements"], key=lambda x: x["y"] + x["height_inches"] / 2)

    # Line goes from top of bottom element to bottom of top element
    line_start_y = bottom_element["y"] + bottom_element["height_inches"] / 2
    line_end_y = top_element["y"] - top_element["height_inches"] / 2

    ax.plot(
        [center_x, center_x], [line_start_y, line_end_y], "k-", linewidth=0.5, zorder=0
    )


def place_array_images(ax, layout, image_metadata):
    """Place images for array display with appropriate scaling

    Reuses core image placement logic but with array-specific scaling
    """
    for item in layout["elements"]:
        element = item["element"]
        img_path = get_element_image_path(element["image"])

        if os.path.exists(img_path):
            # Load and display image
            img = Image.open(img_path)

            # Get original dimensions from metadata to maintain aspect ratio
            img_file = element["image"]
            if img_file in image_metadata:
                original_width = image_metadata[img_file]["width"]
                original_height = image_metadata[img_file]["height"]
                aspect_ratio = original_width / original_height

                # Calculate image bounds based on center position and desired height
                center_x = item["x"]
                center_y = item["y"]
                height_inches = item["height_inches"]
                width_inches = height_inches * aspect_ratio

                # Calculate exact bounds: [left, right, bottom, top]
                left = center_x - width_inches / 2
                right = center_x + width_inches / 2
                bottom = center_y - height_inches / 2
                top = center_y + height_inches / 2

                # Use imshow with exact extent for precise positioning
                ax.imshow(
                    img, extent=[left, right, bottom, top], aspect="equal", zorder=1
                )
            else:
                print(f"Warning: No metadata found for {img_file}")
        else:
            print(f"Warning: Image {img_path} not found")


def add_array_element_labels(
    ax, layout, vocab=None, label_offset=0.3, show_sample_interval=False
):
    """Add compact element labels for array display

    Args:
        ax: Matplotlib axis
        layout: Layout dict with positioned elements
        vocab: Vocabulary substitutions already applied
        label_offset: Distance to right of image center for labels

    """
    # Group elements by their original element ID to handle repeats
    element_groups = {}
    for item in layout["elements"]:
        element = item["element"]
        orig_id = element.get("original_element_id", "single")
        if orig_id not in element_groups:
            element_groups[orig_id] = []
        element_groups[orig_id].append(item)

    # Add element labels for each group (more compact than full diagrams)
    for group_items in element_groups.values():
        if len(group_items) == 1:
            item = group_items[0]
            element = item["element"]
            label_x = item["x"] + label_offset
            label_y = item["y"]
        else:
            min_y = min(item["y"] - item["height_inches"] / 2 for item in group_items)
            max_y = max(item["y"] + item["height_inches"] / 2 for item in group_items)
            element = group_items[0]["element"]
            label_x = group_items[0]["x"] + label_offset
            label_y = (min_y + max_y) / 2

        label_only = element.get("label") or ""
        raw_serial = str(element.get("serial", "n/a") or "n/a")
        if raw_serial.lower() != "n/a" and raw_serial != "0000":
            serial_str = raw_serial
            if show_sample_interval:
                rate = element.get("sample_interval_seconds")
                if rate is not None:
                    serial_str = f"{serial_str} ({rate})"
        elif raw_serial.lower() != "n/a":
            serial_str = "_______"
        else:
            serial_str = ""

        combined = f"{label_only}  {serial_str}" if serial_str else label_only

        if len(combined) > 20 and serial_str:
            ax.text(
                label_x,
                label_y,
                label_only,
                horizontalalignment="left",
                verticalalignment="bottom",
                fontsize=8,
                color="black",
            )
            ax.text(
                label_x,
                label_y,
                serial_str,
                horizontalalignment="left",
                verticalalignment="top",
                fontsize=8,
                color="black",
            )
        else:
            ax.text(
                label_x,
                label_y,
                combined,
                horizontalalignment="left",
                verticalalignment="center",
                fontsize=8,
                color="black",
            )


def add_array_depth_labels(ax, layout, label_offset=0.3, use_hab=True, waterdepth=None):
    """Add depth/HAB labels for array display (left side)

    More compact than individual mooring diagrams
    """
    # Group elements by their original element ID to handle repeats
    element_groups = {}
    for item in layout["elements"]:
        element = item["element"]
        orig_id = element.get("original_element_id", "single")
        if orig_id not in element_groups:
            element_groups[orig_id] = []
        element_groups[orig_id].append(item)

    # Add depth labels for each group
    for group_items in element_groups.values():

        def _hab_or_depth(element):
            hab = element.get("hab")
            if not use_hab:
                # Prefer explicit depth field; otherwise compute from waterdepth - hab
                if element.get("depth") is not None:
                    return round(abs(element["depth"]))
                if hab is not None and isinstance(waterdepth, (int, float)):
                    return round(waterdepth - hab)
            val = hab if hab is not None else element.get("depth", 0)
            return round(abs(val))

        if len(group_items) == 1:
            item = group_items[0]
            depth_text = str(_hab_or_depth(item["element"]))
            label_x = item["x"] - label_offset
            label_y = item["y"]
        else:
            min_y = min(item["y"] - item["height_inches"] / 2 for item in group_items)
            max_y = max(item["y"] + item["height_inches"] / 2 for item in group_items)
            middle_y = (min_y + max_y) / 2

            depth_text = str(_hab_or_depth(group_items[0]["element"]))
            label_x = group_items[0]["x"] - label_offset
            label_y = middle_y

        # Add compact depth label
        ax.text(
            label_x,
            label_y,
            depth_text,
            horizontalalignment="right",
            verticalalignment="center",
            fontsize=7,
            color="gray",
        )


def count_instruments_by_type(elements):
    """Count instruments by type from element labels and instrument fields.

    Args:
        elements: List of mooring elements with 'label' and 'instrument' fields

    Returns:
        Dict with instrument counts keyed by type: MC, Aqd, TR, ADCP

    Note:
        ADCP detection checks the ``instrument`` field first (most robust), then
        falls back to substring matching on ``label``.  MC, Aqd, and TR are
        detected by label matching only, so counts depend on vocabulary
        substitutions having been applied and on the user-defined label values.
        If label-based counts are unreliable for your cruise, consider setting
        ``instrument: ADCP`` (or similar) explicitly in the YAML so detection
        does not depend on the label string.

    """
    counts = {"MC": 0, "Aqd": 0, "TR": 0, "ADCP": 0}

    for element in elements:
        label = (element.get("label") or "").strip()
        instrument = (element.get("instrument") or "").strip()

        # Count ADCPs based on instrument field or WH75 label
        if instrument == "ADCP" or "ADCP" in label or "WH75" in label:
            counts["ADCP"] += 1
        # Count other instruments based on label content (after vocabulary substitution)
        elif "MC" in label or label.startswith("SM"):
            counts["MC"] += 1
        elif "Aqd" in label:
            counts["Aqd"] += 1
        elif "TR" in label or label.startswith("TR") or label.startswith("soloT"):
            counts["TR"] += 1

    return counts


def add_array_metadata_table(ax, config, elements, x_center, y_bottom, table_width=1.8):
    """Add compact metadata table below each mooring with instrument summary

    Args:
        ax: Matplotlib axis
        config: Mooring configuration dict
        elements: List of mooring elements for instrument counting
        x_center: X position for center of table
        y_bottom: Y position for bottom of table
        table_width: Width of metadata table

    """
    # Extract key metadata
    mooring_name = config.get("name", "Unknown")
    waterdepth = config.get("waterdepth", "N/A")
    latitude = config.get(
        "seabed_latitude",
        config.get("deployment_latitude", config.get("latitude", "N/A")),
    )
    longitude = config.get(
        "seabed_longitude",
        config.get("deployment_longitude", config.get("longitude", "N/A")),
    )

    # Count instruments
    instrument_counts = count_instruments_by_type(elements)

    # Table positioning (same height with more compressed rows)
    table_height = 1.2
    left = x_center - table_width / 2
    right = x_center + table_width / 2
    top = y_bottom
    bottom = y_bottom - table_height

    # Add background rectangle
    rect = Rectangle(
        (left, bottom),
        table_width,
        table_height,
        facecolor="white",
        edgecolor="black",
        linewidth=1,
        zorder=10,
    )
    ax.add_patch(rect)

    # Add table content with 6 rows (combining some content)
    row_height = table_height / 6

    # Row 1: Mooring name
    ax.text(
        x_center,
        top - row_height / 2,
        mooring_name.replace("_", "-"),
        fontsize=9,
        fontweight="bold",
        color="black",
        horizontalalignment="center",
        verticalalignment="center",
        zorder=20,
    )

    # Row 2: Water depth
    ax.text(
        x_center,
        top - 1.5 * row_height,
        f"{waterdepth}m",
        fontsize=8,
        color="black",
        horizontalalignment="center",
        verticalalignment="center",
        zorder=20,
    )

    # Row 3: Coordinates (lat and lon on same row) - convert to degrees/decimal minutes
    lat_formatted = parse_and_format_coordinate(latitude, is_longitude=False)
    lon_formatted = parse_and_format_coordinate(longitude, is_longitude=True)
    coord_text = f"{lat_formatted} / {lon_formatted}"
    ax.text(
        x_center,
        top - 2.5 * row_height,
        coord_text,
        fontsize=7,
        color="black",
        horizontalalignment="center",
        verticalalignment="center",
        zorder=20,
    )

    # Rows 4-5: Instrument summary (2 columns, 2 rows)
    col_width = table_width / 2
    left_col_x = x_center - col_width / 2
    right_col_x = x_center + col_width / 2

    # Row 4: MC and Aqd counts
    ax.text(
        left_col_x,
        top - 3.5 * row_height,
        f"MC: {instrument_counts['MC']}",
        fontsize=8,
        color="black",
        horizontalalignment="center",
        verticalalignment="center",
        zorder=20,
    )
    ax.text(
        right_col_x,
        top - 3.5 * row_height,
        f"Aqd: {instrument_counts['Aqd']}",
        fontsize=8,
        color="black",
        horizontalalignment="center",
        verticalalignment="center",
        zorder=20,
    )

    # Row 5: TR and ADCP counts
    ax.text(
        left_col_x,
        top - 4.5 * row_height,
        f"TR: {instrument_counts['TR']}",
        fontsize=8,
        color="black",
        horizontalalignment="center",
        verticalalignment="center",
        zorder=20,
    )
    ax.text(
        right_col_x,
        top - 4.5 * row_height,
        f"ADCP: {instrument_counts['ADCP']}",
        fontsize=8,
        color="black",
        horizontalalignment="center",
        verticalalignment="center",
        zorder=20,
    )

    # Row 6: Anchor wet weight - find anchor element
    anchor_wet = None
    for element in elements:
        if (element.get("label") or "").lower() == "anchor":
            anchor_wet = element.get("anchor_wet")
            break

    anchor_text = (
        f"Anchor (wet): {anchor_wet}kg" if anchor_wet else "Anchor (wet): _______"
    )
    ax.text(
        x_center,
        top - 5.5 * row_height,
        anchor_text,
        fontsize=8,
        color="black",
        horizontalalignment="center",
        verticalalignment="center",
        zorder=20,
    )


def draw_array_mooring(ax, mooring_data, x_center, image_metadata, config, y_bottom=0):
    """Draw complete mooring for array display

    Args:
        ax: Matplotlib axis
        mooring_data: Processed mooring data from prepare_mooring_for_array()
        x_center: X position for center of this mooring
        image_metadata: Image dimension data
        config: Configuration parameters
        y_bottom: Y coordinate for bottom alignment of all moorings

    Returns:
        Dict with layout information and dimensions

    """
    elements = mooring_data["elements"]
    if not elements:
        return {"elements": [], "center_x": x_center}

    # Calculate positions using standard layout function
    # Map array config keys to standard config keys for compatibility
    layout_config = config.copy()
    layout_config["SCALE_FACTOR"] = config["ARRAY_SCALE_FACTOR"]
    layout_config["SPACING_PX"] = config["ARRAY_SPACING_PX"]
    layout_config["CLOSE_SPACING_PX"] = config["ARRAY_CLOSE_SPACING_PX"]
    layout_config["REPEAT_SPACING_PX"] = config["ARRAY_REPEAT_SPACING_PX"]
    # CLOSE_THRESHOLD_M already exists in config

    # Apply per-mooring plot_config overrides
    plot_config_overrides = mooring_data.get("plot_config", [])
    for override in plot_config_overrides:
        for key, value in override.items():
            if key == "ARRAY_SPACING_PX":
                layout_config["SPACING_PX"] = value
            elif key == "ARRAY_CLOSE_SPACING_PX":
                layout_config["CLOSE_SPACING_PX"] = value
            elif key == "ARRAY_REPEAT_SPACING_PX":
                layout_config["REPEAT_SPACING_PX"] = value
            elif key == "ARRAY_SCALE_FACTOR":
                layout_config["SCALE_FACTOR"] = value
            else:
                # For other parameters, use as-is
                layout_config[key] = value

    positions = calculate_layout_positions(elements, image_metadata, layout_config)

    # Create layout structure
    layout = {"elements": [], "center_x": x_center}

    # Find the bottom-most point to align all moorings
    if positions:
        min_y = min(pos["y"] - pos["height_inches"] / 2 for pos in positions)
        y_offset = y_bottom - min_y  # Shift to align bottoms
    else:
        y_offset = 0

    # Add positions with x coordinate and y alignment
    for pos in positions:
        layout["elements"].append(
            {
                "element": pos["element"],
                "x": x_center,
                "y": pos["y"] + y_offset,
                "height_inches": pos["height_inches"],
            }
        )

    # Draw mooring components
    draw_array_mooring_line(ax, layout)
    place_array_images(ax, layout, image_metadata)
    add_array_element_labels(
        ax,
        layout,
        mooring_data.get("vocab"),
        show_sample_interval=config.get("SHOW_SAMPLE_INTERVAL", False),
    )
    add_array_depth_labels(
        ax,
        layout,
        use_hab=config.get("USE_HAB", True),
        waterdepth=mooring_data["config"].get("waterdepth"),
    )

    # Add metadata table below mooring (in negative space)
    metadata_y = -0.2  # In negative y space below the anchor
    add_array_metadata_table(
        ax, mooring_data["config"], mooring_data["elements"], x_center, metadata_y
    )

    return layout
