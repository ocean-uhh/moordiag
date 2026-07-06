"""Command-line interface for mooring-diagram.

Usage:
    moordiag hardware config.yaml [options]
    moordiag single config.yaml [options]
"""

import argparse
import os
from pathlib import Path


def cmd_hardware(args):
    """Run the full hardware diagram pipeline: generate → slice → assemble."""
    from .hardware import generate_hardware_diagram
    from .slicer import slice_diagram
    from .assembler import assemble_chunks_to_a4

    output_dir = args.output_dir
    os.makedirs(output_dir, exist_ok=True)

    # Step 1: Generate tall PNG (unlimited height)
    png_path = generate_hardware_diagram(
        args.config,
        output_path=os.path.join(output_dir, "temp.png"),
        dpi=args.dpi,
        use_depth=not args.use_hab,  # depth labels not yet fully implemented
        use_hab=args.use_hab,
    )

    if not png_path:
        print("Error: hardware diagram generation failed")
        return 1

    # Step 2: Slice into A4-height chunks
    chunk_dir = os.path.join(output_dir, "chunks")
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
    config_stem = Path(args.config).stem
    # Strip enriched/mooring suffixes to get a clean base name
    mooring_name = config_stem.replace("_manual.mooring_enriched", "").replace(
        "_manual.mooring", ""
    )
    output_pdf = os.path.join(output_dir, f"{mooring_name}_hardware.pdf")

    assemble_chunks_to_a4(
        chunk_paths,
        output_pdf,
        dpi=args.dpi,
        debug=args.debug,
        mooring_name=mooring_name,
        config_path=args.config,
    )

    return 0


def cmd_single(args):
    """Run the streamlined diagram pipeline: generate (no shackles) → slice → assemble."""
    from .single import generate_single_diagram
    from .slicer import slice_diagram
    from .assembler import assemble_chunks_to_a4

    output_dir = args.output_dir
    os.makedirs(output_dir, exist_ok=True)

    png_path = generate_single_diagram(
        args.config,
        output_path=os.path.join(output_dir, "temp.png"),
        dpi=args.dpi,
        use_depth=False,
        use_hab=args.use_hab,
    )

    if not png_path:
        print("Error: single diagram generation failed")
        return 1

    chunk_dir = os.path.join(output_dir, "chunks")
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

    config_stem = Path(args.config).stem
    mooring_name = config_stem.replace("_manual.mooring_enriched", "").replace(
        "_manual.mooring", ""
    )
    output_pdf = os.path.join(output_dir, f"{mooring_name}_single.pdf")

    assemble_chunks_to_a4(
        chunk_paths,
        output_pdf,
        dpi=args.dpi,
        debug=args.debug,
        mooring_name=mooring_name,
        config_path=args.config,
    )

    return 0


def main():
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
        "--debug",
        action="store_true",
        help="Print debug information during processing",
    )
    sg.set_defaults(func=cmd_single)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    import sys

    sys.exit(main())
