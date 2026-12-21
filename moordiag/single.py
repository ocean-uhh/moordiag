"""Streamlined (single) mooring diagram generator.

Renders instruments, floats, release, recovery line, and anchor stacked
by image size — rope lengths do not affect spacing. A backbone line
connects everything.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .hardware import (
    CONFIG,
    create_enriched_yaml,
    process_hardware_config,
)
from .page_generator import generate_single_page
from .readers import load_image_metadata, load_mooring_config
from .tools import calculate_layout_positions


def _expand_combined(combined: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expand repeat elements and assign unique original_element_id to all."""
    expanded = []
    for orig_index, elem in enumerate(combined):
        repeat_count = elem.get("repeat", 1)
        hab_base = elem.get("hab", 0)
        for i in range(repeat_count):
            copy = elem.copy()
            copy["original_element_id"] = orig_index
            if repeat_count > 1:
                copy["is_repeat"] = True
                copy["repeat_index"] = i
                # Slight offset so depth_diff > 0, enabling repeat spacing logic
                copy["hab"] = hab_base + i * 0.01
            expanded.append(copy)
    return expanded


# Inline hardware types kept in the streamlined diagram
SINGLE_KEEP_INLINE = {"recovery_line", "float", "release", "anchor_weight"}

# Spacing config for compact image-size-based layout
SINGLE_CONFIG = {
    **CONFIG,
    "HARDWARE_MODE": False,
    "SPACING_PX": 50,  # Reduced from hardware default (90)
    "CLOSE_SPACING_PX": 15,  # Tight spacing for instruments within CLOSE_THRESHOLD_M
    "CLOSE_THRESHOLD_M": 5,  # Instruments within 5m share close spacing
    "USE_HAB": True,
}


def generate_single_diagram(
    config_path: str | Path,
    output_path: str | None = None,
    dpi: int = 300,
    use_depth: bool = False,
    use_hab: bool = False,
    show_sample_interval: bool = False,
) -> str | None:
    """Generate streamlined mooring diagram from a hardware YAML config.

    Instruments, floats, release, recovery line, and anchor stacked by image
    size (compact layout). Rope lengths do not affect spacing.

    Parameters
    ----------
    config_path : str or Path
        Hardware YAML config (inline/clamp format).
    output_path : str, optional
        Path hint; its folder is the output folder (``diagrams`` if None or no folder).
    dpi : int, default 300
        Output resolution.
    use_depth : bool, default False
        Show depth labels instead of HAB.
    use_hab : bool, default False
        Show HAB labels.
    show_sample_interval : bool, default False
        Append the sample interval in seconds to serial numbers.

    Returns
    -------
    str or None
        Path to the PNG written; None if no elements are left to draw.

    """
    config = load_mooring_config(config_path)
    image_metadata = load_image_metadata()

    elements = process_hardware_config(config)
    if not elements:
        print("No inline or clamp elements found in configuration")
        return None

    clamp_elements = config.get("clamp", [])
    enriched_yaml_path = create_enriched_yaml(
        config_path, elements, clamp_elements, config
    )
    enriched_config = load_mooring_config(enriched_yaml_path)

    enriched_inline = enriched_config.get("inline", [])
    enriched_clamp = enriched_config.get("clamp", [])

    # Build combined element list: filtered inline + all clamp instruments
    combined = []
    for elem in enriched_inline:
        hw_type = elem.get("hardware_type", "")
        if hw_type not in SINGLE_KEEP_INLINE:
            continue
        # Add hab midpoint so sorting works alongside clamp elements
        hab_mid = (elem.get("hab_bottom", 0) + elem.get("hab_top", 0)) / 2
        combined.append({**elem, "hab": hab_mid})

    for elem in enriched_clamp:
        combined.append(elem)

    if not combined:
        print("No elements to display after filtering")
        return None

    print(f"Combined {len(combined)} elements (inline filtered + clamp instruments)")

    # Expand repeats and assign unique IDs (fixes glass spheres + label grouping)
    combined = _expand_combined(combined)

    print(f"After expanding repeats: {len(combined)} elements")

    # Image-size-based layout: stack by image heights, sorted by HAB
    layout_config = {**SINGLE_CONFIG, "USE_HAB": True, "USE_DEPTH": use_depth}
    positions = calculate_layout_positions(combined, image_metadata, layout_config)

    center_x = layout_config["PAGE_WIDTH"] / 2
    layout = {
        "elements": [
            {
                "element": pos["element"],
                "y": pos["y"],
                "height_inches": pos["height_inches"],
                "x": center_x,
            }
            for pos in positions
        ],
        "center_x": center_x,
    }

    if output_path is None:
        Path("diagrams").mkdir(parents=True, exist_ok=True)
        output_dir = "diagrams"
    else:
        output_dir = os.path.dirname(output_path) or "diagrams"  # noqa: PTH120  # "" (no folder given) falls back to diagrams/; Path.parent would give "."
        Path(output_dir).mkdir(parents=True, exist_ok=True)

    current_config = {**layout_config}
    current_config.update(enriched_config)
    current_config["USE_DEPTH"] = use_depth
    current_config["USE_HAB"] = use_hab
    current_config["WATERDEPTH"] = enriched_config.get("waterdepth", 0)
    current_config["SHOW_SAMPLE_INTERVAL"] = show_sample_interval

    total_elements = len(layout["elements"])
    print(f"Processing {total_elements} elements in streamlined mode")

    page_data = {
        "left": layout["elements"],
        "right": [],
        "has_anchor": any(
            elem["element"].get("hardware_type") == "anchor_weight"
            for elem in layout["elements"]
        ),
    }

    # Content bounds come directly from image-size layout (no temp pass needed)
    if layout["elements"]:
        max_y = max(pos["y"] + pos["height_inches"] / 2 for pos in layout["elements"])
        min_y = min(pos["y"] - pos["height_inches"] / 2 for pos in layout["elements"])
    else:
        max_y, min_y = 10.0, 0.0
    content_height = max_y - min_y + 1.0
    content_width = 5.5

    print(f'Content size: {content_width:.2f}" x {content_height:.2f}"')

    exact_config = {**config, **current_config}
    exact_config["PAGE_WIDTH"] = content_width + 1.0
    exact_config["PAGE_HEIGHT"] = content_height + 1.0
    exact_config["Y_LIMIT_TOP"] = content_height
    exact_config["Y_LIMIT_BOTTOM"] = min_y - 0.5

    _config_base = Path(config_path).stem.replace("_manual.mooring", "")

    print("Generating streamlined diagram...")

    page_path = generate_single_page(
        page_data,
        exact_config,
        image_metadata,
        1,
        1,
        output_dir,
        dpi,
        skip_metadata=True,
    )

    print(f"Streamlined mooring diagram saved to: {page_path}")
    return page_path
