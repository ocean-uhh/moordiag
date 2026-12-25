"""A4 PDF assembler for mooring diagram chunks.

Places narrow mooring diagram chunks side-by-side for efficient use of A4 page space.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from PIL import Image, ImageDraw, ImageFont

from .tools import get_deploy_status

LAYOUT_DPI = 300


def get_a4_dimensions_px(dpi: int = 300) -> tuple[int, int]:
    """Get A4 page dimensions in pixels (8.27" x 11.69")."""
    width_inches = 8.27
    height_inches = 11.69
    return int(width_inches * dpi), int(height_inches * dpi)


def trim_chunk_image(image: Image.Image) -> Image.Image:
    """Trim transparent or near-white areas from chunk images."""
    img_array = np.array(image)

    if image.mode == "RGBA":
        alpha = img_array[:, :, 3]
        content_mask = alpha > 10
    else:
        if len(img_array.shape) == 3:
            content_mask = np.any(img_array < 250, axis=2)
        else:
            content_mask = img_array < 250

    rows = np.any(content_mask, axis=1)
    cols = np.any(content_mask, axis=0)

    if not np.any(rows) or not np.any(cols):
        return image.crop((0, 0, 1, 1))

    top, bottom = np.where(rows)[0][[0, -1]]
    left, right = np.where(cols)[0][[0, -1]]

    padding = 2
    top = max(0, top - padding)
    bottom = min(image.height - 1, bottom + padding)
    left = max(0, left - padding)
    right = min(image.width - 1, right + padding)

    return image.crop((left, top, right + 1, bottom + 1))


def determine_chunk_alignment(chunk_name: str) -> str:
    """Determine vertical alignment for a chunk based on its name.

    Surface chunks (chunk1) align to top; anchor/middle chunks align to bottom.
    """
    if "_chunk1" in chunk_name or chunk_name.endswith("chunk1"):
        return "top"
    return "bottom"


def add_metadata_table(
    draw: ImageDraw.ImageDraw,
    page_width: int,
    page_height: int,
    margin_px: int,
    mooring_name: str,
    yaml_data: dict[str, Any] | None = None,
) -> None:
    """Add a metadata table at the bottom of the page."""
    try:
        table_font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 38)
        title_font = ImageFont.truetype(
            "/System/Library/Fonts/Helvetica.ttc", 64, index=1
        )
        university_font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 34)
    except OSError:
        table_font = ImageFont.load_default()
        title_font = ImageFont.load_default()
        university_font = ImageFont.load_default()

    if yaml_data:
        ship = yaml_data.get("ship", "")
        cruise = yaml_data.get("cruise", "")
        deployment_time = yaml_data.get("deployment_time", "")
        if deployment_time:
            try:
                dt = datetime.fromisoformat(deployment_time.replace("Z", "+00:00"))
                date = dt.strftime("%Y-%m-%d")
            except (ValueError, AttributeError):
                date = ""
        else:
            date = ""
        waterdepth = yaml_data.get("waterdepth")
        depth = f"{waterdepth}m" if waterdepth else ""
        lat = (
            yaml_data.get("seabed_latitude")
            or yaml_data.get("deployment_latitude")
            or yaml_data.get("planned_latitude")
            or ""
        )
        long = (
            yaml_data.get("seabed_longitude")
            or yaml_data.get("deployment_longitude")
            or yaml_data.get("planned_longitude")
            or ""
        )
    else:
        ship = ""
        cruise = ""
        date = ""
        depth = ""
        lat = ""
        long = ""

    table_height = 200
    table_width = int(page_width * 0.75)
    table_x = (page_width - table_width) // 2
    table_y = page_height - margin_px - table_height - 60

    draw.rectangle(
        [table_x, table_y, table_x + table_width, table_y + table_height],
        fill="white",
        outline="black",
        width=4,
    )

    left_width = table_width // 3
    right_width = (table_width * 2) // 3

    divider_x = table_x + left_width
    draw.line(
        [divider_x, table_y, divider_x, table_y + table_height], fill="black", width=1
    )

    left_padding = 15
    raw_name = (yaml_data.get("name") if yaml_data else None) or mooring_name
    mooring_display = raw_name.replace("_", "-")

    text_x = table_x + left_padding
    text_y = table_y + 30
    draw.text((text_x, text_y), mooring_display, fill="black", font=title_font)

    text_y += 55
    draw.text(
        (text_x, text_y), "University of Hamburg", fill="black", font=university_font
    )

    right_col_width = right_width // 2
    row_height = table_height // 3
    right_padding = 10

    metadata_fields = [
        ("Ship:", ship),
        ("Date:", date),
        ("Lat:", lat),
        ("Cruise:", cruise),
        ("Depth:", depth),
        ("Long:", long),
    ]

    for i, (label, value) in enumerate(metadata_fields):
        row = i % 3
        col = i // 3

        cell_x = divider_x + col * right_col_width
        cell_y = table_y + row * row_height

        if row < 2:
            draw.line(
                [
                    divider_x,
                    cell_y + row_height,
                    table_x + table_width,
                    cell_y + row_height,
                ],
                fill="black",
                width=1,
            )
        if col == 0:
            draw.line(
                [
                    divider_x + right_col_width,
                    table_y,
                    divider_x + right_col_width,
                    table_y + table_height,
                ],
                fill="black",
                width=1,
            )

        text_x = cell_x + right_padding
        text_y = cell_y + (row_height - 40) // 2

        full_text = f"{label} {value}" if value else label
        draw.text((text_x, text_y), full_text, fill="black", font=table_font)


def assemble_chunks_to_a4(  # noqa: C901  # to be split in its own branch (diagram layout depends on it)
    chunk_paths: list[str],
    output_pdf_path: str,
    dpi: int = 300,
    margin_px: int = 30,
    gap_px: int = 20,
    debug: bool = False,
    mooring_name: str | None = None,
    config_path: str | Path | None = None,
) -> str:
    """Assemble narrow mooring diagram chunks into side-by-side A4 PDF pages.

    Parameters
    ----------
    chunk_paths : list of str
        Chunk images, ordered surface to anchor.
    output_pdf_path : str
        PDF to write.
    dpi : int, default 300
        Resolution of the PDF.
    margin_px : int, default 30
        Margin around the page content, in pixels at 300 dpi.
    gap_px : int, default 20
        Gap between side-by-side chunks, in pixels at 300 dpi.
    debug : bool, default False
        Print debug information.
    mooring_name : str, optional
        Mooring name; taken from the first chunk's file name if None.
    config_path : str or Path, optional
        Mooring YAML for the metadata table.

    Returns
    -------
    str
        ``output_pdf_path``.

    """
    if not chunk_paths:
        raise ValueError("No chunk paths provided")

    # Below LAYOUT_DPI, the resolution the pixel sizes below are set for,
    # pages are laid out at LAYOUT_DPI and resampled to ``dpi`` when the PDF
    # is written.
    layout_dpi = max(dpi, LAYOUT_DPI)
    a4_width, a4_height = get_a4_dimensions_px(layout_dpi)
    chunk_scale = layout_dpi / dpi

    header_height = 80
    metadata_height = 200

    content_width = a4_width - 2 * margin_px
    content_height = a4_height - 2 * margin_px - header_height - metadata_height
    content_y_start = margin_px + header_height

    if debug:
        print(
            f'A4 page: {a4_width}x{a4_height}px ({a4_width / dpi:.2f}" x {a4_height / dpi:.2f}")'
        )
        print(f"Content area: {content_width}x{content_height}px")

    if not mooring_name and chunk_paths:
        first_chunk_name = Path(chunk_paths[0]).stem
        if "_chunk" in first_chunk_name:
            mooring_name = first_chunk_name.split("_chunk")[0]
        elif "chunk" in first_chunk_name:
            mooring_name = first_chunk_name.split("chunk")[0]
        else:
            mooring_name = first_chunk_name

    if not mooring_name:
        mooring_name = "Mooring"

    yaml_data = None
    try:
        if config_path and Path(config_path).exists():
            with Path(config_path).open() as f:
                yaml_data = yaml.safe_load(f)
        else:
            yaml_path = f"config/{mooring_name}_manual.mooring.yaml"
            if Path(yaml_path).exists():
                with Path(yaml_path).open() as f:
                    yaml_data = yaml.safe_load(f)
    except (OSError, yaml.YAMLError) as e:
        if debug:
            print(f"Warning: Could not load YAML data: {e}")

    chunks = []
    for i, chunk_path in enumerate(chunk_paths):
        if not Path(chunk_path).exists():
            raise ValueError(f"Chunk image not found: {chunk_path}")

        chunk_img = Image.open(chunk_path)
        chunk_name = Path(chunk_path).stem

        trimmed_img = trim_chunk_image(chunk_img)
        if chunk_scale != 1:
            trimmed_img = trimmed_img.resize(
                (
                    round(trimmed_img.width * chunk_scale),
                    round(trimmed_img.height * chunk_scale),
                ),
                Image.Resampling.LANCZOS,
            )

        chunks.append(
            {
                "image": trimmed_img,
                "name": chunk_name,
                "width": trimmed_img.width,
                "height": trimmed_img.height,
                "path": chunk_path,
            }
        )

        if debug:
            print(
                f"Chunk {i + 1}: {chunk_name} - {chunk_img.width}x{chunk_img.height}px "
                f"-> {trimmed_img.width}x{trimmed_img.height}px (trimmed) "
                f'({trimmed_img.width / dpi:.2f}" x {trimmed_img.height / dpi:.2f}")'
            )

    max_chunk_width = (content_width - gap_px) // 2

    max_scale_factor = 1.0
    for chunk in chunks:
        if chunk["width"] > max_chunk_width:
            scale_factor = max_chunk_width / chunk["width"]
            max_scale_factor = min(max_scale_factor, scale_factor)

    scaled_chunk_width = int(chunks[0]["width"] * max_scale_factor)

    if debug:
        print(f"Scale factor: {max_scale_factor:.3f}")
        print(
            f'Scaled chunk width: {scaled_chunk_width}px ({scaled_chunk_width / dpi:.2f}")'
        )

    too_tall = [
        c["name"]
        for c in chunks
        if int(c["height"] * max_scale_factor) > content_height
    ]
    if too_tall:
        raise ValueError(
            f"Chunk(s) taller than the page content area ({content_height}px at"
            f" {layout_dpi} dpi): {', '.join(too_tall)}"
        )

    pdf_pages = []
    chunk_index = 0

    while chunk_index < len(chunks):
        page = Image.new("RGB", (a4_width, a4_height), "white")
        draw = ImageDraw.Draw(page)

        page_num = len(pdf_pages) + 1
        total_pages = (len(chunks) + 1) // 2

        chunks_on_page = []
        remaining_chunks = len(chunks) - chunk_index

        single_chunk_page = remaining_chunks == 1

        if single_chunk_page:
            left_margin_extra = (content_width - scaled_chunk_width) // 2
            current_x = margin_px + left_margin_extra
        else:
            left_margin_extra = 220
            current_x = margin_px + left_margin_extra

        if chunk_index < len(chunks):
            chunk = chunks[chunk_index]
            scaled_height = int(chunk["height"] * max_scale_factor)

            if scaled_height <= content_height:
                scaled_chunk = chunk["image"].resize(
                    (scaled_chunk_width, scaled_height), Image.Resampling.LANCZOS
                )

                chunk_alignment = determine_chunk_alignment(chunk["name"])
                vertical_shift_up = 160
                if chunk_alignment == "top":
                    y_pos = content_y_start - vertical_shift_up
                else:
                    bottom_align_y = (
                        content_y_start + content_height - vertical_shift_up
                    )
                    y_pos = bottom_align_y - scaled_height
                page.paste(scaled_chunk, (current_x, y_pos))

                chunks_on_page.append(
                    {
                        "name": chunk["name"],
                        "position": "left",
                        "x": current_x,
                        "y": y_pos,
                        "width": scaled_chunk_width,
                        "height": scaled_height,
                    }
                )

                chunk_index += 1
                current_x += scaled_chunk_width + gap_px

        if (
            chunk_index < len(chunks)
            and current_x + scaled_chunk_width <= a4_width - margin_px
        ):
            chunk = chunks[chunk_index]
            scaled_height = int(chunk["height"] * max_scale_factor)

            if scaled_height <= content_height:
                scaled_chunk = chunk["image"].resize(
                    (scaled_chunk_width, scaled_height), Image.Resampling.LANCZOS
                )

                chunk_alignment = determine_chunk_alignment(chunk["name"])
                vertical_shift_up = 160
                if chunk_alignment == "top":
                    y_pos = content_y_start - vertical_shift_up
                else:
                    bottom_align_y = (
                        content_y_start + content_height - vertical_shift_up
                    )
                    y_pos = bottom_align_y - scaled_height
                page.paste(scaled_chunk, (current_x, y_pos))

                chunks_on_page.append(
                    {
                        "name": chunk["name"],
                        "position": "right",
                        "x": current_x,
                        "y": y_pos,
                        "width": scaled_chunk_width,
                        "height": scaled_height,
                    }
                )

                chunk_index += 1

        add_metadata_table(
            draw, a4_width, a4_height, margin_px, mooring_name, yaml_data
        )

        try:
            header_font_large = ImageFont.truetype(
                "/System/Library/Fonts/Helvetica.ttc", 48
            )
            header_font_medium = ImageFont.truetype(
                "/System/Library/Fonts/Helvetica.ttc", 42
            )
            timestamp_font = ImageFont.truetype(
                "/System/Library/Fonts/Helvetica.ttc", 32
            )
        except OSError:
            header_font_large = ImageFont.load_default()
            header_font_medium = ImageFont.load_default()
            timestamp_font = ImageFont.load_default()

        header_margin_x = margin_px + 30
        header_margin_y = margin_px + 15

        deploy_status = get_deploy_status(yaml_data or {})
        raw_name = (yaml_data.get("name") if yaml_data else None) or mooring_name
        header_left = f"{raw_name.replace('_', '-')} ({deploy_status})"
        draw.text(
            (header_margin_x, header_margin_y),
            header_left,
            fill="black",
            font=header_font_large,
        )

        header_right = f"Page {page_num}/{total_pages}"
        bbox = draw.textbbox((0, 0), header_right, font=header_font_medium)
        header_right_width = bbox[2] - bbox[0]
        draw.text(
            (a4_width - header_margin_x - header_right_width, header_margin_y),
            header_right,
            fill="black",
            font=header_font_medium,
        )

        timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        timestamp_margin = 20

        bbox = draw.textbbox((0, 0), timestamp_str, font=timestamp_font)
        timestamp_width = bbox[2] - bbox[0]
        timestamp_x = a4_width - timestamp_margin - timestamp_width
        timestamp_y = a4_height - timestamp_margin - (bbox[3] - bbox[1])

        draw.text(
            (timestamp_x, timestamp_y), timestamp_str, fill="gray", font=timestamp_font
        )

        pdf_pages.append(page)

        if debug:
            print(
                f"Page {page_num}: {len(chunks_on_page)} chunks - {[c['name'] for c in chunks_on_page]}"
            )

    if pdf_pages:
        rgb_pages = []
        for page in pdf_pages:
            if page.mode != "RGB":
                page = page.convert("RGB")
            if dpi != layout_dpi:
                page = page.resize(get_a4_dimensions_px(dpi), Image.Resampling.LANCZOS)
            rgb_pages.append(page)

        rgb_pages[0].save(
            output_pdf_path,
            "PDF",
            resolution=dpi,
            save_all=True,
            append_images=rgb_pages[1:] if len(rgb_pages) > 1 else [],
        )

        print(f"A4 PDF created: {output_pdf_path}")
        print(f"  {len(rgb_pages)} pages at {dpi} DPI")
        print(f"  {len(chunks)} chunks assembled")

        file_size = Path(output_pdf_path).stat().st_size
        file_size_mb = file_size / (1024 * 1024)
        print(f"  File size: {file_size_mb:.1f} MB")

    return output_pdf_path
