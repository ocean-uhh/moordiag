"""Post-processing diagram slicer.

Splits long mooring diagrams into A4-sized pages, avoiding cuts through text
and creating overlapping regions for continuity.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, PngImagePlugin

from . import CREATOR


def find_text_regions(  # noqa: C901  # to be split in its own branch (diagram layout depends on it)
    image_path: str | Path, debug: bool = False
) -> list[tuple[int, int]]:
    """Find text regions in the image using simple PIL-based approach.

    Returns a list of (y_min, y_max) tuples for text regions.
    """
    image = Image.open(image_path)
    if image.mode != "L":
        image = image.convert("L")

    img_array = np.array(image)
    height, width = img_array.shape

    text_regions = []
    in_text_region = False
    region_start = 0

    min_text_pixels = 10
    white_threshold = 240

    for y in range(height):
        row = img_array[y, :]
        non_white_pixels = np.sum(row < white_threshold)

        if non_white_pixels >= min_text_pixels:
            if not in_text_region:
                in_text_region = True
                region_start = y
        else:
            if in_text_region:
                in_text_region = False
                region_height = y - region_start
                if 5 <= region_height <= 50:
                    text_regions.append((region_start, y))

    if in_text_region:
        region_height = height - region_start
        if 5 <= region_height <= 50:
            text_regions.append((region_start, height))

    merged_regions = []
    for y_min, y_max in text_regions:
        if merged_regions and y_min <= merged_regions[-1][1] + 10:
            merged_regions[-1] = (
                merged_regions[-1][0],
                max(merged_regions[-1][1], y_max),
            )
        else:
            merged_regions.append((y_min, y_max))

    if debug:
        print(f"Found {len(merged_regions)} text regions:")
        for i, (y_min, y_max) in enumerate(merged_regions):
            print(f"  Region {i + 1}: y={y_min}-{y_max} (height: {y_max - y_min}px)")

    return merged_regions


def find_safe_slice_points(  # noqa: C901  # to be split in its own branch (diagram layout depends on it)
    image_height: int,
    text_regions: list[tuple[int, int]],
    target_page_height_px: int,
    overlap_px: int = 50,
    debug: bool = False,
) -> list[tuple[int, int]]:
    """Find safe points to slice the image avoiding text regions.

    Surface section is sized to the remaining content; middle sections fill
    full A4 height; anchor section gets a full page at the bottom.

    Parameters
    ----------
    image_height : int
        Height of the content to slice, in pixels.
    text_regions : list of tuple of int
        ``(y_min, y_max)`` text regions, top to bottom.
    target_page_height_px : int
        Height of a full chunk, in pixels.
    overlap_px : int, default 50
        Overlap between neighbouring chunks, in pixels.
    debug : bool, default False
        Print debug information.

    Returns
    -------
    list of tuple of int
        ``(start_y, end_y)`` for each chunk, top to bottom.

    """
    slice_points = []

    current_bottom = image_height

    anchor_start = max(0, current_bottom - target_page_height_px)
    slice_points.append((anchor_start, current_bottom))

    current_top = anchor_start + overlap_px

    while current_top > target_page_height_px:
        page_start = current_top - target_page_height_px

        search_start = max(0, page_start - 100)
        search_end = min(current_top, page_start + 100)

        safe_zones = []
        last_text_end = search_start

        for text_start, text_end in text_regions:
            if text_end < search_start:
                continue
            if text_start > search_end:
                break

            if text_start > last_text_end:
                safe_zones.append((last_text_end, text_start))
            last_text_end = max(last_text_end, text_end)

        if last_text_end < search_end:
            safe_zones.append((last_text_end, search_end))

        best_slice = page_start
        if safe_zones:
            best_zone = min(
                safe_zones, key=lambda zone: abs((zone[0] + zone[1]) / 2 - page_start)
            )
            best_slice = int((best_zone[0] + best_zone[1]) / 2)

        slice_points.append((best_slice - overlap_px, current_top))

        if debug:
            print(
                f"Middle section: y={best_slice - overlap_px}-{current_top} "
                f"(height: {current_top - (best_slice - overlap_px)}px)"
            )

        current_top = best_slice

    if current_top > 200:
        slice_points.append((0, current_top))
        if debug:
            print(f"Surface section: y=0-{current_top} (height: {current_top}px)")
    elif debug and current_top > 0:
        print(
            f"Skipping tiny surface section: y=0-{current_top} (height: {current_top}px) - too small"
        )

    slice_points.reverse()

    return slice_points


def find_content_bounds(image: Image.Image) -> tuple[int | np.integer, ...]:
    """Find the tight bounds of the actual mooring content to crop out whitespace.

    Returns (left, top, right, bottom) bounds.
    """
    gray_image = image.convert("L") if image.mode != "L" else image

    img_array = np.array(gray_image)

    content_mask = img_array < 250

    content_rows = np.any(content_mask, axis=1)
    content_cols = np.any(content_mask, axis=0)

    if not np.any(content_rows) or not np.any(content_cols):
        return (0, 0, image.width, image.height)

    top = np.argmax(content_rows)
    bottom = len(content_rows) - 1 - np.argmax(content_rows[::-1])
    left = np.argmax(content_cols)
    right = len(content_cols) - 1 - np.argmax(content_cols[::-1])

    padding = 20
    left = max(0, left - padding)
    right = min(image.width, right + padding)
    top = max(0, top - padding)
    bottom = min(image.height, bottom + padding)

    return (left, top, right, bottom)


def find_mooring_content_bottom(image_path: str | Path, debug: bool = False) -> int:
    """Find the bottom of the actual mooring content, excluding metadata boxes.

    Returns the y-coordinate where mooring content ends.
    """
    image = Image.open(image_path)
    gray_image = image.convert("L") if image.mode != "L" else image

    img_array = np.array(gray_image)
    height, width = img_array.shape

    content_threshold = 250
    min_content_pixels = width * 0.1

    for y in range(height - 1, -1, -1):
        row = img_array[y, :]
        content_pixels = np.sum(row < content_threshold)

        if content_pixels > min_content_pixels:
            mooring_bottom = min(height, y + 50)
            if debug:
                print(
                    f"Mooring content ends at y={mooring_bottom} (excluded {height - mooring_bottom}px metadata)"
                )
            return mooring_bottom

    if debug:
        print("No clear metadata boundary found, using full image")
    return height


def add_boundary_lines(
    image: Image.Image,
    slice_points: list[tuple[int, int]],
    chunk_index: int,
    total_chunks: int,
    overlap_px: int,
    dpi: int,
    debug: bool = False,
) -> Image.Image:
    """Add dashed grey lines to show chunk boundaries and overlaps at consistent HAB positions."""
    draw = ImageDraw.Draw(image)
    height = image.height
    width = image.width

    start_y, end_y = slice_points[chunk_index]

    dash_length = 10
    gap_length = 5
    line_color = (128, 128, 128)

    if chunk_index > 0:
        prev_start_y, prev_end_y = slice_points[chunk_index - 1]
        overlap_boundary_global = prev_end_y - overlap_px
        y_pos = overlap_boundary_global - start_y

        if 0 <= y_pos < height:
            if debug:
                print(
                    f"    Adding top boundary line at y={y_pos} (global y={overlap_boundary_global})"
                )

            rope_center_x = width // 2
            line_half_width = int(1.0 * dpi)
            line_start_x = max(0, rope_center_x - line_half_width)
            line_end_x = min(width, rope_center_x + line_half_width)

            for x in range(line_start_x, line_end_x, dash_length + gap_length):
                x_end = min(x + dash_length, line_end_x)
                draw.line([(x, y_pos), (x_end, y_pos)], fill=line_color, width=2)

    if chunk_index < total_chunks - 1:
        next_start_y, next_end_y = slice_points[chunk_index + 1]
        overlap_boundary_global = next_start_y + overlap_px
        y_pos = overlap_boundary_global - start_y

        if 0 <= y_pos < height:
            if debug:
                print(
                    f"    Adding bottom boundary line at y={y_pos} (global y={overlap_boundary_global})"
                )

            rope_center_x = width // 2
            line_half_width = int(1.0 * dpi)
            line_start_x = max(0, rope_center_x - line_half_width)
            line_end_x = min(width, rope_center_x + line_half_width)

            for x in range(line_start_x, line_end_x, dash_length + gap_length):
                x_end = min(x + dash_length, line_end_x)
                draw.line([(x, y_pos), (x_end, y_pos)], fill=line_color, width=2)

    return image


def slice_diagram(
    image_path: str | Path,
    output_dir: str | Path,
    target_page_height_inches: float = 9.5,
    dpi: int = 300,
    overlap_inches: float = 0.5,
    debug: bool = False,
) -> list[str]:
    """Slice a long diagram into multiple pages, avoiding cutting through text.

    Parameters
    ----------
    image_path : str or Path
        Input image.
    output_dir : str or Path
        Folder for the chunk images.
    target_page_height_inches : float, default 9.5
        Target chunk height in inches.
    dpi : int, default 300
        Resolution of the image, for the inch/pixel conversion.
    overlap_inches : float, default 0.5
        Overlap between chunks in inches.
    debug : bool, default False
        Print debug information.

    Returns
    -------
    list of str
        Paths to the chunk images, top to bottom.

    """
    if not Path(image_path).exists():
        raise ValueError(f"Image not found: {image_path}")

    Path(output_dir).mkdir(parents=True, exist_ok=True)

    image = Image.open(image_path)

    print(f"Processing image: {image.width}x{image.height} pixels")

    target_page_height_px = int(target_page_height_inches * dpi)
    overlap_px = int(overlap_inches * dpi)

    print(
        f'Target page height: {target_page_height_inches}" ({target_page_height_px}px)'
    )
    print(f'Page overlap: {overlap_inches}" ({overlap_px}px)')

    print("Analyzing text regions...")
    text_regions = find_text_regions(image_path, debug=debug)

    print("Finding mooring content boundary...")
    mooring_bottom = find_mooring_content_bottom(image_path, debug=debug)

    print("Finding safe slice boundaries...")
    slice_points = find_safe_slice_points(
        mooring_bottom, text_regions, target_page_height_px, overlap_px, debug=debug
    )

    total_pages = len(slice_points)
    print(f"Creating {total_pages} pages...")

    base_name = Path(image_path).stem
    page_paths = []

    content_bounds = find_content_bounds(image)
    crop_left, _, crop_right, _ = content_bounds

    print(
        f'Content width bounds: x={crop_left}-{crop_right} ({(crop_right - crop_left) / dpi:.2f}")'
    )

    for i, (start_y, end_y) in enumerate(slice_points):
        chunk_num = i + 1

        page_image = image.crop((crop_left, start_y, crop_right, end_y))

        page_image = add_boundary_lines(
            page_image, slice_points, i, total_pages, overlap_px, dpi, debug
        )

        if total_pages == 1:
            page_filename = f"{base_name}_chunk.png"
        else:
            page_filename = f"{base_name}_chunk{chunk_num}.png"

        page_path = str(Path(output_dir) / page_filename)
        png_info = PngImagePlugin.PngInfo()
        png_info.add_text("Software", CREATOR)
        page_image.save(page_path, "PNG", dpi=(dpi, dpi), pnginfo=png_info)
        page_paths.append(page_path)

        height_inches = (end_y - start_y) / dpi
        width_inches = (crop_right - crop_left) / dpi
        print(
            f'  Chunk {chunk_num}: {page_filename} (y={start_y}-{end_y}, {width_inches:.2f}" × {height_inches:.1f}")'
        )

    print(f"\nChunks saved to: {output_dir}")
    print(f"Order: Chunk 1 = surface (top), Chunk {total_pages} = anchor (bottom)")
    return page_paths
