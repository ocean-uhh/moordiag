#!/usr/bin/env python3
"""A4 PDF assembler that places narrow mooring diagram chunks side-by-side
for efficient use of A4 page space.
"""

from PIL import Image, ImageDraw, ImageFont
import os
import argparse
import yaml
from datetime import datetime
import numpy as np


def get_a4_dimensions_px(dpi=300):
    """Get A4 page dimensions in pixels.
    A4 = 8.27" x 11.69" (210mm x 297mm)
    """
    width_inches = 8.27
    height_inches = 11.69
    return int(width_inches * dpi), int(height_inches * dpi)


def trim_chunk_image(image):
    """Trim transparent or near-white areas from chunk images to remove black line artifacts.
    Returns the trimmed image.
    """
    # Convert to numpy array for analysis
    img_array = np.array(image)

    # If RGBA, check alpha channel; if RGB, check for near-white content
    if image.mode == "RGBA":
        # Find non-transparent pixels
        alpha = img_array[:, :, 3]
        content_mask = alpha > 10  # Allow for slight transparency
    else:
        # For RGB images, find non-white content (anything darker than 250 in any channel)
        if len(img_array.shape) == 3:
            content_mask = np.any(img_array < 250, axis=2)
        else:
            content_mask = img_array < 250

    # Find bounding box of actual content
    rows = np.any(content_mask, axis=1)
    cols = np.any(content_mask, axis=0)

    if not np.any(rows) or not np.any(cols):
        # No content found, return a minimal image
        return image.crop((0, 0, 1, 1))

    # Get tight bounds
    top, bottom = np.where(rows)[0][[0, -1]]
    left, right = np.where(cols)[0][[0, -1]]

    # Add small padding to avoid cutting too close
    padding = 2
    top = max(0, top - padding)
    bottom = min(image.height - 1, bottom + padding)
    left = max(0, left - padding)
    right = min(image.width - 1, right + padding)

    return image.crop((left, top, right + 1, bottom + 1))


def determine_chunk_alignment(chunk_name):
    """Determine how to align a chunk based on its content.
    Surface chunks (chunk1) should align to top.
    Anchor chunks (chunk2+) should align to bottom.
    """
    # Extract chunk number from name
    if "_chunk1" in chunk_name or chunk_name.endswith("chunk1"):
        return "top"  # Surface flotation chunks align to top
    else:
        return "bottom"  # Anchor and middle chunks align to bottom


def add_metadata_table(
    draw, page_width, page_height, margin_px, mooring_name, yaml_data=None
):
    """Add a redesigned metadata table at the bottom of the page."""
    try:
        table_font = ImageFont.truetype(
            "/System/Library/Fonts/Helvetica.ttc", 38
        )  # Increased by 2 points
        table_font_bold = ImageFont.truetype(
            "/System/Library/Fonts/Helvetica.ttc", 42, index=1
        )  # Try bold variant
        title_font = ImageFont.truetype(
            "/System/Library/Fonts/Helvetica.ttc", 64, index=1
        )  # Try bold variant for mooring name
        university_font = ImageFont.truetype(
            "/System/Library/Fonts/Helvetica.ttc", 34
        )  # Increased by 2 points
    except:
        table_font = ImageFont.load_default()
        table_font_bold = ImageFont.load_default()
        title_font = ImageFont.load_default()
        university_font = ImageFont.load_default()

    # Extract metadata from YAML data or use defaults/blanks
    if yaml_data:
        ship = yaml_data.get("ship", "")
        cruise = yaml_data.get("cruise", "")
        deployment_time = yaml_data.get("deployment_time", "")
        # Extract date from deployment_time if available
        if deployment_time:
            try:
                dt = datetime.fromisoformat(deployment_time.replace("Z", "+00:00"))
                date = dt.strftime("%Y-%m-%d")
            except:
                date = ""
        else:
            date = ""
        waterdepth = yaml_data.get("waterdepth")
        depth = f"{waterdepth}m" if waterdepth else ""
        lat = yaml_data.get("latitude", "") or ""
        long = yaml_data.get("longitude", "") or ""
    else:
        ship = ""
        cruise = ""
        date = ""
        depth = ""
        lat = ""
        long = ""

    # Table dimensions - larger box, positioned to potentially overlay diagram
    table_height = 200
    table_width = int(page_width * 0.75)  # 75% of page width for bigger table
    table_x = (page_width - table_width) // 2  # Center horizontally
    table_y = page_height - margin_px - table_height - 60  # Move up 50px more

    # Draw main table with white background and thicker black border
    draw.rectangle(
        [table_x, table_y, table_x + table_width, table_y + table_height],
        fill="white",
        outline="black",
        width=4,
    )

    # Layout: Left 1/3 for mooring info, Right 2/3 split into 2 columns × 3 rows
    left_width = table_width // 3
    right_width = (table_width * 2) // 3

    # Draw vertical divider between left and right sections
    divider_x = table_x + left_width
    draw.line(
        [divider_x, table_y, divider_x, table_y + table_height], fill="black", width=1
    )

    # Left section - Mooring name and University
    left_padding = 15
    mooring_display = mooring_name.replace("_", "-")  # Preserve case, no upper()

    # Mooring name (large, bold)
    text_x = table_x + left_padding
    text_y = table_y + 30
    draw.text((text_x, text_y), mooring_display, fill="black", font=title_font)

    # University name (smaller, below mooring name)
    text_y += 55
    draw.text(
        (text_x, text_y), "University of Hamburg", fill="black", font=university_font
    )

    # Right section - 2 columns × 3 rows of metadata
    right_col_width = right_width // 2
    row_height = table_height // 3
    right_padding = 10

    # Define the 6 metadata fields in correct order
    # Order: Ship, Cruise, Date, Depth, Lat, Long (left column first, then right column)
    metadata_fields = [
        ("Ship:", ship),  # Top left
        ("Date:", date),  # Middle left
        ("Lat:", lat),  # Bottom left
        ("Cruise:", cruise),  # Top right
        ("Depth:", depth),  # Middle right
        ("Long:", long),  # Bottom right
    ]

    for i, (label, value) in enumerate(metadata_fields):
        # Calculate position (3 rows, 2 columns)
        row = i % 3
        col = i // 3

        cell_x = divider_x + col * right_col_width
        cell_y = table_y + row * row_height

        # Draw internal grid lines
        if row < 2:  # Horizontal lines (don't draw below last row)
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
        if col == 0:  # Vertical line between the two right columns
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

        # Add text
        text_x = cell_x + right_padding
        text_y = (
            cell_y + (row_height - 40) // 2
        )  # Center vertically in cell (adjusted for much larger font)

        # Draw label and value
        full_text = f"{label} {value}" if value else label
        draw.text((text_x, text_y), full_text, fill="black", font=table_font)


def assemble_chunks_to_a4(
    chunk_paths,
    output_pdf_path,
    dpi=300,
    margin_px=30,
    gap_px=20,
    debug=False,
    mooring_name=None,
):
    """Assemble narrow mooring diagram chunks into side-by-side A4 PDF pages.

    Args:
        chunk_paths: List of paths to chunk images (ordered surface to anchor)
        output_pdf_path: Path for output PDF
        dpi: DPI for the PDF
        margin_px: Margin around page content in pixels
        gap_px: Gap between side-by-side chunks in pixels
        debug: Print debug information

    """
    if not chunk_paths:
        raise ValueError("No chunk paths provided")

    # Get A4 dimensions
    a4_width, a4_height = get_a4_dimensions_px(dpi)

    # Reserve space for header and metadata
    header_height = 80  # Space for page header (increased for larger fonts)
    metadata_height = (
        200  # Space for metadata table at bottom (increased for new design)
    )

    # Adjust content area to account for header and metadata
    content_width = a4_width - 2 * margin_px
    content_height = a4_height - 2 * margin_px - header_height - metadata_height
    content_y_start = margin_px + header_height

    if debug:
        print(
            f'A4 page: {a4_width}x{a4_height}px ({a4_width / dpi:.2f}" x {a4_height / dpi:.2f}")'
        )
        print(f"Content area: {content_width}x{content_height}px")

    # Extract mooring name from first chunk if not provided
    if not mooring_name and chunk_paths:
        first_chunk_name = os.path.splitext(os.path.basename(chunk_paths[0]))[0]
        # Extract base name (remove _chunk1, chunk1, etc.)
        if "_chunk" in first_chunk_name:
            mooring_name = first_chunk_name.split("_chunk")[0]
        elif "chunk" in first_chunk_name:
            mooring_name = first_chunk_name.split("chunk")[0]
        else:
            mooring_name = first_chunk_name

    if not mooring_name:
        mooring_name = "Mooring"

    # Try to load YAML data for metadata
    yaml_data = None
    try:
        # Load the specific manual mooring YAML file - no fallbacks
        yaml_path = f"config/{mooring_name}_manual.mooring.yaml"
        if os.path.exists(yaml_path):
            with open(yaml_path, "r") as f:
                yaml_data = yaml.safe_load(f)
    except Exception as e:
        if debug:
            print(f"Warning: Could not load YAML data: {e}")

    # Load all chunk images
    chunks = []
    for i, chunk_path in enumerate(chunk_paths):
        if not os.path.exists(chunk_path):
            raise ValueError(f"Chunk image not found: {chunk_path}")

        chunk_img = Image.open(chunk_path)
        chunk_name = os.path.splitext(os.path.basename(chunk_path))[0]

        # Trim blank/transparent areas to remove black line artifacts
        trimmed_img = trim_chunk_image(chunk_img)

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

    # Calculate optimal scaling and layout
    # For side-by-side layout, each chunk gets roughly half the content width
    max_chunk_width = (content_width - gap_px) // 2

    # Find the scaling factor needed to fit all chunks
    max_scale_factor = 1.0
    for chunk in chunks:
        if chunk["width"] > max_chunk_width:
            scale_factor = max_chunk_width / chunk["width"]
            max_scale_factor = min(max_scale_factor, scale_factor)

    # Scale all chunks by the same factor to maintain consistency
    scaled_chunk_width = int(chunks[0]["width"] * max_scale_factor)

    if debug:
        print(f"Scale factor: {max_scale_factor:.3f}")
        print(
            f'Scaled chunk width: {scaled_chunk_width}px ({scaled_chunk_width / dpi:.2f}")'
        )

    # Create A4 pages
    pdf_pages = []
    chunk_index = 0

    while chunk_index < len(chunks):
        # Create new A4 page
        page = Image.new("RGB", (a4_width, a4_height), "white")
        draw = ImageDraw.Draw(page)

        page_num = len(pdf_pages) + 1
        total_pages = (len(chunks) + 1) // 2  # Estimate total pages

        # Determine how many chunks will fit on this page
        chunks_on_page = []
        remaining_chunks = len(chunks) - chunk_index

        single_chunk_page = remaining_chunks == 1

        if single_chunk_page:
            # Single chunk - center it horizontally
            left_margin_extra = (content_width - scaled_chunk_width) // 2
            current_x = margin_px + left_margin_extra
        else:
            # Multiple chunks - use side-by-side layout with right shift
            left_margin_extra = 220  # Additional left margin to shift both chunks right
            current_x = margin_px + left_margin_extra

        # Left column
        if chunk_index < len(chunks):
            chunk = chunks[chunk_index]
            scaled_height = int(chunk["height"] * max_scale_factor)

            # Check if it fits in content height
            if scaled_height <= content_height:
                # Scale and place the chunk
                scaled_chunk = chunk["image"].resize(
                    (scaled_chunk_width, scaled_height), Image.Resampling.LANCZOS
                )

                # Position based on chunk type: surface to top, all others bottom-aligned
                chunk_alignment = determine_chunk_alignment(chunk["name"])
                vertical_shift_up = 160  # Shift chunks up to reduce top margin
                if chunk_alignment == "top":
                    # Surface chunk: align to top of content area, shifted up
                    y_pos = content_y_start - vertical_shift_up
                else:
                    # All other chunks: align bottoms at same position (bottom of content area, shifted up)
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

        # Right column
        if (
            chunk_index < len(chunks)
            and current_x + scaled_chunk_width <= a4_width - margin_px
        ):
            chunk = chunks[chunk_index]
            scaled_height = int(chunk["height"] * max_scale_factor)

            # Check if it fits in content height
            if scaled_height <= content_height:
                # Scale and place the chunk
                scaled_chunk = chunk["image"].resize(
                    (scaled_chunk_width, scaled_height), Image.Resampling.LANCZOS
                )

                # Position based on chunk type: surface to top, all others bottom-aligned
                chunk_alignment = determine_chunk_alignment(chunk["name"])
                vertical_shift_up = 160  # Shift chunks up to reduce top margin
                if chunk_alignment == "top":
                    # Surface chunk: align to top of content area, shifted up
                    y_pos = content_y_start - vertical_shift_up
                else:
                    # All other chunks: align bottoms at same position (bottom of content area, shifted up)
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

        # Add metadata table at bottom
        add_metadata_table(
            draw, a4_width, a4_height, margin_px, mooring_name, yaml_data
        )

        # Add page headers LAST so they're on top of everything
        try:
            header_font_large = ImageFont.truetype(
                "/System/Library/Fonts/Helvetica.ttc", 48
            )  # Larger font for headers
            header_font_medium = ImageFont.truetype(
                "/System/Library/Fonts/Helvetica.ttc", 42
            )  # Larger font for page numbers
            timestamp_font = ImageFont.truetype(
                "/System/Library/Fonts/Helvetica.ttc", 32
            )  # Larger font for timestamp
        except:
            header_font_large = ImageFont.load_default()
            header_font_medium = ImageFont.load_default()
            timestamp_font = ImageFont.load_default()

        # Header margins - further inset from page borders
        header_margin_x = margin_px + 30  # Increased inset
        header_margin_y = margin_px + 15

        # Left header: mooring name (larger font)
        header_left = f"{mooring_name.replace('_', '-')} (as planned)"
        draw.text(
            (header_margin_x, header_margin_y),
            header_left,
            fill="black",
            font=header_font_large,
        )

        # Right header: page number (medium font)
        header_right = f"Page {page_num}/{total_pages}"
        bbox = draw.textbbox((0, 0), header_right, font=header_font_medium)
        header_right_width = bbox[2] - bbox[0]
        draw.text(
            (a4_width - header_margin_x - header_right_width, header_margin_y),
            header_right,
            fill="black",
            font=header_font_medium,
        )

        # Add timestamp in lower right corner
        timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        timestamp_margin = 20

        # Position timestamp in lower right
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

    # Save as PDF
    if pdf_pages:
        # Convert all pages to RGB (required for PDF)
        rgb_pages = []
        for page in pdf_pages:
            if page.mode != "RGB":
                page = page.convert("RGB")
            rgb_pages.append(page)

        # Save as multi-page PDF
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

        # Show file size
        file_size = os.path.getsize(output_pdf_path)
        file_size_mb = file_size / (1024 * 1024)
        print(f"  File size: {file_size_mb:.1f} MB")

        # Summary of layout
        print("\nLayout summary:")
        for i, _page in enumerate(pdf_pages):
            page_chunks = []
            if i == 0:
                page_chunks = chunks_on_page if "chunks_on_page" in locals() else []
            print(f"  Page {i + 1}: Side-by-side layout")

    return output_pdf_path


def main():
    parser = argparse.ArgumentParser(
        description="Assemble mooring diagram chunks into A4 PDF"
    )
    parser.add_argument(
        "chunks",
        nargs="+",
        help="Input chunk image paths (in order: surface to anchor)",
    )
    parser.add_argument("--output", "-o", required=True, help="Output PDF path")
    parser.add_argument("--dpi", type=int, default=300, help="DPI of the PDF")
    parser.add_argument(
        "--margin", type=int, default=30, help="Margin around page content in pixels"
    )
    parser.add_argument(
        "--gap", type=int, default=20, help="Gap between side-by-side chunks in pixels"
    )
    parser.add_argument("--debug", action="store_true", help="Print debug information")
    parser.add_argument(
        "--mooring-name",
        help="Name of the mooring (extracted from filename if not provided)",
    )

    args = parser.parse_args()

    try:
        assemble_chunks_to_a4(
            args.chunks,
            args.output,
            dpi=args.dpi,
            margin_px=args.margin,
            gap_px=args.gap,
            debug=args.debug,
            mooring_name=args.mooring_name,
        )

    except Exception as e:
        print(f"Error: {e}")
        return 1

    return 0


if __name__ == "__main__":
    exit(main())
