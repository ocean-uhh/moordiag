"""Array diagram generator: multiple moorings on A3 landscape."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt

from .array_drawing import draw_array_mooring
from .array_tools import (
    apply_vocabulary_substitution,
    filter_elements,
    get_effective_vocabulary,
    load_array_config,
)
from .hardware import CONFIG, create_enriched_yaml, process_hardware_config
from .readers import load_image_metadata, load_mooring_config

# Inline types shown in the array (same as single)
ARRAY_KEEP_INLINE = {"recovery_line", "float", "release", "anchor_weight"}

ARRAY_CONFIG = {
    **CONFIG,
    "HARDWARE_MODE": False,
    "ARRAY_SCALE_FACTOR": 0.004,
    "ARRAY_SPACING_PX": 55,
    "ARRAY_CLOSE_SPACING_PX": 20,
    "ARRAY_REPEAT_SPACING_PX": 5,
    "CLOSE_THRESHOLD_M": 5,
    "PAGE_WIDTH": 16.54,  # A3 landscape (420 mm)
    "PAGE_HEIGHT": 11.69,  # A3 landscape (297 mm)
    "IMAGE_DPI": 3.0,
    "Y_LIMIT_TOP": 9.0,
    "Y_LIMIT_BOTTOM": 0.5,
}

DEFAULT_FILTER_CONFIG = {
    "remove_labels": [],
    "remove_na_serial": True,
    "keep_anchors": True,
    "remove_instruments": [],
}


def _expand_combined(combined: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expand repeat elements and assign unique original_element_id."""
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
                copy["hab"] = hab_base + i * 0.01
            expanded.append(copy)
    return expanded


def _load_enriched_config(
    config_path: str | Path, force_enrich: bool = False
) -> dict[str, Any]:
    """Load mooring config, running HAB enrichment if the enriched file doesn't exist."""
    config_path = Path(config_path)
    base_stem = config_path.with_suffix("").stem  # e.g. dsK1_manual
    enriched_path = config_path.parent / f"{base_stem}_enriched.mooring.yaml"
    if not force_enrich and enriched_path.exists():
        return load_mooring_config(str(enriched_path))
    config = load_mooring_config(str(config_path))
    elements = process_hardware_config(config)
    clamp_elements = config.get("clamp", [])
    enriched_yaml_path = create_enriched_yaml(
        str(config_path), elements, clamp_elements, config
    )
    return load_mooring_config(enriched_yaml_path)


def _build_element_list(enriched_config: dict[str, Any]) -> list[dict[str, Any]]:
    """Build flat element list from inline/clamp sections."""
    combined = []
    for elem in enriched_config.get("inline", []):
        if elem.get("hardware_type", "") not in ARRAY_KEEP_INLINE:
            continue
        hab_mid = (elem.get("hab_bottom", 0) + elem.get("hab_top", 0)) / 2
        combined.append({**elem, "hab": hab_mid})
    for elem in enriched_config.get("clamp", []):
        combined.append(elem)
    return combined


def generate_array_diagram(
    array_config_path: str | Path,
    output_dir: str | Path | None = None,
    dpi: int = 300,  # noqa: ARG001 — reserved for future per-mooring resolution control
    use_hab: bool = True,
    filter_config: dict[str, Any] | None = None,
    force_enrich: bool = False,
    show_sample_interval: bool = False,
) -> str:
    """Generate A3 landscape array diagram from an array YAML config.

    Parameters
    ----------
    array_config_path : str or Path
        Array YAML listing the moorings and their configs.
    output_dir : str or Path, optional
        Output directory; ``diagrams`` if None.
    dpi : int, default 300
        Not used; reserved for per-mooring resolution control.
    use_hab : bool, default True
        Label elements by height above bottom; depth if False.
    filter_config : dict, optional
        Element filtering rules for :func:`moordiag.array_tools.filter_elements`; the defaults if None.
    force_enrich : bool, default False
        Rerun the HAB enrichment even where an enriched YAML exists.
    show_sample_interval : bool, default False
        Append the sample interval in seconds to serial numbers.

    Returns
    -------
    str
        Path to the PDF written.

    """
    array_config_path = Path(array_config_path)
    array_config = load_array_config(str(array_config_path))
    image_metadata = load_image_metadata()

    effective_filter = filter_config or DEFAULT_FILTER_CONFIG
    base_config = {
        **ARRAY_CONFIG,
        "USE_HAB": use_hab,
        "SHOW_SAMPLE_INTERVAL": show_sample_interval,
    }

    if output_dir is None:
        output_dir = "diagrams"
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # Load, enrich, and prepare each mooring
    entries = sorted(array_config.get("moorings", []), key=lambda m: int(m["position"]))
    processed = []
    for entry in entries:
        config_file = array_config_path.parent / entry["config"]
        print(f"Loading {entry['mooring']} from {config_file.name}")

        enriched = _load_enriched_config(str(config_file), force_enrich=force_enrich)
        # Use name from source YAML (not stale enriched copy)
        source_config = load_mooring_config(str(config_file))
        enriched["name"] = source_config.get("name", entry["mooring"])
        elements = _build_element_list(enriched)
        elements = _expand_combined(elements)
        elements = filter_elements(elements, effective_filter)

        vocab = get_effective_vocabulary(
            array_config.get("vocab", []), entry.get("vocab", [])
        )
        elements = apply_vocabulary_substitution(elements, vocab)

        # Per-mooring plot_config overrides
        mooring_config = {**base_config}
        for override in entry.get("plot_config", []):
            for key, value in override.items():
                if key == "ARRAY_SPACING_PX":
                    mooring_config["ARRAY_SPACING_PX"] = value
                elif key == "ARRAY_CLOSE_SPACING_PX":
                    mooring_config["ARRAY_CLOSE_SPACING_PX"] = value
                elif key == "ARRAY_SCALE_FACTOR":
                    mooring_config["ARRAY_SCALE_FACTOR"] = value
                else:
                    mooring_config[key] = value

        processed.append(
            {
                "name": entry["mooring"],
                "waterdepth": enriched.get("waterdepth") or 0,
                "config": enriched,
                "elements": elements,
                "vocab": vocab,
                "y_offset": entry.get("y_offset", 0),
                "plot_config": entry.get("plot_config", []),
                "mooring_config": mooring_config,
            }
        )
        print(
            f"  {entry['mooring']}: {len(elements)} elements, {enriched.get('waterdepth') or 0}m"
        )

    PAGE_WIDTH = base_config["PAGE_WIDTH"]
    PAGE_HEIGHT = base_config["PAGE_HEIGHT"]
    Y_LIMIT_TOP = base_config["Y_LIMIT_TOP"]

    fig, ax = plt.subplots(figsize=(PAGE_WIDTH, PAGE_HEIGHT))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_xlim(0.85, PAGE_WIDTH - 0.85)
    ax.set_ylim(-1.5, Y_LIMIT_TOP)
    ax.axis("off")

    array_name = array_config.get("name", "Mooring Array")
    year = array_config.get("year", "")
    ax.text(
        PAGE_WIDTH / 2,
        Y_LIMIT_TOP + 0.3,
        f"{array_name} {year}".strip(),
        fontsize=16,
        fontweight="bold",
        horizontalalignment="center",
        verticalalignment="bottom",
    )

    # Distribute moorings evenly across the page
    num = len(processed)
    available = (PAGE_WIDTH - 0.85 - 0.85) - 2.0  # 1" margin each side
    spacing = available / (num - 1) if num > 1 else 0
    x_positions = [0.85 + 1.0 + spacing * i for i in range(num)]

    for mooring_data, x_pos in zip(processed, x_positions):
        print(f"Drawing {mooring_data['name']} at x={x_pos:.2f}")
        draw_array_mooring(
            ax,
            mooring_data,
            x_pos,
            image_metadata,
            mooring_data["mooring_config"],
            y_bottom=mooring_data.get("y_offset", 0),
        )

    output_pdf = str(
        Path(output_dir) / f"{array_config_path.with_suffix('').stem}_array.pdf"
    )
    plt.savefig(output_pdf, facecolor="white", edgecolor="none")
    plt.close()

    print(f"Array diagram saved to: {output_pdf}")
    return output_pdf
