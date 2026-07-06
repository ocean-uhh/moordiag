"""Post-processing diagram slicer.

Splits long mooring diagrams into A4-sized pages, avoiding cuts through text
and creating overlapping regions for continuity.
"""

import os

import numpy as np
from PIL import Image, ImageDraw


def find_text_regions(image_path, debug=False):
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


def find_safe_slice_points(
    image_height, text_regions, target_page_height_px, overlap_px=50, debug=False
):
    """Find safe points to slice the image avoiding text regions.

    Surface section is sized to the remaining content; middle sections fill
    full A4 height; anchor section gets a full page at the bottom.

    Returns:
        List of (start_y, end_y) tuples for each page slice.

    """
    slice_points = []

    remaining_height = image_height
    current_bottom = image_height

    anchor_start = max(0, current_bottom - target_page_height_px)
    slice_points.append((anchor_start, current_bottom))
    remaining_height = anchor_start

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


def find_content_bounds(image):
    """Find the tight bounds of the actual mooring content to crop out whitespace.

    Returns (left, top, right, bottom) bounds.
    """
    if image.mode != "L":
        gray_image = image.convert("L")
    else:
        gray_image = image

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


def find_mooring_content_bottom(image_path, debug=False):
    """Find the bottom of the actual mooring content, excluding metadata boxes.

    Returns the y-coordinate where mooring content ends.
    """
    image = Image.open(image_path)
    if image.mode != "L":
        gray_image = image.convert("L")
    else:
        gray_image = image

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
    image, slice_points, chunk_index, total_chunks, overlap_px, dpi, debug=False
):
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
    image_path,
    output_dir,
    target_page_height_inches=9.5,
    dpi=300,
    overlap_inches=0.5,
    debug=False,
):
    """Slice a long diagram into multiple pages, avoiding cutting through text.

    Args:
        image_path: Path to the input image.
        output_dir: Directory to save page images.
        target_page_height_inches: Target height per page in inches.
        dpi: DPI of the image for inch/pixel conversion.
        overlap_inches: Overlap between pages in inches.
        debug: Print debug information.

    Returns:
        List of paths to the generated chunk images.

    """
    if not os.path.exists(image_path):
        raise ValueError(f"Image not found: {image_path}")

    os.makedirs(output_dir, exist_ok=True)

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

    base_name = os.path.splitext(os.path.basename(image_path))[0]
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

        page_path = os.path.join(output_dir, page_filename)
        page_image.save(page_path, "PNG", dpi=(dpi, dpi))
        page_paths.append(page_path)

        height_inches = (end_y - start_y) / dpi
        width_inches = (crop_right - crop_left) / dpi
        print(
            f'  Chunk {chunk_num}: {page_filename} (y={start_y}-{end_y}, {width_inches:.2f}" × {height_inches:.1f}")'
        )

    print(f"\nChunks saved to: {output_dir}")
    print(f"Order: Chunk 1 = surface (top), Chunk {total_pages} = anchor (bottom)")
    return page_paths


def create_pdf_from_pages(page_paths, output_pdf_path, dpi=300):
    """Create a multi-page PDF from a list of page image paths.

    Args:
        page_paths: List of paths to page images.
        output_pdf_path: Path for the output PDF file.
        dpi: DPI for the PDF.

    Returns:
        Path to the created PDF.

    """
    if not page_paths:
        raise ValueError("No page paths provided")

    images = []
    for page_path in page_paths:
        if not os.path.exists(page_path):
            raise ValueError(f"Page image not found: {page_path}")

        img = Image.open(page_path)
        if img.mode != "RGB":
            img = img.convert("RGB")
        images.append(img)

    if images:
        images[0].save(
            output_pdf_path,
            "PDF",
            resolution=dpi,
            save_all=True,
            append_images=images[1:] if len(images) > 1 else [],
        )

        print(f"Multi-page PDF created: {output_pdf_path}")
        print(f"  {len(images)} pages at {dpi} DPI")

        file_size = os.path.getsize(output_pdf_path)
        file_size_mb = file_size / (1024 * 1024)
        print(f"  File size: {file_size_mb:.1f} MB")

    return output_pdf_path
