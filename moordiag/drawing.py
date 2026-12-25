#!/usr/bin/env python3
"""Drawing and visualization functions for mooring diagram generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from matplotlib.axes import Axes
from matplotlib.patches import Rectangle
from PIL import Image

from .coordinates import CoordConverter


def get_element_image_path(image_filename: str) -> str:
    """Path to an element image in the package's ``elements`` folder."""
    return str(Path(__file__).resolve().parent / "elements" / image_filename)


def draw_mooring_line(
    ax: Axes,
    layout: dict[str, Any],
    is_anchor_column: bool = False,
    is_topmost_column: bool = False,
    config: dict[str, Any] | None = None,
) -> None:
    """Draw the continuous mooring line behind all images with appropriate extensions."""
    if not layout["elements"]:
        return

    # Find the vertical extent of all images
    top_y = max(item["y"] + item["height_inches"] / 2 for item in layout["elements"])
    bottom_y = min(item["y"] - item["height_inches"] / 2 for item in layout["elements"])

    center_x = layout["center_x"]

    # Extension distance
    extension = 0.3
    extended_top = top_y + extension

    if is_anchor_column:
        # Right column (anchor): For hardware diagrams, don't draw line above anchor
        # The anchor is the bottom of the mooring, no need for extension line
        if config and config.get("HARDWARE_MODE", False):
            pass  # Don't draw any line above anchor in hardware mode
        else:
            # Non-hardware diagrams: draw from top of anchor to bottom of top element
            bottom_element = min(
                layout["elements"], key=lambda x: x["y"] - x["height_inches"] / 2
            )
            bottom_element_top = (
                bottom_element["y"] + bottom_element["height_inches"] / 2
            )
            top_element = max(
                layout["elements"], key=lambda x: x["y"] + x["height_inches"] / 2
            )
            top_element_bottom = top_element["y"] - top_element["height_inches"] / 2
            ax.plot(
                [center_x, center_x],
                [bottom_element_top, top_element_bottom],
                "k-",
                linewidth=0.5,
                zorder=0,
            )
    else:
        # Left column behavior depends on whether it's the topmost column
        extended_bottom = bottom_y - extension

        # Check if there's an anchor in this layout - if so, don't extend below it
        has_anchor_in_layout = any(
            element.get("hardware_type") == "anchor_weight"
            for element in layout["elements"]
        )
        if has_anchor_in_layout:
            # Find the anchor and use its bottom as the limit
            anchor_elements = [
                element
                for element in layout["elements"]
                if element.get("hardware_type") == "anchor_weight"
            ]
            if anchor_elements:
                anchor = anchor_elements[0]  # Take the first anchor if multiple
                anchor_bottom = anchor["y"] - anchor["height_inches"] / 2
                extended_bottom = max(
                    extended_bottom, anchor_bottom
                )  # Don't go below anchor

        if is_topmost_column:
            # Topmost column: don't draw any line above the topmost element
            # Only draw from bottom extension to the bottom of the topmost element
            top_element = max(
                layout["elements"], key=lambda x: x["y"] + x["height_inches"] / 2
            )
            top_element_bottom = top_element["y"] - top_element["height_inches"] / 2

            # Only draw if there are multiple elements - if only one element, draw no line above it
            if len(layout["elements"]) > 1:
                ax.plot(
                    [center_x, center_x],
                    [extended_bottom, top_element_bottom],
                    "k-",
                    linewidth=0.5,
                    zorder=0,
                )
            # If only one element on the topmost page, draw no mooring line at all
        else:
            # Continuation column: extend both above and below
            ax.plot(
                [center_x, center_x],
                [extended_bottom, extended_top],
                "k-",
                linewidth=0.5,
                zorder=0,
            )


def add_element_labels(  # noqa: C901  # to be split in its own branch (diagram layout depends on it)
    ax: Axes, layout: dict[str, Any], show_sample_interval: bool = False
) -> None:
    """Add element labels to the right of each image or repeat group."""
    # Group elements by their original element ID to handle repeats
    element_groups = {}
    for item in layout["elements"]:
        element = item["element"]
        orig_id = element.get("original_element_id", "single")
        if orig_id not in element_groups:
            element_groups[orig_id] = []
        element_groups[orig_id].append(item)

    # Add element labels for each group
    for group_items in element_groups.values():
        if len(group_items) == 1:
            # Single element - label at its center
            item = group_items[0]
            element = item["element"]
            label_text = element.get("label") or ""

            # For rope elements, add length in parentheses
            hardware_type = element.get("hardware_type", "")
            if hardware_type == "rope" and label_text:
                length = element.get("length", 0)
                label_text += f" ({length}m)"

            # Add serial number if it's not 'n/a' or '0000'
            serial = str(element.get("serial", "n/a") or "n/a")
            if (
                show_sample_interval
                and serial
                and serial.lower() not in ("n/a", "0000")
            ):
                rate = element.get("sample_interval_seconds")
                if rate is not None:
                    serial = f"{serial} ({rate})"
            if serial and serial.lower() != "n/a" and serial != "0000":
                label_text += f"  {serial}"
            elif serial and serial.lower() != "n/a":
                label_text += "  _______"

            right_shift = 0.5
            label_x = item["x"] + right_shift  # 0.5 inches to the right

            # For rope elements, position label near top of rope but slightly lower
            if hardware_type == "rope":
                label_y = (
                    item["y"] + item["height_inches"] / 2 - 0.2
                )  # Near top but 0.2" lower
            else:
                label_y = item["y"]  # Center for other elements
        else:
            # Repeat group - label at middle of the group
            min_y = min(item["y"] - item["height_inches"] / 2 for item in group_items)
            max_y = max(item["y"] + item["height_inches"] / 2 for item in group_items)
            middle_y = (min_y + max_y) / 2

            element = group_items[0]["element"]
            label_text = element.get("label") or ""

            # For rope elements, add length in parentheses
            hardware_type = element.get("hardware_type", "")
            if hardware_type == "rope" and label_text:
                length = element.get("length", 0)
                label_text += f" ({length}m)"

            # Add serial number if it's not 'n/a' or '0000'
            serial = str(element.get("serial", "n/a") or "n/a")
            if (
                show_sample_interval
                and serial
                and serial.lower() not in ("n/a", "0000")
            ):
                rate = element.get("sample_interval_seconds")
                if rate is not None:
                    serial = f"{serial} ({rate})"
            if serial and serial.lower() != "n/a" and serial != "0000":
                label_text += f"  {serial}"
            elif serial and serial.lower() != "n/a":
                label_text += "  _______"

            label_x = group_items[0]["x"] + 0.5  # 0.5 inches to the right

            # Rope labels sit 0.2" below the top of the rope; others at the middle.
            label_y = max_y - 0.2 if hardware_type == "rope" else middle_y

        if not (label_text or "").strip():
            continue

        # Add text label (blue for ropes, black for others)
        element = group_items[0]["element"] if len(group_items) > 1 else item["element"]
        text_color = "blue" if element.get("hardware_type") == "rope" else "black"

        ax.text(
            label_x,
            label_y,
            label_text,
            horizontalalignment="left",
            verticalalignment="center",
            fontsize=8,
            color=text_color,
        )


def element_height_above_bottom(element: dict[str, Any]) -> float | None:
    """Return an element's height above the bottom, in metres.

    Parameters
    ----------
    element : dict
        Mooring element; inline elements carry ``hab_bottom``, clamped
        instruments ``hab``.

    Returns
    -------
    float or None
        ``hab_bottom``, else ``hab``, else ``cumulative_height``; None when
        the element has none of them.

    """
    for key in ("hab_bottom", "hab", "cumulative_height"):
        if element.get(key) is not None:
            return float(element[key])
    return None


def depth_label(  # noqa: C901  # to be split in its own branch (diagram layout depends on it)
    element: dict[str, Any], use_hab: bool, config: dict[str, Any] | None
) -> tuple[str, str] | None:
    """Return the text of an element's depth or HAB label and the key that groups it.

    Parameters
    ----------
    element : dict
        Mooring element.
    use_hab : bool
        Show heights above bottom in the hardware diagram.
    config : dict or None
        Drawing configuration; ``HARDWARE_MODE``, ``USE_DEPTH`` and
        ``WATERDEPTH`` are read.

    Returns
    -------
    tuple of str or None
        Label text and group key; None for ropes, and for hardware elements
        with neither depth nor height above bottom.

    """
    hardware_type = element.get("hardware_type", "")
    element_type = element.get("element_type", "")

    # Debug removed

    # Calculate the depth/HAB text and group key for grouping
    if hardware_type == "rope":
        # Skip rope elements - no left-side labels for ropes
        return None

    # Process both clamp instruments and hardware elements for HAB labeling
    if (
        element.get("category") == "clamp"
        or hardware_type
        in [
            "flotation",
            "chain",
            "shackle",
            "link",
            "release",
            "anchor_weight",
            "unknown",
        ]
        or element_type == "inline"
    ):
        # Hardware elements grouped by cumulative height/depth
        cumulative_height = element.get("cumulative_height", 0)

        # Glass elements processed here

        # Check if we want HAB display for hardware diagrams
        if use_hab and config and config.get("HARDWARE_MODE", False):
            # Check element properties
            # For hardware diagrams with --use-hab flag: use enriched HAB values
            if "hab_bottom" in element and element["hab_bottom"] is not None:
                # Use hab_bottom for inline elements from enriched data
                rounded_hab = round(element["hab_bottom"])
                depth_text = f"{rounded_hab}m"
                group_key = f"hab_{rounded_hab}"
            elif "hab" in element and element["hab"] is not None:
                # Use the original HAB value directly from the element (for clamp instruments)
                rounded_hab = round(element["hab"])
                depth_text = f"{rounded_hab}m"
                group_key = f"hab_{rounded_hab}"
            else:
                # Fallback to calculation if no HAB value in element
                waterdepth = config.get("WATERDEPTH", 0)
                depth_value = -(
                    waterdepth - cumulative_height
                )  # Calculate depth (negative value)
                hab_value = waterdepth + depth_value  # Convert to height above bottom
                rounded_hab = round(hab_value)
                depth_text = f"{rounded_hab}m"
                group_key = f"hab_{rounded_hab}"
        elif config and config.get("USE_DEPTH", False):
            height = element_height_above_bottom(element)
            if element.get("depth") is not None:
                depth_value = -abs(element["depth"])
            elif height is not None:
                depth_value = -(config.get("WATERDEPTH", 0) - height)
            else:
                return None
            rounded_depth = round(depth_value)
            depth_text = f"{rounded_depth}m"
            group_key = f"depth_{rounded_depth}"
        else:
            # Show HAB: prefer explicit hab field, fall back to cumulative_height
            if "hab" in element and element["hab"] is not None:
                rounded_height = round(element["hab"])
            else:
                rounded_height = round(cumulative_height)
            depth_text = f"{rounded_height}m"
            group_key = f"hab_{rounded_height}"

    else:
        # Regular mooring elements - show depth
        height = element_height_above_bottom(element)
        if (
            config
            and config.get("USE_DEPTH", False)
            and "depth" not in element
            and height is not None
        ):
            value = config.get("WATERDEPTH", 0) - height
            depth_text = f"-{round(abs(value))} m"
            group_key = f"mooring_depth_{round(abs(value))}"
        elif "depth" in element:
            value = element["depth"]
            depth_text = f"-{round(abs(value))} m"
            group_key = f"mooring_depth_{round(abs(value))}"
        elif "hab" in element:
            rounded_hab = round(element["hab"])
            depth_text = f"{rounded_hab}m"
            group_key = f"hab_{rounded_hab}"
        else:
            # For hardware mode, skip elements without depth/HAB rather than showing N/A
            if config and config.get("HARDWARE_MODE", False):
                return None
            depth_text = "N/A"
            group_key = "unknown"

    return depth_text, group_key


def add_depth_labels(
    ax: Axes,
    layout: dict[str, Any],
    use_hab: bool = False,
    config: dict[str, Any] | None = None,
) -> None:
    """Add depth labels to the left of each image or repeat group (shows unique depth/HAB values only)."""
    # Group elements by their depth/HAB value to avoid duplicate labels
    depth_groups = {}

    for item in layout["elements"]:
        label = depth_label(item["element"], use_hab, config)
        if label is None:
            continue
        depth_text, group_key = label
        # Add item to the appropriate group
        if group_key not in depth_groups:
            depth_groups[group_key] = {
                "items": [],
                "depth_text": depth_text,
            }
        depth_groups[group_key]["items"].append(item)

    # Add labels for each unique depth/HAB group
    for _group_key, group_data in depth_groups.items():
        group_items = group_data["items"]
        depth_text = group_data["depth_text"]

        if len(group_items) == 1:
            # Single element - label at its center
            item = group_items[0]
            left_shift = 0.5
            label_x = item["x"] - left_shift  # 0.5 inches to the left
            label_y = item["y"]
        else:
            # Multiple elements with same depth - label at middle of the group
            min_y = min(item["y"] - item["height_inches"] / 2 for item in group_items)
            max_y = max(item["y"] + item["height_inches"] / 2 for item in group_items)
            middle_y = (min_y + max_y) / 2

            label_x = group_items[0]["x"] - 0.5  # 0.5 inches to the left
            label_y = middle_y

        # Add text label
        ax.text(
            label_x,
            label_y,
            depth_text,
            horizontalalignment="right",
            verticalalignment="center",
            fontsize=10,
            color="black",
        )


def add_continuation_indicator(
    ax: Axes, layout: dict[str, Any], subplot_type: str
) -> None:
    """Add dashed line and 'continued...' label to indicate mooring continues."""
    center_x = layout["center_x"]

    if subplot_type == "left" and layout["elements"]:
        # Add indicator just below the lowest element in left column
        lowest_element = min(
            layout["elements"], key=lambda x: x["y"] - x["height_inches"] / 2
        )
        lowest_bottom = lowest_element["y"] - lowest_element["height_inches"] / 2
        y_pos = lowest_bottom - 0.3  # Just below the lowest element

        ax.plot(
            [center_x - 0.3, center_x + 0.3],
            [y_pos, y_pos],
            "k--",
            linewidth=1,
            zorder=5,
        )
        ax.text(
            center_x + 0.4,
            y_pos,
            "continued...",
            fontsize=10,
            style="italic",
            verticalalignment="center",
            zorder=20,
        )
    # No continuation indicator for right subplot


def place_images(
    ax: Axes,
    layout: dict[str, Any],
    image_metadata: dict[str, Any],
    config: dict[str, Any] | None = None,
) -> None:
    """Place element images with continuous y-positioning for rope instruments."""
    current_plot_y = 0.0  # Track current y-position for continuous rope positioning
    for item in layout["elements"]:
        element = item["element"]
        img_file = element.get("image")

        if img_file:
            img_path = get_element_image_path(img_file)

            if Path(img_path).exists():
                # Load and display image
                img = Image.open(img_path)

                # Get original dimensions from metadata to maintain aspect ratio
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
        else:
            # Element without image - draw as black line for ropes
            hardware_type = element.get("hardware_type", "")
            if hardware_type == "rope":
                center_x = item["x"]
                center_y = item["y"]
                height_inches = item["height_inches"]

                # Draw vertical black line representing rope
                top = center_y + height_inches / 2
                bottom = center_y - height_inches / 2

                # In hardware mode, don't let rope extend below y=0 (below anchor)
                if config and config.get("HARDWARE_MODE", False):
                    bottom = max(bottom, 0.0)  # Don't go below y=0

                ax.plot(
                    [center_x, center_x], [bottom, top], "k-", linewidth=1.5, zorder=1
                )

                # Update current plot position
                element_top = item["y"] + item.get("height_inches", 0) / 2
                current_plot_y = max(current_plot_y, element_top)

                print(
                    f'  DEBUG ROPE-START: After {element.get("label", "Unknown")} at y={item["y"]:.2f}", current_plot_y={current_plot_y:.2f}"'
                )

                # Draw instruments on this rope if any, continuing from current position
                final_y = draw_instruments_on_rope(
                    ax, element, item, image_metadata, config
                )
                if final_y is not None:
                    current_plot_y = final_y
                    print(
                        f'  DEBUG ROPE-END: After rope instruments, current_plot_y={current_plot_y:.2f}"'
                    )


def draw_instruments_on_rope(  # noqa: C901  # to be split in its own branch (diagram layout depends on it)
    ax: Axes,
    rope_element: dict[str, Any],
    rope_item: dict[str, Any],
    image_metadata: dict[str, Any],
    config: dict[str, Any] | None = None,
) -> float | None:
    """Draw instruments positioned on an extended rope section."""
    # Find instruments associated with this rope
    rope_associations = rope_element.get("rope_associations", [])
    associated_instruments = []

    # Match by position instead of object reference
    rope_position = rope_element.get("position", "")
    for rope_info in rope_associations:
        rope_info_position = rope_info["element"].get("position", "")
        if rope_info_position == rope_position:
            associated_instruments = rope_info["instruments"]
            break

    if not associated_instruments:
        return None

    # Sort instruments by HAB to ensure proper ordering
    associated_instruments.sort(key=lambda x: x.get("hab", 0))

    # DEBUG: Show rope with many instruments
    # Handle rope with many instruments
    if len(associated_instruments) > 10:
        pass  # Rope has many instruments

    # Calculate rope parameters
    rope_center_x = rope_item["x"]
    rope_center_y = rope_item["y"]
    rope_height = rope_item["height_inches"]
    rope_bottom = rope_center_y - rope_height / 2

    # Get rope HAB range for positioning
    rope_start_hab = rope_element.get("hab_bottom", 0)
    rope_length = float(rope_element.get("length", 0))
    rope_end_hab = rope_element.get("hab_top", rope_start_hab + rope_length)

    # Position instruments using pixel-based spacing while maintaining HAB order
    scale_factor = 0.008  # From config
    image_dpi = 3.0

    # Spacing constants (from your config)
    INSTRUMENT_SPACING_PX = 100  # Normal spacing between instruments
    INSTRUMENT_CLOSE_SPACING_PX = 25  # Spacing for closely spaced instruments
    INSTRUMENT_CLOSE_THRESHOLD_M = 5  # HAB threshold for "close" instruments

    # Store instrument positions for distance markers
    instrument_positions = []

    # Start positioning from bottom of rope with padding
    padding = 0.1  # 0.1" padding from rope edges
    current_y = rope_bottom + padding

    for i, instrument in enumerate(associated_instruments):
        instrument_hab = instrument.get("hab", 0)

        # Get instrument image dimensions
        img_file = instrument.get("image")
        if img_file and img_file in image_metadata:
            height_px = image_metadata[img_file]["height"]
            inst_height = (height_px * scale_factor) / image_dpi
        else:
            inst_height = 0.1

        # Add spacing before this instrument (except for first one)
        if i > 0:
            prev_instrument = associated_instruments[i - 1]
            hab_diff = abs(instrument_hab - prev_instrument.get("hab", 0))

            # Use close spacing for instruments within threshold
            if hab_diff <= INSTRUMENT_CLOSE_THRESHOLD_M:
                spacing_px = INSTRUMENT_CLOSE_SPACING_PX
            else:
                spacing_px = INSTRUMENT_SPACING_PX

            spacing_inches = (spacing_px * scale_factor) / image_dpi
            current_y += spacing_inches

        # Position instrument at current_y + half its height to center it
        instrument_y = current_y + inst_height / 2

        # Move current_y up by the instrument height for next iteration
        current_y += inst_height

        # DEBUG: Show instrument positioning
        print(
            f'  DEBUG ROPE: HAB {instrument_hab:6.1f}m -> y={instrument_y:6.2f}" : {instrument.get("label", "Unknown")} (pixel-spaced)'
        )

        # Get instrument image
        img_file = instrument.get("image")
        if img_file and img_file in image_metadata:
            img_path = get_element_image_path(img_file)

            if Path(img_path).exists():
                img = Image.open(img_path)

                # Calculate image dimensions
                original_width = image_metadata[img_file]["width"]
                original_height = image_metadata[img_file]["height"]
                aspect_ratio = original_width / original_height

                # Use same scaling as other elements
                scale_factor = 0.008  # From config
                image_dpi = 3.0
                height_inches = (original_height * scale_factor) / image_dpi
                width_inches = height_inches * aspect_ratio

                # Position instrument slightly to the right of rope center
                instrument_x = rope_center_x + 0.1  # 0.1 inch offset

                # Calculate image bounds
                left = instrument_x - width_inches / 2
                right = instrument_x + width_inches / 2
                bottom = instrument_y - height_inches / 2
                top = instrument_y + height_inches / 2

                # Draw instrument image
                ax.imshow(
                    img, extent=[left, right, bottom, top], aspect="equal", zorder=2
                )

                # RBR positioning handled here
                if instrument.get("instrument") == "rbr":
                    pass  # RBR instrument positioned

                # Add HAB or depth label on the left side of the instrument
                instrument_hab = instrument.get("hab", 0)

                # Use depth instead of HAB if requested
                if config and config.get("USE_DEPTH", False):
                    waterdepth = config.get("WATERDEPTH", 0)
                    instrument_depth = -(
                        waterdepth - instrument_hab
                    )  # Convert HAB to depth
                    depth_label = f"{round(instrument_depth)}m"
                else:
                    depth_label = f"{round(instrument_hab)}m"
                label_x = (
                    rope_center_x - 0.5
                )  # Fixed 0.5 inches to the left of rope center, matching hardware elements
                ax.text(
                    label_x,
                    instrument_y,
                    depth_label,
                    fontsize=10,
                    ha="right",
                    va="center",
                    color="black",
                    weight="normal",
                )

                # Add instrument label on the right side
                instrument_label = instrument.get("label", "Unknown")
                # Add serial number if available
                serial = str(instrument.get("serial", "n/a") or "n/a")
                if serial and serial.lower() != "n/a" and serial != "0000":
                    instrument_label += f"  {serial}"

                right_label_x = (
                    rope_center_x + 0.5
                )  # 0.5 inches to the right of rope center, matching hardware elements
                ax.text(
                    right_label_x,
                    instrument_y,
                    instrument_label,
                    fontsize=10,
                    ha="left",
                    va="center",
                    color="black",
                    weight="normal",
                )

                # Store instrument position for distance markers
                instrument_positions.append(
                    {
                        "hab": instrument_hab,
                        "y_pos": instrument_y,
                        "x_pos": instrument_x,
                    }
                )

                print(
                    f'  DEBUG ROPE: HAB {instrument_hab:6.1f}m -> y={instrument_y:6.2f}" : {instrument.get("label", "Unknown")} (on rope)'
                )

    # Add rope distance markers in blue
    if instrument_positions:
        add_rope_distance_markers(
            ax, instrument_positions, rope_start_hab, rope_end_hab, rope_center_x
        )

    # Return the top position of the highest instrument for continuous positioning
    if instrument_positions:
        max_y = max(
            pos["y_pos"] for pos in instrument_positions
        )  # Get highest y position
        return max_y + 0.15  # Add small spacing after the top instrument
    return None


def add_rope_distance_markers(  # noqa: C901  # to be split in its own branch (diagram layout depends on it)
    ax: Axes,
    instrument_positions: list[dict[str, float]],
    rope_start_hab: float,
    rope_end_hab: float,
    rope_center_x: float,
) -> None:
    """Add blue distance markers showing distances from rope ends to instruments."""
    if not instrument_positions:
        return

    # Sort instruments by HAB (bottom to top)
    sorted_instruments = sorted(instrument_positions, key=lambda x: x["hab"])

    # Group closely spaced instruments (≤1m apart) and find their midpoint
    instrument_groups = []
    current_group = [sorted_instruments[0]]

    for i in range(1, len(sorted_instruments)):
        prev_inst = sorted_instruments[i - 1]
        curr_inst = sorted_instruments[i]
        hab_diff = curr_inst["hab"] - prev_inst["hab"]

        if hab_diff <= 1:  # Closely spaced - add to current group
            current_group.append(curr_inst)
        else:  # Gap > 1m - start new group
            instrument_groups.append(current_group)
            current_group = [curr_inst]

    # Add the last group
    instrument_groups.append(current_group)

    # For each group, find the midpoint HAB and create a single marker
    marker_positions = []
    for group in instrument_groups:
        if len(group) == 1:
            # Single instrument - use its HAB
            marker_hab = group[0]["hab"]
            marker_y_pos = group[0]["y_pos"]
        else:
            # Multiple instruments - use midpoint HAB
            min_hab = min(inst["hab"] for inst in group)
            max_hab = max(inst["hab"] for inst in group)
            marker_hab = (min_hab + max_hab) / 2

            # Use average Y position for visual marker placement
            marker_y_pos = sum(inst["y_pos"] for inst in group) / len(group)

        marker_positions.append({"hab": marker_hab, "y_pos": marker_y_pos})

    # Now add distance markers based on these grouped positions
    if len(marker_positions) == 1:
        # Single marker - show distances from start to marker and marker to end
        marker = marker_positions[0]

        # Convert HAB to Y position (set up variables for both label calculations)
        marker_y = marker["y_pos"]
        rope_height_hab = rope_end_hab - rope_start_hab
        rope_visual_range = 2.0  # Approximate visual height of rope in inches
        y_offset_per_hab = (
            rope_visual_range / rope_height_hab if rope_height_hab > 0 else 0
        )

        # Distance from rope start to marker
        distance_from_start = marker["hab"] - rope_start_hab
        if distance_from_start > 0:
            # Position label closer to the tick mark (75% toward tick mark, 25% toward rope start)
            label_y = rope_start_hab * 0.25 + marker["hab"] * 0.75
            label_y_pos = marker_y - (marker["hab"] - label_y) * y_offset_per_hab

            marker_x = rope_center_x - 0.2
            ax.text(
                marker_x,
                label_y_pos,
                f"{distance_from_start:.0f}m",
                fontsize=8,
                ha="center",
                va="center",
                color="blue",
                weight="normal",
                rotation=90,
            )

        # Distance from marker to rope end
        distance_to_end = rope_end_hab - marker["hab"]
        if distance_to_end > 0:
            # Position label closer to the tick mark (75% toward tick mark, 25% toward rope end)
            label_y = marker["hab"] * 0.75 + rope_end_hab * 0.25
            label_y_pos = marker_y + (label_y - marker["hab"]) * y_offset_per_hab

            marker_x = rope_center_x - 0.2
            ax.text(
                marker_x,
                label_y_pos,
                f"{distance_to_end:.0f}m",
                fontsize=8,
                ha="center",
                va="center",
                color="blue",
                weight="normal",
                rotation=90,
            )

        # Add horizontal blue line at marker position
        line_length = 0.1
        ax.plot(
            [rope_center_x - line_length / 2, rope_center_x + line_length / 2],
            [marker["y_pos"], marker["y_pos"]],
            "b-",
            linewidth=2,
            zorder=15,
        )

    else:
        # Multiple markers - show distances between consecutive markers and to ends
        for _i, marker in enumerate(marker_positions):
            # Add horizontal blue line at each marker position
            line_length = 0.1
            ax.plot(
                [rope_center_x - line_length / 2, rope_center_x + line_length / 2],
                [marker["y_pos"], marker["y_pos"]],
                "b-",
                linewidth=2,
                zorder=15,
            )

        # Add distance labels
        if marker_positions[0]["hab"] > rope_start_hab:
            # Distance from rope start to first marker
            distance = marker_positions[0]["hab"] - rope_start_hab
            label_y = (rope_start_hab + marker_positions[0]["hab"]) / 2
            marker_x = rope_center_x - 0.2
            # Approximate Y position for label
            first_marker_y = marker_positions[0]["y_pos"]
            rope_height_hab = rope_end_hab - rope_start_hab
            rope_visual_range = 2.0
            y_offset_per_hab = (
                rope_visual_range / rope_height_hab if rope_height_hab > 0 else 0
            )
            label_y_pos = (
                first_marker_y
                - (marker_positions[0]["hab"] - label_y) * y_offset_per_hab
            )

            ax.text(
                marker_x,
                label_y_pos,
                f"{distance:.0f}m",
                fontsize=8,
                ha="center",
                va="center",
                color="blue",
                weight="normal",
                rotation=90,
            )

        # Distances between markers
        for i in range(len(marker_positions) - 1):
            current_marker = marker_positions[i]
            next_marker = marker_positions[i + 1]
            distance = next_marker["hab"] - current_marker["hab"]

            if distance > 0:
                label_y = (current_marker["hab"] + next_marker["hab"]) / 2
                label_y_pos = (current_marker["y_pos"] + next_marker["y_pos"]) / 2
                marker_x = rope_center_x - 0.2

                ax.text(
                    marker_x,
                    label_y_pos,
                    f"{distance:.0f}m",
                    fontsize=8,
                    ha="center",
                    va="center",
                    color="blue",
                    weight="normal",
                    rotation=90,
                )

        # Distance from last marker to rope end
        if marker_positions[-1]["hab"] < rope_end_hab:
            distance = rope_end_hab - marker_positions[-1]["hab"]
            label_y = (marker_positions[-1]["hab"] + rope_end_hab) / 2
            last_marker_y = marker_positions[-1]["y_pos"]
            # Calculate y_offset_per_hab for this case
            rope_height_hab = rope_end_hab - rope_start_hab
            rope_visual_range = 2.0
            y_offset_per_hab = (
                rope_visual_range / rope_height_hab if rope_height_hab > 0 else 0
            )
            label_y_pos = (
                last_marker_y
                + (label_y - marker_positions[-1]["hab"]) * y_offset_per_hab
            )
            marker_x = rope_center_x - 0.2

            ax.text(
                marker_x,
                label_y_pos,
                f"{distance:.0f}m",
                fontsize=8,
                ha="center",
                va="center",
                color="blue",
                weight="normal",
                rotation=90,
            )


def add_metadata_box(ax: Axes, config: dict[str, Any]) -> None:  # noqa: C901  # to be split in its own branch (diagram layout depends on it)
    """Add metadata box across bottom of page with title section and table."""
    # Extract metadata from config
    mooring_name = config.get("name", "Unknown")
    ship = config.get("ship", "Unknown")
    cruise = config.get("cruise", "Unknown")
    # Handle blank/missing values for latitude, longitude, and water depth
    # Check for deployed status and use seabed coordinates if available
    status = config.get("status", "")
    if (
        (status.lower() == "deployed")
        and config.get("seabed_latitude") is not None
        and config.get("seabed_longitude") is not None
    ):
        latitude = config.get("seabed_latitude", "")
        longitude = config.get("seabed_longitude", "")
    else:
        latitude = config.get("latitude", "")
        longitude = config.get("longitude", "")

    water_depth = config.get("waterdepth", "")

    # Convert None or "none" values to empty strings
    if not latitude or str(latitude).lower() == "none":
        latitude = ""
    if not longitude or str(longitude).lower() == "none":
        longitude = ""
    if not water_depth or str(water_depth).lower() == "none":
        water_depth = ""
    deployment_time = config.get("deployment_time", "N/A")

    # Extract date from deployment_time (YYYY-MM-DD format)
    date_str = "N/A"
    if deployment_time != "N/A":
        try:
            date_str = deployment_time.split("T")[0]  # Get date part before 'T'
        except AttributeError:
            date_str = deployment_time

    # Get axis limits
    xlims = ax.get_xlim()

    # Box spans most of page width in negative space below mooring
    box_left = xlims[0] + 0.3
    box_right = xlims[1] - 0.3
    box_width = box_right - box_left
    box_bottom = -1.3  # In negative space
    box_top = -0.5  # Just below y=0

    # Add background box
    rect = Rectangle(
        (box_left, box_bottom),
        box_width,
        box_top - box_bottom,
        facecolor="white",
        edgecolor="black",
        linewidth=2,
        zorder=10,
    )
    ax.add_patch(rect)

    # Left 2/5 - Title section
    title_section_width = box_width * 0.4
    title_x = box_left + 0.2
    title_y = box_top - 0.2

    # Add bold title
    ax.text(
        title_x,
        title_y,
        mooring_name.replace("_", "-"),
        fontsize=12,
        fontweight="bold",
        color="black",
        verticalalignment="top",
        zorder=20,
    )

    # Add subtitle
    ax.text(
        title_x,
        title_y - 0.2,
        "University of Hamburg",
        fontsize=9,
        color="black",
        verticalalignment="top",
        zorder=20,
    )

    # Right 3/5 - Table (2 columns, 3 rows)
    table_left = box_left + title_section_width + 0.2
    table_top = box_top - 0.1
    col_width = (box_width * 0.6 - 0.4) / 2  # Divide right section into 2 columns
    row_height = 0.25  # Smaller spacing between rows

    # Table data: 3 rows, 2 columns (switched lat and depth positions)
    # Format coordinates using decimal minutes if they are numeric
    if latitude:
        try:
            lat_decimal = float(latitude)
            lat_formatted = CoordConverter.format_latitude_decmin(lat_decimal)
            lat_text = f"Lat: {lat_formatted}"
        except (ValueError, TypeError):
            # Already formatted or invalid - use as is
            lat_text = f"Lat: {latitude}"
    else:
        lat_text = "Lat:"

    if longitude:
        try:
            lon_decimal = float(longitude)
            lon_formatted = CoordConverter.format_longitude_decmin(lon_decimal)
            long_text = f"Long: {lon_formatted}"
        except (ValueError, TypeError):
            # Already formatted or invalid - use as is
            long_text = f"Long: {longitude}"
    else:
        long_text = "Long:"

    # Format depth with 'm' suffix only if value exists
    depth_text = f"Depth: {water_depth}m" if water_depth else "Depth:"

    table_data = [
        [f"Ship: FS {ship}", f"Cruise: {cruise.upper()}"],
        [f"Date: {date_str}", depth_text],
        [lat_text, long_text],
    ]

    # Draw table
    for i, row in enumerate(table_data):
        y_pos = table_top - i * row_height
        # Left column
        ax.text(
            table_left,
            y_pos,
            row[0],
            fontsize=10,
            color="black",
            verticalalignment="top",
            zorder=20,
        )
        # Right column
        ax.text(
            table_left + col_width,
            y_pos,
            row[1],
            fontsize=10,
            color="black",
            verticalalignment="top",
            zorder=20,
        )

    # Add table grid lines

    # Vertical lines (full box height)
    xoff = -0.1
    box_right = box_left + box_width
    # Line to separate columns
    ax.plot(
        [table_left + col_width + xoff, table_left + col_width + xoff],
        [box_top, box_bottom],
        "k-",
        linewidth=0.5,
        zorder=15,
    )
    # Line at left edge of table
    ax.plot(
        [table_left + xoff, table_left + xoff],
        [box_top, box_bottom],
        "k-",
        linewidth=0.5,
        zorder=15,
    )

    # Horizontal lines to separate rows (extend to box edge)
    yoff = 0.05
    for i in range(1, len(table_data)):
        y_line = table_top - i * row_height
        ax.plot(
            [table_left + xoff, box_right],
            [y_line + yoff, y_line + yoff],
            "k-",
            linewidth=0.5,
            zorder=15,
        )
