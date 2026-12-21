#!/usr/bin/env python3
"""Array-specific drawing and visualization functions for mooring diagram generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from matplotlib.axes import Axes
from matplotlib.patches import Rectangle
from PIL import Image

from .coordinates import CoordConverter
from .tools import calculate_layout_positions

try:
    from importlib.resources import files
except ImportError:
    from importlib_resources import files


def get_element_image_path(image_filename: str) -> str:
    """Get the path to an element image file from the package resources."""
    try:
        element_files = files(__package__) / "elements"
        return str(element_files / image_filename)
    except Exception:  # noqa: BLE001 — importlib.resources raises different errors across Python versions
        return str(Path(__file__).resolve().parent / "elements" / image_filename)


def parse_and_format_coordinate(
    coord_str: str | float | None, is_longitude: bool = False
) -> str:
    """Parse coordinate string and return in degrees/decimal minutes format.

    Parameters
    ----------
    coord_str : str, float or None
        Decimal degrees (as a number or a string), or an already formatted coordinate.
    is_longitude : bool, default False
        Format as longitude (E/W) rather than latitude (N/S).

    Returns
    -------
    str
        Degrees and decimal minutes; ``N/A`` for None or empty input; other non-numeric input unchanged.

    """
    if coord_str in [None, "N/A", ""]:
        return "N/A"

    # Try to parse as a number (decimal degrees)
    try:
        decimal_degrees = float(coord_str)
        if is_longitude:
            return CoordConverter.format_longitude_decmin(decimal_degrees)
        return CoordConverter.format_latitude_decmin(decimal_degrees)
    except (ValueError, TypeError):
        # Already formatted or invalid - return as is
        return str(coord_str)


def draw_array_mooring_line(ax: Axes, layout: dict[str, Any]) -> None:
    """Draw mooring line for array display (from top of bottom element to bottom of top element).

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        Axes to draw on.
    layout : dict
        Layout with ``elements`` (positioned elements) and ``center_x``.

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


def place_array_images(
    ax: Axes, layout: dict[str, Any], image_metadata: dict[str, Any]
) -> None:
    """Place images for array display with appropriate scaling.

    Reuses core image placement logic but with array-specific scaling
    """
    for item in layout["elements"]:
        element = item["element"]
        img_path = get_element_image_path(element["image"])

        if Path(img_path).exists():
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
    ax: Axes,
    layout: dict[str, Any],
    vocab: list[dict[str, str]] | None = None,  # noqa: ARG001 (vocab reserved for future use)
    label_offset: float = 0.3,
    show_sample_interval: bool = False,
) -> None:
    """Add compact element labels for array display.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        Axes to draw on.
    layout : dict
        Layout with ``elements`` (positioned elements) and ``center_x``.
    vocab : list of dict, optional
        Not used: substitutions are applied to the labels beforehand.
    label_offset : float, default 0.3
        Distance in inches from the image centre to the label.
    show_sample_interval : bool, default False
        Append the sample interval in seconds to serial numbers.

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


def add_array_depth_labels(
    ax: Axes,
    layout: dict[str, Any],
    label_offset: float = 0.3,
    use_hab: bool = True,
    waterdepth: float | str | None = None,
) -> None:
    """Add depth/HAB labels for array display (left side).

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

        def _hab_or_depth(element: dict[str, Any]) -> int:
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


def count_instruments_by_type(elements: list[dict[str, Any]]) -> dict[str, int]:
    """Count instruments by type from element labels and instrument fields.

    Parameters
    ----------
    elements : list of dict
        Mooring elements with ``label`` and ``instrument`` fields.

    Returns
    -------
    dict of str to int
        Instrument counts keyed by type: ``MC``, ``Aqd``, ``TR``, ``ADCP``.

    Notes
    -----
    ADCP detection checks the ``instrument`` field first, then falls back to
    substring matching on ``label``.  MC, Aqd, and TR are detected by label
    matching only, so counts depend on vocabulary substitutions having been
    applied and on the user-defined label values.  If label-based counts are
    unreliable for your cruise, set ``instrument: ADCP`` (or similar) explicitly
    in the YAML so detection does not depend on the label string.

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
        elif "TR" in label or label.startswith(("TR", "soloT")):
            counts["TR"] += 1

    return counts


def add_array_metadata_table(
    ax: Axes,
    config: dict[str, Any],
    elements: list[dict[str, Any]],
    x_center: float,
    y_bottom: float,
    table_width: float = 1.8,
) -> None:
    """Add compact metadata table below each mooring with instrument summary.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        Axes to draw on.
    config : dict
        Mooring configuration (name, water depth, position).
    elements : list of dict
        Mooring elements, for the instrument counts.
    x_center : float
        X position of the table centre, in inches.
    y_bottom : float
        Y position of the table bottom, in inches.
    table_width : float, default 1.8
        Table width in inches.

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


def draw_array_mooring(
    ax: Axes,
    mooring_data: dict[str, Any],
    x_center: float,
    image_metadata: dict[str, Any],
    config: dict[str, Any],
    y_bottom: float = 0,
) -> dict[str, Any]:
    """Draw complete mooring for array display.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        Axes to draw on.
    mooring_data : dict
        One mooring as prepared by :func:`moordiag.array.generate_array_diagram`:
        ``elements``, ``config``, ``vocab``, ``plot_config`` and others.
    x_center : float
        X position of this mooring's centre, in inches.
    image_metadata : dict
        Image sizes from ``images.yaml``, keyed by file name.
    config : dict
        Array layout configuration (``ARRAY_*`` spacing and scale keys).
    y_bottom : float, default 0
        Y position the bottom of each mooring is aligned to, in inches.

    Returns
    -------
    dict
        Layout with ``elements`` (positioned elements) and ``center_x``.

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
