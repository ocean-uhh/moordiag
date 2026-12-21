#!/usr/bin/env python3
"""Page generation and layout functions for mooring diagram generator."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any

import matplotlib.pyplot as plt
from matplotlib.axes import Axes

from .drawing import (
    add_continuation_indicator,
    add_depth_labels,
    add_element_labels,
    add_metadata_box,
    draw_mooring_line,
    place_images,
)
from .tools import calculate_subplot_layout, get_deploy_status


def generate_single_page(
    page_data: dict[str, Any],
    config: dict[str, Any],
    image_metadata: dict[str, Any],
    page_num: int,
    total_pages: int,
    output_dir: str,
    dpi: int = 300,
    temp_file: bool = False,
    skip_metadata: bool = False,
    debug_mode: bool = False,
) -> str:
    """Generate a single page of the mooring diagram."""
    mooring_name = config.get("name", "mooring")
    use_hab = config.get("USE_HAB", False)

    # Get page layout parameters from config
    PAGE_WIDTH = config.get("PAGE_WIDTH", 8.27)
    PAGE_HEIGHT = config.get("PAGE_HEIGHT", 11.69)
    Y_LIMIT_TOP = config.get("Y_LIMIT_TOP", 10.5)
    Y_LIMIT_BOTTOM = config.get("Y_LIMIT_BOTTOM", -1.5)

    if temp_file:
        if debug_mode:
            output_path = f"{output_dir}/{mooring_name}_temp_measure.png"
            _title = "temp measurement"
        else:
            # In non-debug mode, use a temporary file that will be cleaned up
            import tempfile

            temp_fd, output_path = tempfile.mkstemp(
                suffix=".png", prefix="temp_measure_"
            )
            os.close(
                temp_fd
            )  # Close the file descriptor, we'll overwrite with matplotlib
            _title = "temp measurement"
    elif total_pages > 1:
        output_path = f"{output_dir}/{mooring_name}_page{page_num}.png"
        _title = f"{mooring_name.replace('_', '-')} - page {page_num} of {total_pages}"
    else:
        output_path = f"{output_dir}/{mooring_name}.png"
        deploy_status = get_deploy_status(config)

    # Create figure
    fig, ax = plt.subplots(figsize=(PAGE_WIDTH, PAGE_HEIGHT))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # Set up axes
    ax.set_xlim(0, PAGE_WIDTH)
    ax.set_ylim(Y_LIMIT_BOTTOM, Y_LIMIT_TOP)
    ax.axis("off")

    # Page title: mooring name (left) and page number (right)
    if not skip_metadata:
        deploy_status = get_deploy_status(config)
        left_title = f"{mooring_name.replace('_', '-')} ({deploy_status})"
        right_title = f"page {page_num}/{total_pages}"
        ax.text(
            0.1,
            Y_LIMIT_TOP - 0.5,
            left_title,
            fontsize=16,
            fontweight="bold",
            verticalalignment="top",
            horizontalalignment="left",
        )
        ax.text(
            PAGE_WIDTH - 0.1,
            Y_LIMIT_TOP - 0.5,
            right_title,
            fontsize=16,
            fontweight="bold",
            verticalalignment="top",
            horizontalalignment="right",
        )

    # Check if we have a single column layout (center it)
    has_left = len(page_data["left"]) > 0
    has_right = len(page_data["right"]) > 0

    if has_left and has_right:
        # Two column layout
        left_layout = calculate_subplot_layout(
            page_data["left"], image_metadata, "top_down", PAGE_WIDTH / 4 - 0.3, config
        )
        right_layout = calculate_subplot_layout(
            page_data["right"],
            image_metadata,
            "bottom_up",
            3 * PAGE_WIDTH / 4 - 0.3,
            config,
        )

        # Determine which column has the topmost element (shallowest depth/highest HAB)
        is_topmost_page = page_num == 1
        left_is_topmost = False
        right_is_topmost = False

        if is_topmost_page:
            use_hab = config.get("USE_HAB", False)

            # Find the shallowest element in each column based on raw depth/HAB values
            left_shallowest = None
            right_shallowest = None

            if page_data["left"]:
                left_elements = [item["element"] for item in page_data["left"]]
                if use_hab:
                    left_shallowest = max(elem.get("hab", 0) for elem in left_elements)
                else:
                    left_shallowest = max(
                        elem.get("depth", -9999) for elem in left_elements
                    )  # Most negative = deepest

            if page_data["right"]:
                right_elements = [item["element"] for item in page_data["right"]]
                if use_hab:
                    right_shallowest = max(
                        elem.get("hab", 0) for elem in right_elements
                    )
                else:
                    right_shallowest = max(
                        elem.get("depth", -9999) for elem in right_elements
                    )  # Most negative = deepest

            # Determine which column has the topmost (shallowest) element
            if left_shallowest is not None and right_shallowest is not None:
                if left_shallowest > right_shallowest:
                    left_is_topmost = True
                else:
                    right_is_topmost = True
            elif left_shallowest is not None:
                left_is_topmost = True
            elif right_shallowest is not None:
                right_is_topmost = True

        # Draw both columns
        # Check if anchor is in left column (when right column is empty but page has anchor)
        left_has_anchor = page_data["has_anchor"] and len(page_data["right"]) == 0
        draw_mooring_line(
            ax,
            left_layout,
            is_anchor_column=left_has_anchor,
            is_topmost_column=left_is_topmost,
            config=config,
        )
        place_images(ax, left_layout, image_metadata, config)
        add_depth_labels(ax, left_layout, use_hab, config)
        add_element_labels(
            ax,
            left_layout,
            show_sample_interval=config.get("SHOW_SAMPLE_INTERVAL", False),
        )

        # Add continuation indicator on left column for all pages
        add_continuation_indicator(ax, left_layout, "left")

        draw_mooring_line(
            ax,
            right_layout,
            is_anchor_column=page_data["has_anchor"],
            is_topmost_column=right_is_topmost,
            config=config,
        )
        place_images(ax, right_layout, image_metadata, config)
        add_depth_labels(ax, right_layout, use_hab, config)
        add_element_labels(
            ax,
            right_layout,
            show_sample_interval=config.get("SHOW_SAMPLE_INTERVAL", False),
        )

        add_mooring_backbone_line(ax, left_layout)
        add_mooring_backbone_line(ax, right_layout)

    elif has_right:
        # Single right column - center it
        center_layout = calculate_subplot_layout(
            page_data["right"], image_metadata, "bottom_up", PAGE_WIDTH / 2, config
        )

        # Check if this is the topmost page for single column
        is_topmost_page = page_num == 1
        draw_mooring_line(
            ax,
            center_layout,
            is_anchor_column=page_data["has_anchor"],
            is_topmost_column=is_topmost_page,
            config=config,
        )
        place_images(ax, center_layout, image_metadata, config)
        add_depth_labels(ax, center_layout, use_hab, config)
        add_element_labels(
            ax,
            center_layout,
            show_sample_interval=config.get("SHOW_SAMPLE_INTERVAL", False),
        )

        # Add continuation indicator if not the last page
        if page_num < total_pages:
            add_continuation_indicator(ax, center_layout, "left")

        add_mooring_backbone_line(ax, center_layout)

    elif has_left:
        # Single left column - center it
        center_layout = calculate_subplot_layout(
            page_data["left"], image_metadata, "top_down", PAGE_WIDTH / 2, config
        )

        # Check if this is the topmost page for single column
        is_topmost_page = page_num == 1
        draw_mooring_line(
            ax,
            center_layout,
            is_anchor_column=page_data["has_anchor"],
            is_topmost_column=is_topmost_page,
            config=config,
        )
        place_images(ax, center_layout, image_metadata, config)
        add_depth_labels(ax, center_layout, use_hab, config)
        add_element_labels(
            ax,
            center_layout,
            show_sample_interval=config.get("SHOW_SAMPLE_INTERVAL", False),
        )

        # Add continuation indicator if not the last page
        if page_num < total_pages:
            add_continuation_indicator(ax, center_layout, "left")

        add_mooring_backbone_line(ax, center_layout)

    # Add metadata box to all pages (unless skipped)
    if not skip_metadata:
        add_metadata_box(ax, config)

    # Save diagram as PNG
    plt.savefig(
        output_path, dpi=dpi, bbox_inches="tight", facecolor="white", edgecolor="none"
    )

    # Also save as PDF (full paper size, no cropping)
    pdf_path = output_path.replace(".png", ".pdf")
    plt.savefig(pdf_path, facecolor="white", edgecolor="none")
    plt.close()

    print(f"Page {page_num} saved to: {output_path}")
    print(f"Page {page_num} PDF saved to: {pdf_path}")
    return output_path


def add_mooring_backbone_line(ax: Axes, layout: dict[str, Any]) -> None:
    """Add a thin black vertical line representing the mooring backbone from anchor to top."""
    if not layout or "elements" not in layout or not layout["elements"]:
        return

    elements = layout["elements"]
    if not elements:
        return

    sorted_elems = sorted(elements, key=lambda e: e["y"])
    bottom_elem = sorted_elems[0]
    top_elem = sorted_elems[-1]

    # Backbone starts at center of anchor
    min_y = bottom_elem["y"]

    # Backbone stops at bottom edge of topmost element (e.g. bottom of recovery_line image)
    max_y = top_elem["y"] - top_elem.get("height_inches", 0) / 2

    # Draw thin black line at center x position (typically around 3.25" for center column)
    center_x = layout.get("center_x", 3.25)

    # Draw the backbone line behind all other elements
    ax.plot(
        [center_x, center_x],
        [min_y, max_y],
        color="black",
        linewidth=0.5,
        alpha=0.7,
        zorder=0,
    )


def add_timestamp(ax: Axes) -> None:
    """Add a small timestamp in the lower right corner."""
    # Get current timestamp
    now = datetime.now()
    timestamp_str = now.strftime("%Y-%m-%d %H:%M")

    # Get axis limits to position in lower right
    xlim = ax.get_xlim()
    ylim = ax.get_ylim()

    # Position timestamp in lower right with small offset
    x_pos = xlim[1] - 0.1  # Slightly left of right edge
    y_pos = ylim[0] + 0.1  # Slightly up from bottom edge

    # Add timestamp text
    ax.text(
        x_pos,
        y_pos,
        timestamp_str,
        fontsize=6,
        ha="right",
        va="bottom",
        color="gray",
        alpha=0.8,
        zorder=100,
    )
