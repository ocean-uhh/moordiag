"""Hardware Mooring Diagram Generator.

Generates engineering/technical mooring diagrams focused on hardware components
from YAML configuration files with separate inline and clamp sections.
"""

from __future__ import annotations

import contextlib
import os
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml
from PIL import Image

from .page_generator import generate_single_page
from .readers import load_image_metadata, load_mooring_config
from .tools import expand_repeats_hardware

# === USER EDITABLE PARAMETERS ===
SCALE_FACTOR = 0.008
SPACING_PX = 90
REPEAT_SPACING_PX = 20
CLAMP_OFFSET_PX = 80

INSTRUMENT_SPACING_PX = 100
INSTRUMENT_CLOSE_SPACING_PX = 25
INSTRUMENT_CLOSE_THRESHOLD_M = 5

PAGE_WIDTH = 8.27
PAGE_HEIGHT = 11.69 * 10
IMAGE_DPI = 3.0
MARGIN_TOP = 2.0
Y_LIMIT_TOP = PAGE_HEIGHT - 2.0
Y_LIMIT_BOTTOM = 2.0
# ================================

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


def calculate_cumulative_heights(
    elements: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Calculate cumulative height from anchor upwards using element lengths."""
    reversed_elements = list(reversed(elements))
    cumulative_height = 0.0

    for element in reversed_elements:
        length = float(element.get("length", 0))
        element["hab_bottom"] = cumulative_height
        element["hab_top"] = cumulative_height + length
        cumulative_height += length

    return elements


def create_enriched_yaml(
    config_path: str | Path,
    inline_elements: list[dict[str, Any]],
    clamp_elements: list[dict[str, Any]],
    config: dict[str, Any],
    output_dir: str | Path | None = None,
) -> Path:
    """Create an enriched YAML file with calculated HAB ranges."""
    base_path = Path(config_path)
    base_stem = base_path.with_suffix("").stem  # e.g. dsK1_manual (drops .mooring)
    filename = f"{base_stem}_enriched.mooring.yaml"
    out_dir = Path(output_dir) if output_dir else base_path.parent
    enriched_path = out_dir / filename

    enriched_config = deepcopy(config)

    enriched_inline = []
    for element in inline_elements:
        enriched_element = deepcopy(element)
        enriched_element["hab_bottom"] = round(element.get("hab_bottom", 0), 2)
        enriched_element["hab_top"] = round(element.get("hab_top", 0), 2)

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

    enriched_config["inline"] = enriched_inline

    enriched_clamp = []
    for clamp_element in clamp_elements:
        enriched_clamp_element = deepcopy(clamp_element)
        fields_to_remove = ["element_type", "position_int"]
        for field in fields_to_remove:
            enriched_clamp_element.pop(field, None)
        enriched_clamp.append(enriched_clamp_element)

    enriched_config["clamp"] = enriched_clamp

    with Path(enriched_path).open("w") as f:
        yaml.dump(enriched_config, f, default_flow_style=False, sort_keys=False)

    print(f"Enriched YAML saved to: {enriched_path}")
    return enriched_path


def apply_manual_column_breaks(
    inline_elements: list[dict[str, Any]],
    rope_associations: list[dict[str, Any]],
    clamp_elements: list[dict[str, Any]],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Apply manual column breaks specified in the YAML config."""
    manual_breaks = config.get("manual_column_breaks", [])

    if not manual_breaks:
        print("No manual column breaks specified")
        return inline_elements

    print(f"Applying {len(manual_breaks)} manual column breaks")

    element_position_counter = 1000

    for break_spec in manual_breaks:
        rope_position = str(break_spec.get("rope_position", ""))
        split_lengths = break_spec.get("split_lengths", [])

        if not rope_position or not split_lengths:
            print(f"Invalid break spec: {break_spec}")
            continue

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

        associated_instruments = []
        for rope_info in rope_associations:
            if rope_info["element"].get("position", "") == rope_position:
                associated_instruments = rope_info["instruments"]
                break

        split_ropes = split_rope_manually(
            rope_element,
            associated_instruments,
            split_lengths,
            element_position_counter,
        )

        inline_elements = (
            inline_elements[:rope_index]
            + split_ropes
            + inline_elements[rope_index + 1 :]
        )
        element_position_counter += len(split_ropes)

        inline_elements = calculate_cumulative_heights(inline_elements)

        rope_associations = associate_instruments_with_ropes(
            inline_elements, clamp_elements, config
        )

        for element in inline_elements:
            element["rope_associations"] = rope_associations

    return inline_elements


def split_rope_manually(
    rope_element: dict[str, Any],
    instruments: list[dict[str, Any]],
    split_lengths: list[float],
    start_position: int,
) -> list[dict[str, Any]]:
    """Split a rope element into manual segments with specified lengths."""
    print(
        f"Manually splitting rope {rope_element.get('position')} into segments: {split_lengths}"
    )

    if not instruments:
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

    original_length = float(rope_element.get("length", 0))
    total_split_length = sum(split_lengths)

    if total_split_length != original_length:
        scale_factor = original_length / total_split_length
        scaled_lengths = [length * scale_factor for length in split_lengths]
        print(
            f"  Scaled segment lengths to match original {original_length}m: {[f'{seg:.1f}m' for seg in scaled_lengths]}"
        )
    else:
        scaled_lengths = split_lengths

    rope_segments = []
    current_hab = rope_element.get("calc_hab", 0)

    _original_start_hab = rope_element.get("calc_hab", 0)

    for i, segment_length in enumerate(scaled_lengths):
        segment_start_hab = current_hab
        segment_end_hab = current_hab + segment_length

        segment_instruments = []
        for instrument in instruments:
            inst_hab = instrument.get("hab", 0)
            if segment_start_hab <= inst_hab <= segment_end_hab:
                segment_instruments.append(instrument)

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


def calculate_total_printed_height(
    elements: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
) -> float:
    """Calculate total printed height of all elements including instruments."""
    from .tools import get_hardware_plot_height

    total_height = 0
    spacing_px = config["SPACING_PX"]
    scale_factor = config["SCALE_FACTOR"]
    image_dpi = config["IMAGE_DPI"]
    spacing_inches = (spacing_px * scale_factor) / image_dpi

    for i, element in enumerate(elements):
        element_height = get_hardware_plot_height(element, image_metadata, config)
        total_height += element_height

        if i < len(elements) - 1:
            total_height += spacing_inches

    return total_height


def split_elements_for_columns(
    elements: list[dict[str, Any]],
    rope_associations: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
    target_columns: int,
) -> list[dict[str, Any]]:
    """Split elements intelligently to distribute across target number of columns."""
    from .tools import get_hardware_plot_height

    total_height = calculate_total_printed_height(elements, image_metadata, config)
    target_height_per_column = total_height / target_columns

    print(f'Target height per column: {target_height_per_column:.2f}"')

    new_elements = []
    _spacing_px = config["SPACING_PX"]
    _scale_factor = config["SCALE_FACTOR"]
    _image_dpi = config["IMAGE_DPI"]
    element_position_counter = 1000

    for element in elements:
        element_height = get_hardware_plot_height(element, image_metadata, config)

        if (
            element.get("hardware_type") == "rope"
            and element_height > target_height_per_column
        ):
            print(
                f'Splitting rope at position {element.get("position")} (height: {element_height:.2f}" > target: {target_height_per_column:.2f}")'
            )

            rope_position = element.get("position", "")
            associated_instruments = []
            for rope_info in rope_associations:
                if rope_info["element"].get("position", "") == rope_position:
                    associated_instruments = rope_info["instruments"]
                    break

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
            new_elements.append(element)

    return new_elements


def split_rope_for_target_height(
    rope_element: dict[str, Any],
    instruments: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
    target_height: float,
    start_position: int,
) -> list[dict[str, Any]]:
    """Split a rope element into segments that fit within target height."""
    if not instruments:
        return [rope_element]

    base_rope_height = 0.3
    top_padding = 0.4
    bottom_padding = 0.4
    available_height_for_instruments = (
        target_height - base_rope_height - top_padding - bottom_padding
    )

    instrument_groups = []
    current_group = []
    current_height = 0

    for instrument in instruments:
        img_file = instrument.get("image", "")
        if img_file and img_file in image_metadata:
            scale_factor = config["SCALE_FACTOR"]
            image_dpi = config["IMAGE_DPI"]
            height_px = image_metadata[img_file]["height"]
            inst_height = (height_px * scale_factor) / image_dpi
        else:
            inst_height = 0.1

        spacing_height = 0
        if current_group:
            prev_instrument = current_group[-1]
            hab_diff = abs(instrument.get("hab", 0) - prev_instrument.get("hab", 0))
            spacing_px = 50 if hab_diff <= 5 else 200
            spacing_height = (spacing_px * config["SCALE_FACTOR"]) / config["IMAGE_DPI"]

        test_height = current_height + spacing_height + inst_height

        if test_height <= available_height_for_instruments or not current_group:
            current_group.append(instrument)
            current_height = test_height
        else:
            if current_group:
                instrument_groups.append(current_group)
            current_group = [instrument]
            current_height = inst_height

    if current_group:
        instrument_groups.append(current_group)

    if len(instrument_groups) <= 1:
        return [rope_element]

    rope_segments = []
    original_length = float(rope_element.get("length", 0))
    original_start_hab = rope_element.get("calc_hab", 0)

    total_instruments = len(instruments)
    current_hab = original_start_hab

    for i, group in enumerate(instrument_groups):
        group_proportion = len(group) / total_instruments
        segment_length = max(original_length * group_proportion, 1.0)

        new_rope = rope_element.copy()
        new_rope["position"] = str(start_position + i)
        new_rope["length"] = segment_length
        new_rope["calc_hab"] = current_hab
        new_rope["label"] = f"{rope_element.get('label', 'Rope')} (seg {i + 1})"

        segment_start_hab = current_hab

        for j, instrument in enumerate(group):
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
    inline_elements: list[dict[str, Any]],
    rope_associations: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
    max_height: float = 11.0,
) -> list[dict[str, Any]]:
    """Split rope sections that exceed maximum printable height."""
    from .tools import get_hardware_plot_height

    new_elements = []
    element_position_counter = 1000

    for element in inline_elements:
        if element.get("hardware_type") == "rope":
            current_height = get_hardware_plot_height(element, image_metadata, config)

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
                new_elements.append(element)
            else:
                print(
                    f'Splitting rope at position {element.get("position")} (height: {current_height:.2f}" > {max_height}")'
                )

                rope_position = element.get("position", "")
                associated_instruments = []
                for rope_info in rope_associations:
                    if rope_info["element"].get("position", "") == rope_position:
                        associated_instruments = rope_info["instruments"]
                        break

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
            new_elements.append(element)

    return new_elements


def split_rope_with_instruments(
    rope_element: dict[str, Any],
    instruments: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
    max_height: float,
    start_position: int,
) -> list[dict[str, Any]]:
    """Split a rope element into multiple segments to fit within max_height."""
    if not instruments:
        return [rope_element]

    base_rope_height = 0.3
    top_padding = 0.4
    bottom_padding = 0.4
    available_height_for_instruments = (
        max_height - base_rope_height - top_padding - bottom_padding
    )

    instrument_groups = []
    current_group = []
    current_height = 0

    for instrument in instruments:
        img_file = instrument.get("image", "")
        if img_file and img_file in image_metadata:
            scale_factor = config["SCALE_FACTOR"]
            image_dpi = config["IMAGE_DPI"]
            height_px = image_metadata[img_file]["height"]
            inst_height = (height_px * scale_factor) / image_dpi
        else:
            inst_height = 0.1

        spacing_height = 0
        if current_group:
            prev_instrument = current_group[-1]
            hab_diff = abs(instrument.get("hab", 0) - prev_instrument.get("hab", 0))
            spacing_px = 50 if hab_diff <= 5 else 200
            spacing_height = (spacing_px * config["SCALE_FACTOR"]) / config["IMAGE_DPI"]

        test_height = current_height + spacing_height + inst_height

        if test_height <= available_height_for_instruments or not current_group:
            current_group.append(instrument)
            current_height = test_height
        else:
            if current_group:
                instrument_groups.append(current_group)
            current_group = [instrument]
            current_height = inst_height

    if current_group:
        instrument_groups.append(current_group)

    rope_segments = []
    original_length = float(rope_element.get("length", 0))
    original_start_hab = rope_element.get("calc_hab", 0)

    if len(instrument_groups) <= 1:
        return [rope_element]

    total_instruments = len(instruments)
    segment_lengths = []
    for group in instrument_groups:
        group_proportion = len(group) / total_instruments
        segment_length = original_length * group_proportion
        segment_lengths.append(max(segment_length, 1.0))

    current_hab = original_start_hab
    current_position = start_position

    for i, (group, segment_length) in enumerate(
        zip(instrument_groups, segment_lengths)
    ):
        new_rope = rope_element.copy()
        new_rope["position"] = str(current_position + i)
        new_rope["length"] = segment_length
        new_rope["calc_hab"] = current_hab
        new_rope["label"] = f"{rope_element.get('label', 'Rope')} (segment {i + 1})"

        segment_start_hab = current_hab

        for j, instrument in enumerate(group):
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


def associate_instruments_with_ropes(
    inline_elements: list[dict[str, Any]],
    clamp_elements: list[dict[str, Any]],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Associate clamp instruments with rope elements based on HAB values."""
    rope_elements = []
    for element in inline_elements:
        if element.get("hardware_type") == "rope":
            rope_start_hab = element.get("hab_bottom", 0)
            rope_end_hab = element.get(
                "hab_top", rope_start_hab + float(element.get("length", 0))
            )

            rope_elements.append(
                {
                    "element": element,
                    "start_hab": rope_start_hab,
                    "end_hab": rope_end_hab,
                    "instruments": [],
                }
            )

    for instrument in clamp_elements:
        instrument_hab = instrument.get("hab", 0)
        if "depth" in instrument and instrument_hab == 0:
            waterdepth = config.get("waterdepth", 700)
            instrument_hab = waterdepth + instrument["depth"]
            instrument["hab"] = instrument_hab

        for rope_info in rope_elements:
            if rope_info["start_hab"] <= instrument_hab <= rope_info["end_hab"]:
                rope_info["instruments"].append(instrument)
                break

    for rope_info in rope_elements:
        rope_info["instruments"].sort(key=lambda x: x.get("hab", 0))

    return rope_elements


def process_hardware_config(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Process hardware config file - inline elements with associated clamp instruments."""
    inline_elements = config.get("inline", [])
    clamp_elements = config.get("clamp", [])

    for element in inline_elements:
        element["element_type"] = "inline"
        element["position_int"] = int(element.get("position", 0))

    for element in clamp_elements:
        element["element_type"] = "clamp"
        element["position_int"] = int(element.get("clamp_id", 0))

    inline_elements.sort(key=lambda x: x["position_int"])

    inline_elements = calculate_cumulative_heights(inline_elements)

    rope_associations = associate_instruments_with_ropes(
        inline_elements, clamp_elements, config
    )

    for element in inline_elements:
        element["rope_associations"] = rope_associations

    return apply_manual_column_breaks(
        inline_elements, rope_associations, clamp_elements, config
    )


def update_yaml_with_calc_hab(
    config_path: str | Path, elements: list[dict[str, Any]]
) -> None:
    """Update the original YAML file with calculated calc_hab values."""
    with Path(config_path).open() as f:
        original_lines = f.readlines()

    calc_hab_lookup = {}
    for element in elements:
        position = element.get("position", "")
        calc_hab = element.get("calc_hab", 0)
        calc_hab_lookup[position] = calc_hab

    new_lines = []
    in_inline_section = False
    current_position = None

    for line in original_lines:
        stripped = line.strip()

        if stripped == "inline:":
            in_inline_section = True
            new_lines.append(line)
            continue
        if stripped.startswith("clamp:") or (
            stripped and not line.startswith(" ") and not line.startswith("-")
        ):
            in_inline_section = False
            new_lines.append(line)
            continue

        if in_inline_section and stripped.startswith("position:"):
            position_parts = stripped.split("'")
            if len(position_parts) >= 2:
                current_position = position_parts[1]
            new_lines.append(line)
            continue

        if (
            in_inline_section
            and current_position
            and stripped.startswith("length:")
            and current_position in calc_hab_lookup
        ):
            new_lines.append(line)
            indent = line[: len(line) - len(line.lstrip())]
            calc_hab_value = calc_hab_lookup[current_position]
            new_lines.append(f"{indent}calc_hab: {calc_hab_value}\n")
            current_position = None
            continue

        new_lines.append(line)

    with Path(config_path).open("w") as f:
        f.writelines(new_lines)

    print(f"Updated {config_path} with calc_hab values")


def calculate_hab_based_positions(
    elements: list[dict[str, Any]],
    image_metadata: dict[str, Any],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Calculate positions using sequential spacing, but elements are already HAB-sorted."""
    if not elements:
        return []

    from .tools import (
        calculate_hardware_move_distance,
        get_hardware_plot_height,
    )

    positions = []
    current_y_inches = 0.0

    for i, element in enumerate(elements):
        height_inches = get_hardware_plot_height(element, image_metadata, config)
        if element.get("category") == "clamp":
            element_hab = element.get("hab", 0)
        else:
            element_hab = element.get("hab_bottom", 0)

        if element.get("hardware_type") == "anchor_weight":
            element_y = height_inches / 2
            print(
                f'  Anchor at HAB {element_hab:.1f}m positioned at y={element_y:.2f}" (bottom at y=0)'
            )
        elif i == 0:
            element_y = height_inches / 2
            print(
                f'  First element at HAB {element_hab:.1f}m positioned at y={element_y:.2f}"'
            )
        else:
            prev_element = elements[i - 1]
            if prev_element.get("hardware_type") == "anchor_weight":
                element_y = current_y_inches + height_inches / 2 + 0.3
                print(
                    f'  Element at HAB {element_hab:.1f}m (after anchor) positioned at y={element_y:.2f}"'
                )
            else:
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

    print("\nFinal positioning summary:")
    for pos in positions:
        element = pos["element"]
        if element.get("category") == "clamp":
            hab = element.get("hab", 0)
        else:
            hab = element.get("hab_bottom", 0)
        y_pos = pos["y"]
        label = element.get("label", "Unknown")
        print(f'  HAB {hab:6.1f}m -> y={y_pos:6.2f}" : {label}')

    return positions


def crop_png_whitespace(png_path: str | Path, margin: int = 20) -> bool:
    """Crop whitespace from PNG image, keeping a small margin."""
    try:
        img = Image.open(png_path)

        if img.mode != "RGBA":
            img = img.convert("RGBA")

        bbox = None
        if img.mode == "RGBA":
            alpha = img.split()[-1]
            bbox = alpha.getbbox()

        if bbox is None:
            gray = img.convert("L")
            threshold = 250
            bbox = gray.point(lambda x: 0 if x > threshold else 255, mode="1").getbbox()

        if bbox:
            left, top, right, bottom = bbox
            width, height = img.size

            left = max(0, left - margin)
            top = max(0, top - margin)
            right = min(width, right + margin)
            bottom = min(height, bottom + margin)

            cropped_img = img.crop((left, top, right, bottom))
            cropped_img.save(png_path)

            print(
                f"Cropped {png_path}: {width}x{height} -> {right - left}x{bottom - top} ({((right - left) * (bottom - top)) // (width * height) * 100:.1f}% of original)"
            )
            return True
        print(f"No content found to crop in {png_path}")
        return False

    except Exception as e:  # noqa: BLE001 — PIL raises various errors during image processing
        print(f"Error cropping {png_path}: {e}")
        return False


def measure_content_bounds(png_path: str | Path) -> tuple[float, float] | None:
    """Measure the actual content bounds in inches from a generated PNG."""
    try:
        img = Image.open(png_path)

        gray = img.convert("L")
        threshold = 250
        binary = gray.point(lambda x: 0 if x > threshold else 255, mode="1")
        bbox = binary.getbbox()

        if bbox:
            left, top, right, bottom = bbox
            dpi = 300
            content_width_inches = (right - left) / dpi
            content_height_inches = (bottom - top) / dpi

            Path(png_path).unlink()

            return (content_width_inches, content_height_inches)
        print("No content found in measurement image")
        return None

    except Exception as e:  # noqa: BLE001 — PIL raises various errors during image processing
        print(f"Error measuring content bounds: {e}")
        return None


def calculate_hardware_layout(
    elements: list[dict[str, Any]], image_metadata: dict[str, Any]
) -> dict[str, Any]:
    """Calculate layout positions for hardware elements with HAB-based positioning."""
    expanded_elements = expand_repeats_hardware(elements)
    sorted_elements = expanded_elements

    positions = calculate_hab_based_positions(sorted_elements, image_metadata, CONFIG)

    center_x = PAGE_WIDTH / 2
    layout = {"elements": [], "center_x": center_x}

    for pos in positions:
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
    config_path: str | Path,
    output_path: str | None = None,
    dpi: int = 300,
    use_depth: bool = False,
    use_hab: bool = False,
) -> str | None:
    """Generate hardware mooring diagram from configuration file.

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
        Show HAB labels on the hardware diagram.

    Returns
    -------
    str or None
        Path to the PNG written; None if the config has no elements.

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

    enriched_elements = enriched_config.get("inline", [])
    enriched_clamp_elements = enriched_config.get("clamp", [])

    print("Re-associating instruments with ropes for enriched elements...")
    rope_associations = associate_instruments_with_ropes(
        enriched_elements, enriched_clamp_elements, enriched_config
    )

    for element in enriched_elements:
        element["rope_associations"] = rope_associations

    if output_path is None:
        Path("diagrams").mkdir(parents=True, exist_ok=True)
        output_dir = "diagrams"
    else:
        output_dir = os.path.dirname(output_path) or "diagrams"  # noqa: PTH120  # "" (no folder given) falls back to diagrams/; Path.parent would give "."
        Path(output_dir).mkdir(parents=True, exist_ok=True)

    current_config = CONFIG.copy()
    current_config.update(enriched_config)
    current_config["USE_DEPTH"] = use_depth
    current_config["USE_HAB"] = use_hab
    current_config["WATERDEPTH"] = enriched_config.get("waterdepth", 0)

    print("Unlimited height mode: skipping rope splitting")

    if enriched_elements:
        rope_associations = associate_instruments_with_ropes(
            enriched_elements, enriched_clamp_elements, enriched_config
        )
        for element in enriched_elements:
            element["rope_associations"] = rope_associations

    all_elements = enriched_elements.copy()
    all_elements.sort(key=lambda x: x.get("hab_bottom", 0), reverse=False)

    print(
        f"Processing {len(enriched_elements)} inline elements for HAB sorting, {len(enriched_clamp_elements)} clamp elements will be positioned on ropes"
    )

    for element in enriched_elements:
        if element.get("hardware_type") == "rope":
            element["rope_associations"] = rope_associations
        else:
            element["rope_associations"] = {}

    layout = calculate_hardware_layout(all_elements, image_metadata)

    total_elements = len(layout["elements"])
    print(f"Processing {total_elements} hardware elements in unlimited height mode")

    page_data = {
        "left": layout["elements"],
        "right": [],
        "has_anchor": any(
            elem["element"].get("hardware_type") == "anchor_weight"
            for elem in layout["elements"]
        ),
    }

    _config_base = Path(config_path).stem.replace("_manual.mooring", "")

    print("First pass: measuring content bounds...")

    temp_page_path = generate_single_page(
        page_data,
        {**config, **current_config},
        image_metadata,
        1,
        1,
        output_dir,
        dpi,
        temp_file=True,
        skip_metadata=True,
        debug_mode=False,
    )

    max_y = max(pos["y"] + pos["height_inches"] / 2 for pos in layout["elements"])
    min_y = min(pos["y"] - pos["height_inches"] / 2 for pos in layout["elements"])
    content_height = max_y - min_y + 1.0
    content_width = 5.5

    print(
        f'Calculated content from element positions: {content_width:.2f}" x {content_height:.2f}"'
    )
    print(f'Element y-range: {min_y:.2f}" to {max_y:.2f}"')

    if (
        temp_page_path
        and "_temp_measure" not in temp_page_path
        and Path(temp_page_path).exists()
    ):
        with contextlib.suppress(OSError):
            Path(temp_page_path).unlink()

    exact_config = {**config, **current_config}
    exact_config["PAGE_WIDTH"] = content_width + 1.0
    exact_config["PAGE_HEIGHT"] = content_height + 1.0
    exact_config["Y_LIMIT_TOP"] = content_height
    exact_config["Y_LIMIT_BOTTOM"] = min_y - 0.5

    print("Second pass: plotting with exact dimensions...")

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

    print(f"Hardware mooring diagram saved to: {page_path}")
    return page_path
