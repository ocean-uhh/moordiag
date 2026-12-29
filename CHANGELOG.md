# Changelog

All notable changes to moordiag are listed here, in [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) form.

## [Unreleased]

### Added
- Layout regression tests: for the hardware and single diagrams of the six example moorings, the page, column and alignment of each chunk, and the PDF page count (#4).
- CI: coverage gate on one Ubuntu cell, now 86 % (measured 87 %); the other cells (Ubuntu 3.10-3.13, macOS and Windows 3.12) run without coverage (#4).
- Element image `elliptical_float.png` for the DeepWater Buoyancy HMBE-64 elliptical float (63.8 in x 29.9 in), drawn to scale with the 44 in sphere in `ADCP_float_down.png`.
- Element image `sediment_trap.png` and inline `hardware_type: sediment_trap`, which the single and array diagrams keep, for moorings with a sediment trap.
- Each PNG and PDF records the moordiag version that drew it (PNG `Software`, PDF `Creator`); the images are unchanged (#NNN).
- CI builds the wheel, installs it in a new environment and draws dsG1 (#NNN).
- `scripts/check_names.py` checks names against the shared conventions; CI fails when a count rises above its limit in `pyproject.toml` (#NNN).

### Changed
- Ruff uses the family rule set (imports, returns, simplifications, pathlib); the diagrams are unchanged (#5).
- Public and internal functions carry type annotations, and docstrings use numpy sections; CI runs `ruff check` and `ruff format --check` (#6).
- Ruff checks complexity (C901); ten drawing and layout functions over the limit carry a per-line exception until each is split.
- The single and array diagrams share `tools.diagram_elements`, `tools.expand_repeats` and `tools.KEEP_INLINE` (was `ARRAY_KEEP_INLINE`, `SINGLE_KEEP_INLINE`).
- `array_tools.calculate_array_layout_positions` is renamed `array_layout_positions` and the array diagram now uses it.
- The hardware and single diagrams share one page function, `page_generator.generate_single_page(layout, config, image_metadata, output_dir, dpi)`, and one CLI pipeline, `cli.run_column_pipeline`; the diagrams are unchanged.
- One `drawing.draw_mooring_line(ax, layout, start, alpha)` draws the mooring line in the three diagrams.
- The hardware diagram uses `tools.expand_repeats`; copies of a repeated element keep their `hab` (#12).
- The A4 and array metadata tables take latitude and longitude from `tools.resolve_position`: seabed, deployment, planned, then plain keys (#12).
- Element labels in the single, hardware and array diagrams use `drawing.label_and_serial`, `group_repeats` and `group_label_position`.
- The package moved to `src/moordiag`, so tests run against the installed package (#NNN).
- The old July 2026 modules moved from `moordiag/archive/` to `archive/` and are no longer in the wheel (#NNN).

### Deprecated
- `array_drawing.place_array_images` warns and is removed in 0.4.0; use `drawing.place_images`.
- `array_drawing.draw_array_mooring_line` and `page_generator.add_mooring_backbone_line` warn and are removed in 0.4.0; use `drawing.draw_mooring_line`.
- The pre-0.2.0 arguments of `generate_single_page` and `draw_mooring_line` warn and are removed in 0.4.0.
- `tools.expand_repeats_hardware` warns and is removed in 0.4.0; use `tools.expand_repeats` (#12).

### Fixed
- `moordiag array --dpi` sets the resolution of the images in the array PDF; it was ignored, so they were drawn at 100 dpi.
- `moordiag hardware -o .` and `moordiag single -o .` write the diagram PNG to the current folder, not to `diagrams/`.
- A clamp with `hab: null` (or neither `hab` nor `depth`), and an array mooring without an inline design, now stop with a `Config error` naming them, instead of a `TypeError` or `KeyError`.
- `moordiag hardware` and `moordiag single` finish at `--dpi` values below 300; the page layout no longer stops on a chunk that does not fit, which used memory until the process was killed.
- `--no-hab` labels each element with its depth (water depth less height above bottom) in the hardware and single diagrams; it gave minus the water depth, or heights.
- `split_lengths` keeps a rope's total length when no instrument is clamped on it.
- The array metadata table falls back to the deployment or planned position when `seabed_latitude` is empty, and the A4 table shows a latitude or longitude of 0 (#12).
- The array metadata table shows `N/A` for a missing water depth, not `N/Am` (#12).

### Removed
- The PyPI publish workflow; moordiag is installed from GitHub (see the installation page) (#5).
- 15 unused functions left from the page-by-page layout that slicing replaced: rope splitting, page and column splitting, PNG crop and measure, `update_yaml_with_calc_hab`, `add_timestamp`.
- `scripts/`: the July 2026 scripts the CLI verbs replaced; both runnable ones already failed to import.
- `add_metadata_box`, `add_continuation_indicator`, and the two-column and multi-page paths of `generate_single_page`, which no command reached.
- Unused arguments `vocab` (`add_array_element_labels`), `current_plot_y` (`draw_instruments_on_rope`) and `direction` (`calculate_layout_positions`).

## [0.1.0] - 2026-12-21

### Fixed
- Output names from YAMLs of record (`<name>_<n>_<year>.mooring.yaml`, enriched or not) no longer keep the `.mooring` suffix.

### Changed
- Page headers and the metadata table show the YAML's `name` field when it has one, else the name from the filename.
- Dependencies are declared in `pyproject.toml` (extras `test`, `docs`, `dev`); `requirements*.txt` are removed, so install with `pip install -e ".[dev]"`.
- The docs deploy replaces the `gh-pages` branch with one commit each run.
