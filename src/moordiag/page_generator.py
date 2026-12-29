#!/usr/bin/env python3
"""Draw one column of positioned mooring elements as a PNG and a PDF page."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
from matplotlib.axes import Axes

from . import CREATOR
from .drawing import (
    add_depth_labels,
    add_element_labels,
    draw_mooring_line,
    place_images,
)
from .tools import calculate_subplot_layout

CONTENT_WIDTH_INCHES = 5.5


def generate_single_page(
    layout: dict[str, Any],
    config: dict[str, Any],
    image_metadata: dict[str, Any],
    output_dir: str,
    dpi: int = 300,
    *legacy_args: int | str | bool,
    **legacy_kwargs: int | str | bool,
) -> str:
    """Draw a mooring as one centered column, sized to its elements.

    Parameters
    ----------
    layout : dict
        Layout with ``elements``: positioned elements, each with
        ``element``, ``y`` and ``height_inches``.
    config : dict
        Drawing configuration; ``name``, ``HARDWARE_MODE``, ``USE_HAB`` and
        ``SHOW_SAMPLE_INTERVAL`` are read here.
    image_metadata : dict
        Element image sizes, keyed by file name.
    output_dir : str
        Folder for ``<name>.png`` and ``<name>.pdf``.
    dpi : int, default 300
        Resolution of the PNG.
    *legacy_args, **legacy_kwargs : int, str or bool
        The arguments before 0.2.0, when ``layout`` was ``page_data`` with
        ``left``, ``right`` and ``has_anchor``. They warn and are removed in
        0.4.0.

    Returns
    -------
    str
        Path of the PNG.

    """
    if "left" in layout:
        return legacy_single_page(
            layout,
            config,
            image_metadata,
            output_dir,
            dpi,
            *legacy_args,
            **legacy_kwargs,
        )
    elements = layout["elements"]
    if elements:
        max_y = max(pos["y"] + pos["height_inches"] / 2 for pos in elements)
        min_y = min(pos["y"] - pos["height_inches"] / 2 for pos in elements)
    else:
        max_y, min_y = 10.0, 0.0
    content_height = max_y - min_y + 1.0
    print(f'Content size: {CONTENT_WIDTH_INCHES:.2f}" x {content_height:.2f}"')

    page_width = CONTENT_WIDTH_INCHES + 1.0
    page_config = {
        **config,
        "PAGE_WIDTH": page_width,
        "PAGE_HEIGHT": content_height + 1.0,
        "Y_LIMIT_TOP": content_height,
        "Y_LIMIT_BOTTOM": min_y - 0.5,
    }
    output_path = str(Path(output_dir) / f"{config.get('name', 'mooring')}.png")

    fig, ax = plt.subplots(figsize=(page_width, content_height + 1.0))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_xlim(0, page_width)
    ax.set_ylim(min_y - 0.5, content_height)
    ax.axis("off")

    column = calculate_subplot_layout(
        elements, image_metadata, "top_down", page_width / 2, page_config
    )
    has_anchor = any(
        item["element"].get("hardware_type") == "anchor_weight" for item in elements
    )
    if not has_anchor:
        draw_mooring_line(ax, column, start="below")
    elif not page_config.get("HARDWARE_MODE", False):
        draw_mooring_line(ax, column, start="top")
    place_images(ax, column, image_metadata, page_config)
    add_depth_labels(ax, column, page_config.get("USE_HAB", False), page_config)
    add_element_labels(
        ax,
        column,
        show_sample_interval=page_config.get("SHOW_SAMPLE_INTERVAL", False),
    )
    draw_mooring_line(ax, column, start="center", alpha=0.7)

    plt.savefig(
        output_path,
        dpi=dpi,
        bbox_inches="tight",
        facecolor="white",
        edgecolor="none",
        metadata={"Software": CREATOR},
    )
    pdf_path = output_path.replace(".png", ".pdf")
    plt.savefig(
        pdf_path, facecolor="white", edgecolor="none", metadata={"Creator": CREATOR}
    )
    plt.close()

    print(f"Page 1 saved to: {output_path}")
    print(f"Page 1 PDF saved to: {pdf_path}")
    return output_path


def legacy_single_page(
    page_data: dict[str, Any],
    config: dict[str, Any],
    image_metadata: dict[str, Any],
    page_num: int = 1,
    total_pages: int = 1,
    output_dir: str = ".",
    dpi: int = 300,
    temp_file: bool = False,  # noqa: ARG001  # pre-0.2.0 argument, ignored
    skip_metadata: bool = True,  # noqa: ARG001  # pre-0.2.0 argument, ignored
    debug_mode: bool = False,  # noqa: ARG001  # pre-0.2.0 argument, ignored
) -> str:
    """Draw a page from the pre-0.2.0 ``generate_single_page`` arguments.

    A one-column first page (``right`` empty, page 1 of 1) is drawn exactly as
    before; a two-column or later page is drawn as one column.

    Parameters
    ----------
    page_data : dict
        ``left`` and ``right`` lists of positioned elements, and ``has_anchor``.
    config : dict
        Drawing configuration.
    image_metadata : dict
        Element image sizes, keyed by file name.
    page_num : int, default 1
        Page number.
    total_pages : int, default 1
        Number of pages.
    output_dir : str, default "."
        Folder for the PNG and PDF.
    dpi : int, default 300
        Resolution of the PNG.
    temp_file, skip_metadata, debug_mode : bool
        Accepted and ignored.

    Returns
    -------
    str
        Path of the PNG.

    """
    message = (
        "generate_single_page(page_data, config, image_metadata, page_num,"
        " total_pages, output_dir, ...) is deprecated and is removed in 0.4.0;"
        " use generate_single_page({'elements': ...}, config, image_metadata,"
        " output_dir, dpi)"
    )
    if page_data["right"] or page_num != 1 or total_pages != 1:
        message += "; two-column and later pages are drawn as one column, which differs"
    warnings.warn(message, DeprecationWarning, stacklevel=3)
    layout = {"elements": page_data["left"] + page_data["right"]}
    return generate_single_page(layout, config, image_metadata, output_dir, dpi)


def add_mooring_backbone_line(ax: Axes, layout: dict[str, Any]) -> None:
    """Draw the mooring line from the bottom element's center (deprecated).

    Use ``draw_mooring_line(ax, layout, start="center", alpha=0.7)``; this name
    is removed in 0.4.0.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        Axes to draw on.
    layout : dict
        Layout with ``elements`` and ``center_x``.

    """
    warnings.warn(
        "add_mooring_backbone_line is deprecated and is removed in 0.4.0; use"
        ' draw_mooring_line(ax, layout, start="center", alpha=0.7)',
        DeprecationWarning,
        stacklevel=2,
    )
    if layout and layout.get("elements"):
        draw_mooring_line(ax, layout, start="center", alpha=0.7)
