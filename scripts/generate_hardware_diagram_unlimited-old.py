#!/usr/bin/env python3
"""Hardware Mooring Diagram Generator

Generates engineering/technical mooring diagrams focused on hardware components
from YAML configuration files with separate inline and clamp sections.
"""

import argparse
import os
from copy import deepcopy
from pathlib import Path

# Import our helper modules
import yaml
from PIL import Image
from mooring_diagram.readers import load_image_metadata, load_mooring_config
from mooring_diagram.tools import (
    expand_repeats_hardware,
)
from mooring_diagram.page_generator import generate_single_page


# === USER EDITABLE PARAMETERS ===
# Image scaling and spacing for hardware diagrams
SCALE_FACTOR = 0.008  # Image scaling factor
SPACING_PX = 90  # Normal spacing between hardware components
REPEAT_SPACING_PX = 20  # Spacing within repeat groups
CLAMP_OFFSET_PX = 80  # Horizontal offset for clamp instruments

# Instrument spacing (reuse mooring diagram logic)
INSTRUMENT_SPACING_PX = (
    100  # Normal spacing between instruments in pixels (reduced from 200)
)
INSTRUMENT_CLOSE_SPACING_PX = (
    25  # Spacing for instruments within CLOSE_THRESHOLD_M (reduced from 50)
)
INSTRUMENT_CLOSE_THRESHOLD_M = 5  # HAB difference threshold for close spacing (meters)

# Page layout
PAGE_WIDTH = 8.27  # A4 width in inches
PAGE_HEIGHT = 11.69 * 10  # 10x A4 height for unlimited plotting (116.9 inches)
IMAGE_DPI = 3.0  # Image DPI scaling factor
MARGIN_TOP = 2.0  # Top margin in inches
Y_LIMIT_TOP = PAGE_HEIGHT - 2.0  # Upper y-axis limit (near top)
Y_LIMIT_BOTTOM = 2.0  # Lower y-axis limit (small margin at bottom)
# ================================

# Configuration object for passing to helper functions
CONFIG = {
    "SCALE_FACTOR": SCALE_FACTOR,
    "SPACING_PX": SPACING_PX,
    "REPEAT_SPACING_PX": REPEAT_SPACING_PX,
    "CLAMP_OFFSET_PX": CLAMP_OFFSET_PX,
    "INSTRUMENT_SPACING_PX": INSTRUMENT_SPACING_PX,
    "INSTRUMENT_CLOSE_SPACING_PX": INSTRUMENT_CLOSE_SPACING_PX,
    "INSTRUMENT_CLOSE_THRESHOLD_M": INSTRUMENT_CLOSE_THRESHOLD_M,
    "PAGE_WIDTH": PAGE_WIDTH,
    "PAGE_HEIGHT": PAGE_HEIGHT,
    "IMAGE_DPI": IMAGE_DPI,
    "MARGIN_TOP": MARGIN_TOP,
    "Y_LIMIT_TOP": Y_LIMIT_TOP,
    "Y_LIMIT_BOTTOM": Y_LIMIT_BOTTOM,
    "HARDWARE_MODE": True,
}


def calculate_cumulative_heights(elements):
    """Calculate cumulative height from anchor upwards using element lengths"""
    # Reverse elements to start from anchor (highest position number) and work up
    reversed_elements = list(reversed(elements))

    # Start at 0 for anchor (last element in normal order)
    cumulative_height = 0.0

    # Calculate heights from anchor upwards
    for element in reversed_elements:
        length = float(element.get("length", 0))

        # Store HAB positions: only bottom and top of element
        element["hab_bottom"] = cumulative_height  # Bottom of element
        element["hab_top"] = cumulative_height + length  # Top of element

        # Add this element's length for next element
        cumulative_height += length

    return elements  # Return in original order


def create_enriched_yaml(config_path, inline_elements, clamp_elements, config):
    """Create an enriched YAML file with calculated HAB ranges"""
    # Create enriched filename
    base_path = Path(config_path)
    enriched_path = base_path.parent / f"{base_path.stem}_enriched{base_path.suffix}"

    # Create a deep copy of the original config
    enriched_config = deepcopy(config)

    # Add HAB range information to inline elements
    enriched_inline = []
    for element in inline_elements:
        enriched_element = deepcopy(element)
        # Only add hab_bottom and hab_top fields
        enriched_element["hab_bottom"] = round(element.get("hab_bottom", 0), 2)
        enriched_element["hab_top"] = round(element.get("hab_top", 0), 2)

        # Remove all other temporary fields to keep YAML clean (rope_associations will be recalculated)
        fields_to_remove = [
            "calc_hab",
            "cumulative_height",
            "hab_center",
            "rope_associations",
            "element_type",
            "position_int",
        ]
        for field in fields_to_remove:
            enriched_element.pop(field, None)

        enriched_inline.append(enriched_element)

    # Update the inline section in enriched config
    enriched_config["inline"] = enriched_inline

    # Keep clamp elements as-is (no additional HAB fields needed)
    enriched_clamp = []
    for clamp_element in clamp_elements:
        enriched_clamp_element = deepcopy(clamp_element)

        # Remove temporary fields
        fields_to_remove = ["element_type", "position_int"]
        for field in fields_to_remove:
            enriched_clamp_element.pop(field, None)

        enriched_clamp.append(enriched_clamp_element)

    # Update the clamp section in enriched config
    enriched_config["clamp"] = enriched_clamp

    # Save the enriched YAML
    with open(enriched_path, "w") as f:
        yaml.dump(enriched_config, f, default_flow_style=False, sort_keys=False)

    print(f"Enriched YAML saved to: {enriched_path}")
    return enriched_path


def apply_manual_column_breaks(
    inline_elements, rope_associations, clamp_elements, config
):
    """Apply manual column breaks specified in the YAML config"""
    # Look for manual break specifications in the config
    manual_breaks = config.get("manual_column_breaks", [])

    if not manual_breaks:
        print("No manual column breaks specified")
        return inline_elements

    from mooring_diagram.readers import load_image_metadata

    image_metadata = load_image_metadata()

    print(f"Applying {len(manual_breaks)} manual column breaks")

    element_position_counter = 1000

    for break_spec in manual_breaks:
        # Each break spec should specify:
        # - rope_position: which rope to split
        # - split_lengths: list of segment lengths
        rope_position = str(break_spec.get("rope_position", ""))
        split_lengths = break_spec.get("split_lengths", [])

        if not rope_position or not split_lengths:
            print(f"Invalid break spec: {break_spec}")
            continue

        # Find the rope element to split
        rope_element = None
        rope_index = None
        for i, element in enumerate(inline_elements):
            if (
                element.get("position") == rope_position
                and element.get("hardware_type") == "rope"
            ):
                rope_element = element
                rope_index = i
                break

        if not rope_element:
            print(f"Rope at position {rope_position} not found")
            continue

        # Find instruments for this rope
        associated_instruments = []
        for rope_info in rope_associations:
            if rope_info["element"].get("position", "") == rope_position:
                associated_instruments = rope_info["instruments"]
                break

        # Split the rope manually
        split_ropes = split_rope_manually(
            rope_element,
            associated_instruments,
            split_lengths,
            element_position_counter,
        )

        # Replace the original rope with split segments
        inline_elements = (
            inline_elements[:rope_index]
            + split_ropes
            + inline_elements[rope_index + 1 :]
        )
        element_position_counter += len(split_ropes)

        # Recalculate heights after this split
        inline_elements = calculate_cumulative_heights(inline_elements)

        # Re-associate instruments with the split ropes
        rope_associations = associate_instruments_with_ropes(
            inline_elements, clamp_elements, config
        )

        # Update rope associations for all elements
        for element in inline_elements:
            element["rope_associations"] = rope_associations

    return inline_elements


def split_rope_manually(rope_element, instruments, split_lengths, start_position):
    """Split a rope element into manual segments with specified lengths"""
    print(
        f"Manually splitting rope {rope_element.get('position')} into segments: {split_lengths}"
    )

    if not instruments:
        # No instruments, create empty rope segments
        rope_segments = []
        current_hab = rope_element.get("calc_hab", 0)

        for i, length in enumerate(split_lengths):
            new_rope = rope_element.copy()
            new_rope["position"] = str(start_position + i)
            new_rope["length"] = length
            new_rope["calc_hab"] = current_hab
            new_rope["label"] = f"{rope_element.get('label', 'Rope')} (seg {i + 1})"
            rope_segments.append(new_rope)
            current_hab += length

        return rope_segments

    # Distribute instruments across segments proportionally
    original_length = float(rope_element.get("length", 0))
    total_split_length = sum(split_lengths)

    # Scale split lengths to match original length
    if total_split_length != original_length:
        scale_factor = original_length / total_split_length
        scaled_lengths = [length * scale_factor for length in split_lengths]
        print(
            f"  Scaled segment lengths to match original {original_length}m: {[f'{l:.1f}m' for l in scaled_lengths]}"
        )
    else:
        scaled_lengths = split_lengths

    # Create rope segments
    rope_segments = []
    current_hab = rope_element.get("calc_hab", 0)

    # Distribute instruments across segments based on their HAB positions
    original_start_hab = rope_element.get("calc_hab", 0)
    original_end_hab = original_start_hab + original_length

    for i, segment_length in enumerate(scaled_lengths):
        segment_start_hab = current_hab
        segment_end_hab = current_hab + segment_length

        # Find instruments that belong in this segment
        segment_instruments = []
        for instrument in instruments:
            inst_hab = instrument.get("hab", 0)
            # Check if instrument falls within this segment's HAB range
            if segment_start_hab <= inst_hab <= segment_end_hab:
                segment_instruments.append(instrument)

        # Create rope segment
        new_rope = rope_element.copy()
        new_rope["position"] = str(start_position + i)
        new_rope["length"] = segment_length
        new_rope["calc_hab"] = current_hab
        new_rope["label"] = f"{rope_element.get('label', 'Rope')} (seg {i + 1})"

        rope_segments.append(new_rope)
        current_hab += segment_length

        print(
            f"  Segment {i + 1}: {segment_length:.1f}m, HAB {segment_start_hab:.1f}-{segment_end_hab:.1f}, {len(segment_instruments)} instruments"
        )

    return rope_segments


def calculate_total_printed_height(elements, image_metadata, config):
    """Calculate total printed height of all elements including instruments"""
    from mooring_diagram.tools import get_hardware_plot_height

    total_height = 0
    spacing_px = config["SPACING_PX"]
    scale_factor = config["SCALE_FACTOR"]
    image_dpi = config["IMAGE_DPI"]
    spacing_inches = (spacing_px * scale_factor) / image_dpi

    for i, element in enumerate(elements):
        element_height = get_hardware_plot_height(element, image_metadata, config)
        total_height += element_height

        # Add spacing between elements (except for last one)
        if i < len(elements) - 1:
            total_height += spacing_inches

    return total_height


def split_elements_for_columns(
    elements, rope_associations, image_metadata, config, target_columns
):
    """Split elements intelligently to distribute across target number of columns"""
    from mooring_diagram.tools import get_hardware_plot_height

    # Calculate target height per column
    total_height = calculate_total_printed_height(elements, image_metadata, config)
    target_height_per_column = total_height / target_columns

    print(f'Target height per column: {target_height_per_column:.2f}"')

    new_elements = []
    spacing_px = config["SPACING_PX"]
    scale_factor = config["SCALE_FACTOR"]
    image_dpi = config["IMAGE_DPI"]
    spacing_inches = (spacing_px * scale_factor) / image_dpi

    element_position_counter = 1000  # Start new positions from high number

    for element in elements:
        element_height = get_hardware_plot_height(element, image_metadata, config)

        if (
            element.get("hardware_type") == "rope"
            and element_height > target_height_per_column
        ):
            # This rope element is too tall for target column height, need to split it
            print(
                f'Splitting rope at position {element.get("position")} (height: {element_height:.2f}" > target: {target_height_per_column:.2f}")'
            )

            # Find instruments for this rope
            rope_position = element.get("position", "")
            associated_instruments = []
            for rope_info in rope_associations:
                if rope_info["element"].get("position", "") == rope_position:
                    associated_instruments = rope_info["instruments"]
                    break

            # Split rope to fit target column height
            split_ropes = split_rope_for_target_height(
                element,
                associated_instruments,
                image_metadata,
                config,
                target_height_per_column,
                element_position_counter,
            )
            new_elements.extend(split_ropes)
            element_position_counter += len(split_ropes)
        else:
            # Element fits within target height
            new_elements.append(element)

    return new_elements


def split_rope_for_target_height(
    rope_element, instruments, image_metadata, config, target_height, start_position
):
    """Split a rope element into segments that fit within target height"""
    if not instruments:
        return [rope_element]

    # Calculate available height for instruments in each segment
    base_rope_height = 0.3
    top_padding = 0.4
    bottom_padding = 0.4
    available_height_for_instruments = (
        target_height - base_rope_height - top_padding - bottom_padding
    )

    # Group instruments that can fit in available height
    instrument_groups = []
    current_group = []
    current_height = 0

    for instrument in instruments:
        # Get instrument height
        img_file = instrument.get("image", "")
        if img_file and img_file in image_metadata:
            scale_factor = config["SCALE_FACTOR"]
            image_dpi = config["IMAGE_DPI"]
            height_px = image_metadata[img_file]["height"]
            inst_height = (height_px * scale_factor) / image_dpi
        else:
            inst_height = 0.1

        # Add spacing (except for first instrument in group)
        spacing_height = 0
        if current_group:
            # Use same spacing logic as in drawing code
            prev_instrument = current_group[-1]
            hab_diff = abs(instrument.get("hab", 0) - prev_instrument.get("hab", 0))
            if hab_diff <= 5:  # INSTRUMENT_CLOSE_THRESHOLD_M
                spacing_px = 50  # INSTRUMENT_CLOSE_SPACING_PX
            else:
                spacing_px = 200  # INSTRUMENT_SPACING_PX
            spacing_height = (spacing_px * config["SCALE_FACTOR"]) / config["IMAGE_DPI"]

        test_height = current_height + spacing_height + inst_height

        if test_height <= available_height_for_instruments or not current_group:
            # Instrument fits or it's the first one (must include at least one)
            current_group.append(instrument)
            current_height = test_height
        else:
            # Start new group
            if current_group:
                instrument_groups.append(current_group)
            current_group = [instrument]
            current_height = inst_height

    # Add the last group
    if current_group:
        instrument_groups.append(current_group)

    # If only one group, return original element
    if len(instrument_groups) <= 1:
        return [rope_element]

    # Create rope segments based on instrument groups
    rope_segments = []
    original_length = float(rope_element.get("length", 0))
    original_start_hab = rope_element.get("calc_hab", 0)

    # Calculate length per segment based on instrument distribution
    total_instruments = len(instruments)
    current_hab = original_start_hab

    for i, group in enumerate(instrument_groups):
        # Calculate segment length based on group proportion
        group_proportion = len(group) / total_instruments
        segment_length = max(original_length * group_proportion, 1.0)  # Minimum 1m

        # Create new rope element
        new_rope = rope_element.copy()
        new_rope["position"] = str(start_position + i)
        new_rope["length"] = segment_length
        new_rope["calc_hab"] = current_hab
        new_rope["label"] = f"{rope_element.get('label', 'Rope')} (seg {i + 1})"

        # Update instrument HABs to be within this segment
        segment_start_hab = current_hab
        segment_end_hab = current_hab + segment_length

        for j, instrument in enumerate(group):
            # Distribute instruments evenly within segment
            if len(group) == 1:
                instrument["hab"] = segment_start_hab + segment_length / 2
            else:
                progress = j / (len(group) - 1)
                instrument["hab"] = segment_start_hab + progress * segment_length

        rope_segments.append(new_rope)
        current_hab += segment_length

    segment_lengths_str = [f"{seg.get('length'):.1f}m" for seg in rope_segments]
    print(f"  Split into {len(rope_segments)} segments: {segment_lengths_str}")
    return rope_segments


def split_oversized_rope_sections(
    inline_elements, rope_associations, image_metadata, config, max_height=11.0
):
    """Split rope sections that exceed maximum printable height"""
    from mooring_diagram.tools import get_hardware_plot_height

    new_elements = []
    element_position_counter = (
        1000  # Start new positions from high number to avoid conflicts
    )

    for element in inline_elements:
        if element.get("hardware_type") == "rope":
            # Calculate current height with instruments
            current_height = get_hardware_plot_height(element, image_metadata, config)

            # Find instruments for this rope for debugging
            rope_position = element.get("position", "")
            associated_instruments = []
            for rope_info in rope_associations:
                if rope_info["element"].get("position", "") == rope_position:
                    associated_instruments = rope_info["instruments"]
                    break

            if len(associated_instruments) > 10:
                print(
                    f'DEBUG - Rope {rope_position}: calculated height={current_height:.2f}", {len(associated_instruments)} instruments, max_height={max_height}'
                )

            if current_height <= max_height:
                # Rope fits, keep as-is
                new_elements.append(element)
            else:
                # Rope is too tall, need to split it
                print(
                    f'Splitting rope at position {element.get("position")} (height: {current_height:.2f}" > {max_height}")'
                )

                # Find instruments for this rope
                rope_position = element.get("position", "")
                associated_instruments = []
                for rope_info in rope_associations:
                    if rope_info["element"].get("position", "") == rope_position:
                        associated_instruments = rope_info["instruments"]
                        break

                # Split rope and distribute instruments
                split_ropes = split_rope_with_instruments(
                    element,
                    associated_instruments,
                    image_metadata,
                    config,
                    max_height,
                    element_position_counter,
                )
                new_elements.extend(split_ropes)
                element_position_counter += len(split_ropes)
        else:
            # Non-rope element, keep as-is
            new_elements.append(element)

    return new_elements


def split_rope_with_instruments(
    rope_element, instruments, image_metadata, config, max_height, start_position
):
    """Split a rope element into multiple segments to fit within max_height"""
    if not instruments:
        # No instruments, just return original rope
        return [rope_element]

    # Calculate base rope height and padding
    base_rope_height = 0.3
    top_padding = 0.4
    bottom_padding = 0.4
    available_height_for_instruments = (
        max_height - base_rope_height - top_padding - bottom_padding
    )

    # Group instruments that can fit in available height
    instrument_groups = []
    current_group = []
    current_height = 0

    for instrument in instruments:
        # Get instrument height
        img_file = instrument.get("image", "")
        if img_file and img_file in image_metadata:
            scale_factor = config["SCALE_FACTOR"]
            image_dpi = config["IMAGE_DPI"]
            height_px = image_metadata[img_file]["height"]
            inst_height = (height_px * scale_factor) / image_dpi
        else:
            inst_height = 0.1

        # Add spacing (except for first instrument in group)
        spacing_height = 0
        if current_group:
            # Use same spacing logic as in drawing code
            prev_instrument = current_group[-1]
            hab_diff = abs(instrument.get("hab", 0) - prev_instrument.get("hab", 0))
            if hab_diff <= 5:  # INSTRUMENT_CLOSE_THRESHOLD_M
                spacing_px = 50  # INSTRUMENT_CLOSE_SPACING_PX
            else:
                spacing_px = 200  # INSTRUMENT_SPACING_PX
            spacing_height = (spacing_px * config["SCALE_FACTOR"]) / config["IMAGE_DPI"]

        test_height = current_height + spacing_height + inst_height

        if test_height <= available_height_for_instruments or not current_group:
            # Instrument fits or it's the first one (must include at least one)
            current_group.append(instrument)
            current_height = test_height
        else:
            # Start new group
            if current_group:
                instrument_groups.append(current_group)
            current_group = [instrument]
            current_height = inst_height

    # Add the last group
    if current_group:
        instrument_groups.append(current_group)

    # Create rope segments
    rope_segments = []
    original_length = float(rope_element.get("length", 0))
    original_start_hab = rope_element.get("calc_hab", 0)

    if len(instrument_groups) <= 1:
        # All instruments fit in one segment, return original
        return [rope_element]

    # Calculate length per segment based on instrument distribution
    total_instruments = len(instruments)
    segment_lengths = []
    for group in instrument_groups:
        group_proportion = len(group) / total_instruments
        segment_length = original_length * group_proportion
        segment_lengths.append(max(segment_length, 1.0))  # Minimum 1m per segment

    # Create rope segments
    current_hab = original_start_hab
    current_position = start_position

    for i, (group, segment_length) in enumerate(
        zip(instrument_groups, segment_lengths)
    ):
        # Create new rope element
        new_rope = rope_element.copy()
        new_rope["position"] = str(current_position + i)
        new_rope["length"] = segment_length
        new_rope["calc_hab"] = current_hab
        new_rope["label"] = f"{rope_element.get('label', 'Rope')} (segment {i + 1})"

        # Update instrument HABs to be within this segment
        segment_start_hab = current_hab
        segment_end_hab = current_hab + segment_length

        for j, instrument in enumerate(group):
            # Distribute instruments evenly within segment
            if len(group) == 1:
                instrument["hab"] = segment_start_hab + segment_length / 2
            else:
                progress = j / (len(group) - 1)
                instrument["hab"] = segment_start_hab + progress * segment_length

        rope_segments.append(new_rope)
        current_hab += segment_length

    segment_lengths_str = [f"{seg.get('length'):.1f}m" for seg in rope_segments]
    print(f"  Split into {len(rope_segments)} segments: {segment_lengths_str}")
    return rope_segments


def associate_instruments_with_ropes(inline_elements, clamp_elements, config):
    """Associate clamp instruments with rope elements based on HAB values"""
    # Find rope elements and their HAB ranges
    rope_elements = []
    for element in inline_elements:
        if element.get("hardware_type") == "rope":
            rope_start_hab = element.get("hab_bottom", 0)
            rope_end_hab = element.get(
                "hab_top", rope_start_hab + float(element.get("length", 0))
            )

            # Found rope element
            rope_elements.append(
                {
                    "element": element,
                    "start_hab": rope_start_hab,
                    "end_hab": rope_end_hab,
                    "instruments": [],
                }
            )

    # Process rope and clamp associations

    # Associate instruments with ropes
    for instrument in clamp_elements:
        instrument_hab = instrument.get("hab", 0)
        # Convert depth to HAB if needed
        if "depth" in instrument and instrument_hab == 0:
            waterdepth = config.get("waterdepth", 700)  # Get from config
            instrument_hab = waterdepth + instrument["depth"]
            instrument["hab"] = instrument_hab

        # Find which rope this instrument belongs to
        for rope_info in rope_elements:
            if rope_info["start_hab"] <= instrument_hab <= rope_info["end_hab"]:
                rope_info["instruments"].append(instrument)
                break

    # Sort instruments within each rope by HAB
    for rope_info in rope_elements:
        rope_info["instruments"].sort(key=lambda x: x.get("hab", 0))

    return rope_elements


def process_hardware_config(config):
    """Process hardware config file - inline elements with associated clamp instruments"""
    inline_elements = config.get("inline", [])
    clamp_elements = config.get("clamp", [])

    # Mark element types for different processing
    for element in inline_elements:
        element["element_type"] = "inline"
        element["position_int"] = int(element.get("position", 0))

    for element in clamp_elements:
        element["element_type"] = "clamp"
        element["position_int"] = int(element.get("clamp_id", 0))

    # Sort by position
    inline_elements.sort(key=lambda x: x["position_int"])

    # Calculate cumulative heights from anchor upwards
    inline_elements = calculate_cumulative_heights(inline_elements)

    # Associate instruments with ropes
    rope_associations = associate_instruments_with_ropes(
        inline_elements, clamp_elements, config
    )

    # Store rope associations for later use
    for element in inline_elements:
        element["rope_associations"] = rope_associations

    # Check for manual column breaks and apply them
    inline_elements = apply_manual_column_breaks(
        inline_elements, rope_associations, clamp_elements, config
    )

    return inline_elements


def update_yaml_with_calc_hab(config_path, elements):
    """Update the original YAML file with calculated calc_hab values"""
    # Load the original config to preserve structure and comments
    with open(config_path, "r") as f:
        original_lines = f.readlines()

    # Create a lookup of position to calc_hab
    calc_hab_lookup = {}
    for element in elements:
        position = element.get("position", "")
        calc_hab = element.get("calc_hab", 0)
        calc_hab_lookup[position] = calc_hab

    # Process each line and add calc_hab where appropriate
    new_lines = []
    in_inline_section = False
    current_position = None

    for line in original_lines:
        stripped = line.strip()

        # Track if we're in inline section
        if stripped == "inline:":
            in_inline_section = True
            new_lines.append(line)
            continue
        elif stripped.startswith("clamp:") or (
            stripped and not line.startswith(" ") and not line.startswith("-")
        ):
            in_inline_section = False
            new_lines.append(line)
            continue

        # If we're in inline section, look for position lines
        if in_inline_section and stripped.startswith("position:"):
            # Extract position value
            position_parts = stripped.split("'")
            if len(position_parts) >= 2:
                current_position = position_parts[1]
            new_lines.append(line)
            continue

        # Add calc_hab after length line for current position
        if (
            in_inline_section
            and current_position
            and stripped.startswith("length:")
            and current_position in calc_hab_lookup
        ):
            new_lines.append(line)
            # Add calc_hab line with same indentation as length
            indent = line[: len(line) - len(line.lstrip())]
            calc_hab_value = calc_hab_lookup[current_position]
            new_lines.append(f"{indent}calc_hab: {calc_hab_value}\n")
            current_position = None  # Reset so we don't add multiple times
            continue

        new_lines.append(line)

    # Write the updated file
    with open(config_path, "w") as f:
        f.writelines(new_lines)

    print(f"Updated {config_path} with calc_hab values")


def calculate_hab_based_positions(elements, image_metadata, config):
    """Calculate positions using sequential spacing, but elements are already HAB-sorted"""
    if not elements:
        return []

    from mooring_diagram.tools import (
        get_hardware_plot_height,
        calculate_hardware_move_distance,
    )

    positions = []
    current_y_inches = 0.0

    for i, element in enumerate(elements):
        height_inches = get_hardware_plot_height(element, image_metadata, config)
        # Get HAB value - clamp elements use 'hab', inline use 'hab_bottom'
        if element.get("category") == "clamp":
            element_hab = element.get("hab", 0)
        else:
            element_hab = element.get("hab_bottom", 0)

        # Find anchor and place it at y=0 (bottom of anchor at y=0)
        if element.get("hardware_type") == "anchor_weight":
            element_y = height_inches / 2  # Center anchor so bottom is at y=0
            print(
                f'  Anchor at HAB {element_hab:.1f}m positioned at y={element_y:.2f}" (bottom at y=0)'
            )
        elif i == 0:
            # First element: start with element height/2
            element_y = height_inches / 2
            print(
                f'  First element at HAB {element_hab:.1f}m positioned at y={element_y:.2f}"'
            )
        else:
            # Calculate spacing from previous element using normal spacing logic
            prev_element = elements[i - 1]
            if prev_element.get("hardware_type") == "anchor_weight":
                # Previous was anchor, start building up from anchor
                element_y = (
                    current_y_inches + height_inches / 2 + 0.3
                )  # Small gap above anchor
                print(
                    f'  Element at HAB {element_hab:.1f}m (after anchor) positioned at y={element_y:.2f}"'
                )
            else:
                # Normal spacing calculation
                move_distance = calculate_hardware_move_distance(
                    element, prev_element, image_metadata, config
                )
                element_y = current_y_inches + move_distance
                print(
                    f'  Element at HAB {element_hab:.1f}m positioned at y={element_y:.2f}" (move: {move_distance:.2f})'
                )

        positions.append(
            {"element": element, "y": element_y, "height_inches": height_inches}
        )

        print(
            f'  DEBUG MAIN: HAB {element_hab:6.1f}m -> y={element_y:6.2f}" : {element.get("label", "Unknown")}'
        )
        current_y_inches = element_y

    # Print summary of all positions for debugging
    print("\nFinal positioning summary:")
    for pos in positions:
        element = pos["element"]
        # Get HAB value - clamp elements use 'hab', inline use 'hab_bottom'
        if element.get("category") == "clamp":
            hab = element.get("hab", 0)
        else:
            hab = element.get("hab_bottom", 0)
        y_pos = pos["y"]
        label = element.get("label", "Unknown")
        print(f'  HAB {hab:6.1f}m -> y={y_pos:6.2f}" : {label}')

    return positions


def crop_png_whitespace(png_path, margin=20):
    """Crop whitespace from PNG image, keeping a small margin"""
    try:
        # Open the image
        img = Image.open(png_path)

        # Convert to RGBA if needed
        if img.mode != "RGBA":
            img = img.convert("RGBA")

        # Get the bounding box of non-transparent content
        # For matplotlib images, look for non-white pixels
        bbox = None
        if img.mode == "RGBA":
            # Create a mask for non-transparent pixels
            alpha = img.split()[-1]
            bbox = alpha.getbbox()

        if bbox is None:
            # Fallback: look for non-white content
            # Convert to grayscale and find non-white pixels
            gray = img.convert("L")
            # Threshold: anything not pure white (255) is content
            threshold = 250  # Slightly below pure white to catch anti-aliasing
            bbox = gray.point(lambda x: 0 if x > threshold else 255, mode="1").getbbox()

        if bbox:
            # Add margin to the bounding box
            left, top, right, bottom = bbox
            width, height = img.size

            # Add margin but don't go outside image bounds
            left = max(0, left - margin)
            top = max(0, top - margin)
            right = min(width, right + margin)
            bottom = min(height, bottom + margin)

            # Crop the image
            cropped_img = img.crop((left, top, right, bottom))

            # Save the cropped image
            cropped_img.save(png_path)

            print(
                f"Cropped {png_path}: {width}x{height} -> {right - left}x{bottom - top} ({((right - left) * (bottom - top)) // (width * height) * 100:.1f}% of original)"
            )
            return True
        else:
            print(f"No content found to crop in {png_path}")
            return False

    except Exception as e:
        print(f"Error cropping {png_path}: {e}")
        return False


def measure_content_bounds(png_path):
    """Measure the actual content bounds in inches from a generated PNG"""
    try:
        from PIL import Image

        # Open the image
        img = Image.open(png_path)

        # Convert to grayscale and find content bounds
        gray = img.convert("L")

        # Create binary mask: anything not pure white (255) is content
        threshold = 250  # Slightly below pure white to catch anti-aliasing
        binary = gray.point(lambda x: 0 if x > threshold else 255, mode="1")

        # Get bounding box of content
        bbox = binary.getbbox()

        if bbox:
            left, top, right, bottom = bbox

            # Convert pixel dimensions to inches (assuming 300 DPI)
            dpi = 300
            content_width_inches = (right - left) / dpi
            content_height_inches = (bottom - top) / dpi

            # Clean up temp file
            os.remove(png_path)

            return (content_width_inches, content_height_inches)
        else:
            print("No content found in measurement image")
            return None

    except Exception as e:
        print(f"Error measuring content bounds: {e}")
        return None


def calculate_hardware_layout(elements, image_metadata):
    """Calculate layout positions for hardware elements with HAB-based positioning"""
    expanded_elements = expand_repeats_hardware(elements)
    # Keep elements in HAB-sorted order and use custom positioning
    sorted_elements = expanded_elements

    # Use custom HAB-based layout calculation
    positions = calculate_hab_based_positions(sorted_elements, image_metadata, CONFIG)

    # Convert to the format expected by the rest of the system
    center_x = PAGE_WIDTH / 2
    layout = {"elements": [], "center_x": center_x}

    for pos in positions:
        # All elements are inline hardware, center them
        layout["elements"].append(
            {
                "element": pos["element"],
                "x": center_x,
                "y": pos["y"],
                "height_inches": pos["height_inches"],
            }
        )

    return layout


def generate_hardware_diagram(
    config_path, output_path=None, dpi=300, use_depth=False, use_hab=False
):
    """Generate hardware mooring diagram from configuration file"""
    # Load data
    config = load_mooring_config(config_path)
    image_metadata = load_image_metadata()

    # Process hardware configuration to create enriched YAML first
    elements = process_hardware_config(config)

    if not elements:
        print("No inline or clamp elements found in configuration")
        return None

    # Create enriched YAML with HAB ranges and clamp mappings
    clamp_elements = config.get("clamp", [])
    enriched_yaml_path = create_enriched_yaml(
        config_path, elements, clamp_elements, config
    )

    # Don't modify the original YAML file - keep it pristine
    # update_yaml_with_calc_hab(config_path, elements)

    # Now load and use the enriched YAML for diagram generation
    enriched_config = load_mooring_config(enriched_yaml_path)

    # Use enriched elements for diagram generation
    enriched_elements = enriched_config.get("inline", [])
    enriched_clamp_elements = enriched_config.get("clamp", [])

    # Re-associate instruments with ropes for the enriched elements
    print("Re-associating instruments with ropes for enriched elements...")
    rope_associations = associate_instruments_with_ropes(
        enriched_elements, enriched_clamp_elements, enriched_config
    )

    # Store rope associations in each element for drawing
    for element in enriched_elements:
        element["rope_associations"] = rope_associations

    # Setup output directory
    if output_path is None:
        os.makedirs("diagrams", exist_ok=True)
        output_dir = "diagrams"
    else:
        output_dir = os.path.dirname(output_path) or "diagrams"
        os.makedirs(output_dir, exist_ok=True)

    # Add flags to CONFIG for this run
    current_config = CONFIG.copy()
    current_config.update(enriched_config)  # Use enriched config
    current_config["USE_DEPTH"] = use_depth
    current_config["USE_HAB"] = use_hab
    current_config["WATERDEPTH"] = enriched_config.get("waterdepth", 0)

    # Skip rope splitting for unlimited height mode
    print("Unlimited height mode: skipping rope splitting")
    # enriched_elements = split_oversized_rope_sections(enriched_elements, rope_associations, image_metadata, current_config, max_height=10.0)

    # Re-associate instruments after rope splitting
    if enriched_elements:  # Only if we got elements back
        rope_associations = associate_instruments_with_ropes(
            enriched_elements, enriched_clamp_elements, enriched_config
        )
        for element in enriched_elements:
            element["rope_associations"] = rope_associations

    # Use only inline elements for main HAB-based layout
    # Clamp instruments will be positioned by rope positioning logic for proper spacing
    all_elements = enriched_elements.copy()

    # Sort inline elements by HAB bottom in ascending order
    all_elements.sort(key=lambda x: x.get("hab_bottom", 0), reverse=False)

    print(
        f"Processing {len(enriched_elements)} inline elements for HAB sorting, {len(enriched_clamp_elements)} clamp elements will be positioned on ropes"
    )

    # Restore rope associations for rope elements (needed for rope length annotations)
    for element in enriched_elements:
        if element.get("hardware_type") == "rope":
            element["rope_associations"] = rope_associations
        else:
            element["rope_associations"] = {}

    # Calculate layout for all elements using HAB-based positioning
    layout = calculate_hardware_layout(all_elements, image_metadata)

    # Create one continuous page instead of splitting
    total_elements = len(layout["elements"])
    print(f"Processing {total_elements} hardware elements in unlimited height mode")

    # Create a single page with all elements
    # Use left column with top_down direction so anchor ends up at bottom (y=0)
    page_data = {
        "left": layout[
            "elements"
        ],  # Put all elements in left column for top_down layout
        "right": [],
        "has_anchor": any(
            elem["element"].get("hardware_type") == "anchor_weight"
            for elem in layout["elements"]
        ),
    }

    # Generate single continuous page
    output_paths = []
    # Use config filename base instead of YAML name field for consistent naming
    from pathlib import Path

    config_base = Path(config_path).stem.replace("_manual.mooring", "")
    mooring_name = config_base

    # Two-pass plotting: first measure, then plot with exact size
    print("First pass: measuring content bounds...")

    # First pass: generate with unlimited height to measure content
    temp_page_path = generate_single_page(
        page_data,
        {**config, **current_config},
        image_metadata,
        1,  # page_num = 1
        1,  # total_pages = 1
        output_dir,
        dpi,
        temp_file=True,
        skip_metadata=True,  # Skip metadata for measurement pass
        debug_mode=False,  # Don't keep temp measurement files by default
    )

    # Calculate content bounds from actual element positions
    max_y = max(pos["y"] + pos["height_inches"] / 2 for pos in layout["elements"])
    min_y = min(pos["y"] - pos["height_inches"] / 2 for pos in layout["elements"])
    content_height = max_y - min_y + 1.0  # Add margin
    content_width = 5.5  # Fixed width

    print(
        f'Calculated content from element positions: {content_width:.2f}" x {content_height:.2f}"'
    )
    print(f'Element y-range: {min_y:.2f}" to {max_y:.2f}"')

    # Clean up temp measurement file if it exists and is not a debug file
    if (
        temp_page_path
        and "_temp_measure" not in temp_page_path
        and os.path.exists(temp_page_path)
    ):
        try:
            os.remove(temp_page_path)
        except:
            pass  # Ignore cleanup errors

    # Update config with exact sizing for second pass
    exact_config = {**config, **current_config}
    exact_config["PAGE_WIDTH"] = content_width + 1.0  # Small margin
    exact_config["PAGE_HEIGHT"] = content_height + 1.0  # Small margin
    exact_config["Y_LIMIT_TOP"] = content_height
    exact_config["Y_LIMIT_BOTTOM"] = min_y - 0.5  # Start slightly below lowest element

    print("Second pass: plotting with exact dimensions...")

    # Second pass: generate with exact dimensions
    page_path = generate_single_page(
        page_data,
        exact_config,
        image_metadata,
        1,  # page_num = 1
        1,  # total_pages = 1
        output_dir,
        dpi,
        skip_metadata=True,  # Skip metadata box - will be added in PDF assembly
    )

    output_paths.append(page_path)

    # Single page output - no need for multi-page PDF combining
    if False:  # Disable multi-page logic
        combined_pdf_path = f"{output_dir}/{mooring_name}_hardware.pdf"
        try:
            # Try different PDF library imports
            try:
                from pypdf import PdfWriter, PdfReader
            except ImportError:
                from PyPDF2 import PdfWriter, PdfReader

            writer = PdfWriter()

            # Add each page PDF to the combined PDF
            for output_path in output_paths:
                pdf_path = output_path.replace(".png", ".pdf")
                if os.path.exists(pdf_path):
                    with open(pdf_path, "rb") as pdf_file:
                        reader = PdfReader(pdf_file)
                        for page in reader.pages:
                            writer.add_page(page)

            # Save the combined PDF
            with open(combined_pdf_path, "wb") as output_file:
                writer.write(output_file)

            print(f"Multi-page hardware PDF saved to: {combined_pdf_path}")

            # Delete individual page PDFs after successful combination
            for output_path in output_paths:
                pdf_path = output_path.replace(".png", ".pdf")
                if os.path.exists(pdf_path):
                    os.remove(pdf_path)
                    print(f"Cleaned up: {pdf_path}")

        except ImportError as e:
            print(f"Warning: PDF library not available ({e})")
            print("Individual page PDFs are available instead.")

    if len(output_paths) == 1:
        print(f"Hardware mooring diagram saved to: {output_paths[0]}")
        return output_paths[0]
    else:
        print(f"Hardware mooring diagram saved as {len(output_paths)} pages")
        return output_paths


def main():
    """Command line interface"""
    parser = argparse.ArgumentParser(description="Generate hardware mooring diagrams")
    parser.add_argument(
        "config_file", help="Path to hardware mooring YAML configuration file"
    )
    parser.add_argument("-o", "--output", help="Output file path")
    parser.add_argument(
        "--dpi", type=int, default=300, help="Output resolution in DPI (default: 300)"
    )
    parser.add_argument(
        "--use-depth",
        action="store_true",
        help="Display instrument depths instead of HAB values",
    )
    parser.add_argument(
        "--use-hab",
        action="store_true",
        help="Display height above bottom (HAB) values for hardware diagrams",
    )

    args = parser.parse_args()

    # Generate hardware diagram
    generate_hardware_diagram(
        args.config_file, args.output, args.dpi, args.use_depth, args.use_hab
    )


if __name__ == "__main__":
    main()
