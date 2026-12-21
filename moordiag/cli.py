"""Command-line interface for mooring-diagram.

Usage:
    moordiag hardware config.yaml [options]
    moordiag single config.yaml [options]
    moordiag array array_config.yaml [options]
    moordiag enrich config.yaml [config2.yaml ...]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _mooring_name_from_stem(stem: str) -> str:
    """Return the mooring name from a config filename stem.

    Strips the suffixes the config and enriched files carry, in any of the
    layouts in use: ``dsG1_manual.mooring``, ``dsG1_manual.mooring_enriched``,
    ``dsG1_manual_enriched.mooring``, ``dune2_1_2026.mooring`` and
    ``dune2_1_2026_enriched.mooring``.

    Parameters
    ----------
    stem : str
        Filename without its final ``.yaml`` extension (``Path.stem``).

    Returns
    -------
    str
        The stem without ``.mooring``, ``_enriched`` and ``_manual``; a stem
        with none of them is returned unchanged.

    """
    name = stem.removesuffix("_enriched").removesuffix(".mooring")
    return name.removesuffix("_enriched").removesuffix("_manual")


def cmd_hardware(args: argparse.Namespace) -> int:
    """Run the full hardware diagram pipeline: generate → slice → assemble."""
    from .assembler import assemble_chunks_to_a4
    from .hardware import generate_hardware_diagram
    from .slicer import slice_diagram

    output_dir = args.output_dir
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # Step 1: Generate tall PNG (unlimited height)
    png_path = generate_hardware_diagram(
        args.config,
        output_path=str(Path(output_dir) / "temp.png"),
        dpi=args.dpi,
        use_depth=not args.use_hab,  # depth labels not yet fully implemented
        use_hab=args.use_hab,
    )

    if not png_path:
        print("Error: hardware diagram generation failed")
        return 1

    # Step 2: Slice into A4-height chunks
    chunk_dir = str(Path(output_dir) / "chunks")
    chunk_paths = slice_diagram(
        png_path,
        chunk_dir,
        target_page_height_inches=9.5,
        dpi=args.dpi,
        debug=args.debug,
    )

    if not chunk_paths:
        print("Error: slicing produced no chunks")
        return 1

    # Step 3: Assemble chunks into A4 PDF
    mooring_name = _mooring_name_from_stem(Path(args.config).stem)
    output_pdf = str(Path(output_dir) / f"{mooring_name}_hardware.pdf")

    assemble_chunks_to_a4(
        chunk_paths,
        output_pdf,
        dpi=args.dpi,
        debug=args.debug,
        mooring_name=mooring_name,
        config_path=args.config,
    )

    return 0


def cmd_single(args: argparse.Namespace) -> int:
    """Run the streamlined diagram pipeline: generate (no shackles) → slice → assemble."""
    from .assembler import assemble_chunks_to_a4
    from .single import generate_single_diagram
    from .slicer import slice_diagram

    output_dir = args.output_dir
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    png_path = generate_single_diagram(
        args.config,
        output_path=str(Path(output_dir) / "temp.png"),
        dpi=args.dpi,
        use_depth=False,
        use_hab=args.use_hab,
        show_sample_interval=args.sample_interval,
    )

    if not png_path:
        print("Error: single diagram generation failed")
        return 1

    chunk_dir = str(Path(output_dir) / "chunks")
    chunk_paths = slice_diagram(
        png_path,
        chunk_dir,
        target_page_height_inches=9.5,
        dpi=args.dpi,
        debug=args.debug,
    )

    if not chunk_paths:
        print("Error: slicing produced no chunks")
        return 1

    mooring_name = _mooring_name_from_stem(Path(args.config).stem)
    output_pdf = str(Path(output_dir) / f"{mooring_name}_single.pdf")

    assemble_chunks_to_a4(
        chunk_paths,
        output_pdf,
        dpi=args.dpi,
        debug=args.debug,
        mooring_name=mooring_name,
        config_path=args.config,
    )

    return 0


def cmd_enrich(args: argparse.Namespace) -> int:
    """Walk inline elements from anchor upward, compute hab_bottom/hab_top, write *_enriched.yaml.

    Enrichment accumulates the physical length of each inline component (shackles,
    ropes, floats, etc.) to determine where each element sits relative to the seabed.
    Clamp instruments already carry explicit hab: values and pass through unchanged.
    The enriched file is what all diagram generators use for vertical positioning.
    """
    from .hardware import create_enriched_yaml, process_hardware_config
    from .readers import load_mooring_config

    output_dir = args.output_dir
    if output_dir:
        Path(output_dir).mkdir(parents=True, exist_ok=True)

    had_errors = False
    for config_path in args.configs:
        config_path = Path(config_path)
        if not config_path.exists():
            print(f"Error: {config_path} not found")
            had_errors = True
            continue
        config = load_mooring_config(str(config_path))
        elements = process_hardware_config(config)
        clamp_elements = config.get("clamp", [])
        out = create_enriched_yaml(
            str(config_path), elements, clamp_elements, config, output_dir=output_dir
        )
        print(f"Enriched: {out}")
    return 1 if had_errors else 0


def cmd_array(args: argparse.Namespace) -> int:
    """Generate A3 landscape array diagram from an array YAML config."""
    from .array import generate_array_diagram

    output_dir = args.output_dir
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    generate_array_diagram(
        args.config,
        output_dir=output_dir,
        dpi=args.dpi,
        use_hab=args.use_hab,
        force_enrich=args.enrich,
        show_sample_interval=args.sample_interval,
    )
    return 0


def main() -> int:
    """Entry point for the moordiag command."""
    parser = argparse.ArgumentParser(
        prog="moordiag",
        description="Generate oceanographic mooring diagrams from YAML configuration files.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # moordiag hardware
    hw = subparsers.add_parser(
        "hardware",
        help="Hardware diagram: shackles, ropes, floats, anchor (full detail)",
    )
    hw.add_argument(
        "config", help="Path to hardware YAML config file (inline/clamp format)"
    )
    hw.add_argument(
        "--output-dir",
        "-o",
        default="diagrams",
        help="Output directory (default: diagrams)",
    )
    hw.add_argument(
        "--dpi",
        type=int,
        default=300,
        help="Output resolution in DPI (default: 300)",
    )
    hw.add_argument(
        "--hab",
        dest="use_hab",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Show height-above-bottom labels (default: on); use --no-hab for depth labels",
    )
    hw.add_argument(
        "--debug",
        action="store_true",
        help="Print debug information during processing",
    )
    hw.set_defaults(func=cmd_hardware)

    # moordiag single
    sg = subparsers.add_parser(
        "single",
        help="Streamlined diagram: instruments, floats, rope backbone, anchor (no shackles)",
    )
    sg.add_argument(
        "config", help="Path to hardware YAML config file (inline/clamp format)"
    )
    sg.add_argument(
        "--output-dir",
        "-o",
        default="diagrams",
        help="Output directory (default: diagrams)",
    )
    sg.add_argument(
        "--dpi",
        type=int,
        default=300,
        help="Output resolution in DPI (default: 300)",
    )
    sg.add_argument(
        "--hab",
        dest="use_hab",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Show height-above-bottom labels (default: on); use --no-hab for depth labels",
    )
    sg.add_argument(
        "--sample-interval",
        dest="sample_interval",
        action="store_true",
        default=False,
        help="Append sample interval in seconds to serial numbers, e.g. '7512 (15)'",
    )
    sg.add_argument(
        "--debug",
        action="store_true",
        help="Print debug information during processing",
    )
    sg.set_defaults(func=cmd_single)

    # moordiag array
    ar = subparsers.add_parser(
        "array",
        help="Array diagram: all moorings on A3 landscape",
    )
    ar.add_argument("config", help="Path to array YAML config file")
    ar.add_argument(
        "--output-dir",
        "-o",
        default="diagrams",
        help="Output directory (default: diagrams)",
    )
    ar.add_argument(
        "--dpi",
        type=int,
        default=300,
        help="Output resolution in DPI (default: 300)",
    )
    ar.add_argument(
        "--hab",
        dest="use_hab",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Show height-above-bottom labels (default: on); use --no-hab for depth labels",
    )
    ar.add_argument(
        "--enrich",
        action="store_true",
        help="Re-run HAB enrichment even if enriched files already exist",
    )
    ar.add_argument(
        "--sample-interval",
        dest="sample_interval",
        action="store_true",
        default=False,
        help="Append sample interval in seconds to serial numbers, e.g. '7512 (15)'",
    )
    ar.set_defaults(func=cmd_array)

    # moordiag enrich
    en = subparsers.add_parser(
        "enrich",
        help="Pre-compute HAB values and write *_enriched.yaml alongside each config",
        description=(
            "Walk the inline: elements from anchor upward, accumulating component lengths "
            "to compute hab_bottom and hab_top for each element. Clamp instruments already "
            "carry explicit hab: values and pass through unchanged. The enriched file is what "
            "all diagram generators use for vertical positioning. Always overwrites."
        ),
    )
    en.add_argument(
        "configs",
        nargs="+",
        help="One or more mooring YAML config files to enrich",
    )
    en.add_argument(
        "--output-dir",
        "-o",
        default=None,
        help="Write enriched files to this directory instead of alongside source (default: same dir as source)",
    )
    en.set_defaults(func=cmd_enrich)

    args = parser.parse_args()
    try:
        return args.func(args)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    import sys

    sys.exit(main())
