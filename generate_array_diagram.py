#!/usr/bin/env python3
"""Array Diagram Generator

Generates oceanographic array diagrams showing multiple moorings horizontally
ordered by water depth from YAML configuration files.
"""

import argparse
import os
import matplotlib.pyplot as plt

# Import our helper modules
from mooring_diagram.readers import load_image_metadata
from mooring_diagram.array_tools import (
    load_array_config,
    load_moorings_with_depths,
    prepare_mooring_for_array,
)
from mooring_diagram.tools import calculate_missing_depth_or_hab
from mooring_diagram.array_drawing import draw_array_mooring


# === USER EDITABLE PARAMETERS ===
# Array-specific scaling and spacing (tighter than individual diagrams but larger due to A3)
ARRAY_SCALE_FACTOR = 0.004  # Larger images for A3 array view
ARRAY_SPACING_PX = 55  # Tight vertical spacing between elements
ARRAY_CLOSE_SPACING_PX = 20  # Very tight spacing for close elements
ARRAY_REPEAT_SPACING_PX = 5  # Minimal spacing within repeat groups
ARRAY_CLOSE_THRESHOLD_M = 5  # Depth difference threshold for close spacing

# Page layout (A3 landscape orientation for 6 moorings)
PAGE_WIDTH = 16.54  # A3 landscape width in inches (420mm)
PAGE_HEIGHT = 11.69  # A3 landscape height in inches (297mm)
IMAGE_DPI = 3.0  # Image DPI scaling factor
Y_LIMIT_TOP = 9.0  # Upper y-axis limit (leave room for titles)
Y_LIMIT_BOTTOM = 0.5  # Lower y-axis limit
MOORING_WIDTH = 2.7  # Width allocated per mooring (16.54/6 ≈ 2.75)

# Default filtering (user can override)
DEFAULT_FILTER_CONFIG = {
    "remove_labels": [],  # Keep all labels by default (including glass)
    "remove_na_serial": True,  # Remove elements with serial: 'n/a'
    "keep_anchors": True,  # Always keep anchors regardless of serial
    "remove_instruments": [],  # No instrument types filtered by default
}
# ================================

# Configuration object for passing to helper functions
CONFIG = {
    "ARRAY_SCALE_FACTOR": ARRAY_SCALE_FACTOR,
    "ARRAY_SPACING_PX": ARRAY_SPACING_PX,
    "ARRAY_CLOSE_SPACING_PX": ARRAY_CLOSE_SPACING_PX,
    "ARRAY_REPEAT_SPACING_PX": ARRAY_REPEAT_SPACING_PX,
    "CLOSE_THRESHOLD_M": ARRAY_CLOSE_THRESHOLD_M,
    "PAGE_WIDTH": PAGE_WIDTH,
    "PAGE_HEIGHT": PAGE_HEIGHT,
    "IMAGE_DPI": IMAGE_DPI,
    "Y_LIMIT_TOP": Y_LIMIT_TOP,
    "Y_LIMIT_BOTTOM": Y_LIMIT_BOTTOM,
    "MOORING_WIDTH": MOORING_WIDTH,
}


def generate_array_diagram(
    array_config_path, output_path=None, filter_config=None, dpi=300, use_hab=False
):
    """Generate array diagram from configuration file

    Args:
        array_config_path: Path to array YAML configuration
        output_path: Output file path (optional)
        filter_config: Element filtering rules (optional)
        dpi: Output resolution

    Returns:
        Path to generated diagram file

    """
    # Load configurations
    array_config = load_array_config(array_config_path)
    image_metadata = load_image_metadata()

    # Use provided filter config or default
    effective_filter_config = filter_config or DEFAULT_FILTER_CONFIG

    # Setup output directory and filename
    if output_path is None:
        os.makedirs("diagrams", exist_ok=True)
        array_name = array_config.get("name", "array").replace(" ", "_")
        output_path = f"diagrams/{array_name}_array.png"
    else:
        output_dir = os.path.dirname(output_path) or "diagrams"
        os.makedirs(output_dir, exist_ok=True)

    # Add use_hab flag to CONFIG for passing to helper functions
    CONFIG["USE_HAB"] = use_hab

    # Load and order moorings by water depth
    moorings_data = load_moorings_with_depths(array_config)
    print(f"Processing {len(moorings_data)} moorings for array diagram")

    for mooring in moorings_data:
        print(f"  {mooring['name']}: {mooring['waterdepth']}m depth")

    # Process each mooring for array display
    processed_moorings = []
    for mooring_data in moorings_data:
        # Calculate missing depth or HAB values for all elements
        waterdepth = mooring_data.get("waterdepth", 0)
        for element in mooring_data["config"]["elements"]:
            calculate_missing_depth_or_hab(element, waterdepth)

        processed = prepare_mooring_for_array(
            mooring_data, array_config, effective_filter_config
        )
        processed_moorings.append(processed)
        print(
            f"  Processed {processed['name']}: {len(processed['elements'])} elements after filtering"
        )

    # Create figure (landscape orientation)
    fig, ax = plt.subplots(figsize=(PAGE_WIDTH, PAGE_HEIGHT))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # Set up axes
    ax.set_xlim(
        0.85, 15.69
    )  # Maintain A3 aspect ratio (420:297) with total height of 10.5
    ax.set_ylim(-1.5, Y_LIMIT_TOP)  # Negative space for metadata tables, anchors at y=0
    ax.axis("off")

    # Add main title
    array_name = array_config.get("name", "Mooring Array")
    year = array_config.get("year", "")
    title = f"{array_name} {year}".strip()
    ax.text(
        PAGE_WIDTH / 2,
        Y_LIMIT_TOP + 0.3,
        title,
        fontsize=16,
        fontweight="bold",
        horizontalalignment="center",
        verticalalignment="bottom",
    )

    # Calculate x-positions for moorings (wider spacing, shifted left)
    num_moorings = len(processed_moorings)
    if num_moorings <= 6:
        # Use available space within axis limits with smaller left margin
        left_margin = 1  # Smaller left margin
        right_margin = 1  # Small right margin
        available_width = 15.69 - 0.85 - left_margin - right_margin
        spacing = available_width / (num_moorings - 1) if num_moorings > 1 else 0
        x_positions = [0.85 + left_margin + (spacing * i) for i in range(num_moorings)]
    else:
        # Crowd them in (might need multiple pages in future)
        x_positions = [MOORING_WIDTH * (i + 0.5) for i in range(min(num_moorings, 6))]
        print(f"Warning: {num_moorings} moorings requested but only 6 fit on page")

    # Draw each mooring
    for i, (mooring_data, x_pos) in enumerate(zip(processed_moorings[:6], x_positions)):
        y_bottom = mooring_data.get(
            "y_offset", 0
        )  # Use y_offset if specified, otherwise 0
        print(f"Drawing {mooring_data['name']} at x={x_pos:.2f}, y_bottom={y_bottom}")
        layout = draw_array_mooring(
            ax, mooring_data, x_pos, image_metadata, CONFIG, y_bottom=y_bottom
        )

    # Footer removed - using only individual metadata tables per mooring

    # Save diagram as PNG
    plt.savefig(
        output_path, dpi=dpi, bbox_inches="tight", facecolor="white", edgecolor="none"
    )

    # Also save as PDF (full paper size, no cropping)
    pdf_path = output_path.replace(".png", ".pdf")
    plt.savefig(pdf_path, facecolor="white", edgecolor="none")
    plt.close()

    print(f"Array diagram saved to: {output_path}")
    print(f"Array diagram PDF saved to: {pdf_path}")
    return output_path


def add_array_footer(ax, array_config):
    """Add array-level metadata footer"""
    # Footer positioning
    footer_y = Y_LIMIT_BOTTOM - 2.3
    left_x = 0.5
    center_x = PAGE_WIDTH / 2
    right_x = PAGE_WIDTH - 0.5

    # Extract metadata
    cruise = array_config.get("cruise", "")
    ship = array_config.get("ship", "")
    project = array_config.get("project", "")
    deployment_time = array_config.get("deployment_time", "")
    latitude = array_config.get("latitude", "")
    longitude = array_config.get("longitude", "")

    # Format date
    date_str = deployment_time.split("T")[0] if deployment_time else ""

    # Left: Project and ship info
    left_text = f"Project: {project}\\nShip: FS {ship}\\nCruise: {cruise.upper()}"
    ax.text(
        left_x,
        footer_y,
        left_text,
        fontsize=10,
        verticalalignment="center",
        horizontalalignment="left",
    )

    # Center: Date and coordinates
    center_text = f"Deployment: {date_str}\\nPosition: {latitude}\\n{longitude}"
    ax.text(
        center_x,
        footer_y,
        center_text,
        fontsize=10,
        verticalalignment="center",
        horizontalalignment="center",
    )

    # Right: Institution
    ax.text(
        right_x,
        footer_y,
        "University of Hamburg",
        fontsize=10,
        verticalalignment="center",
        horizontalalignment="right",
        style="italic",
    )


def main():
    """Command line interface"""
    parser = argparse.ArgumentParser(
        description="Generate oceanographic array diagrams"
    )
    parser.add_argument("array_config", help="Path to array YAML configuration file")
    parser.add_argument("-o", "--output", help="Output file path")
    parser.add_argument(
        "--dpi", type=int, default=300, help="Output resolution in DPI (default: 300)"
    )
    parser.add_argument(
        "--remove-glass",
        action="store_true",
        default=False,
        help="Remove glass sphere elements",
    )
    parser.add_argument(
        "--keep-glass",
        action="store_false",
        dest="remove_glass",
        help="Keep glass sphere elements (default)",
    )
    parser.add_argument(
        "--remove-na-serial",
        action="store_true",
        default=True,
        help="Remove elements with serial n/a (default: True)",
    )
    parser.add_argument(
        "--keep-na-serial",
        action="store_false",
        dest="remove_na_serial",
        help="Keep elements with serial n/a",
    )
    parser.add_argument(
        "--remove-labels",
        nargs="*",
        default=[],
        help="List of label patterns to remove",
    )
    parser.add_argument(
        "--remove-instruments",
        nargs="*",
        default=[],
        help="List of instrument types to remove",
    )
    parser.add_argument(
        "--use-hab",
        action="store_true",
        help="Use height above bottom (HAB) values for positioning/sorting (depth values still displayed)",
    )

    args = parser.parse_args()

    # Build filter configuration from command line arguments
    remove_labels = args.remove_labels.copy()
    if args.remove_glass:
        # Add 'glass' to remove_labels if not already there
        if not any("glass" in label.lower() for label in remove_labels):
            remove_labels.append("glass")

    filter_config = {
        "remove_labels": remove_labels,
        "remove_na_serial": args.remove_na_serial,
        "keep_anchors": True,
        "remove_instruments": args.remove_instruments,
    }

    # Generate diagram
    generate_array_diagram(
        args.array_config, args.output, filter_config, args.dpi, args.use_hab
    )


if __name__ == "__main__":
    main()
