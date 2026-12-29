# Changelog

All notable changes to moordiag are listed here, in [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) form.

## [Unreleased]

### Breaking changes
- Removed without a warning: `add_metadata_box`, `add_continuation_indicator`, 15 functions of the old page-by-page layout, and the two-column and multi-page paths of `generate_single_page` (#7, #11).
- Removed the unused arguments `vocab`, `current_plot_y` and `direction` (#7).
- Renamed without a warning: `array_tools.calculate_array_layout_positions` to `array_layout_positions`, and `ARRAY_KEEP_INLINE` and `SINGLE_KEEP_INLINE` to `tools.KEEP_INLINE` (#7).
- The package is in `src/moordiag`; an editable install made before this must be redone (#13).

### Added
- Layout regression tests for the hardware and single diagrams, and a coverage gate in CI (#4).
- Element images for the HMBE-64 elliptical float and a sediment trap (`hardware_type: sediment_trap`) (#9).
- Each PNG and PDF records the moordiag version that drew it (PNG `Software`, PDF `Creator`) (#13).
- CI checks that the built wheel installs and draws a diagram, and that name counts stay within their limits (#13).

### Changed
- Ruff uses the same settings as ctdcast, with type annotations, numpy docstrings and a complexity limit, and runs in CI (#5, #6, #7).
- The hardware, single and array diagrams share their drawing and layout functions; the diagrams are unchanged (#7, #11, #12).
- The A4 and array metadata tables take the position from the seabed, deployment, planned, then plain keys (#12).
- The July 2026 modules moved to `archive/` and are no longer in the wheel (#13).

### Deprecated
- `place_array_images`, `draw_array_mooring_line`, `add_mooring_backbone_line` and `expand_repeats_hardware` warn and are removed in 0.4.0; each warning names the replacement (#11, #12).
- The pre-0.2.0 arguments of `generate_single_page` and `draw_mooring_line` warn and are removed in 0.4.0 (#11).

### Fixed
- `moordiag array --dpi` sets the resolution of the images in the array PDF (#7).
- `moordiag hardware -o .` and `moordiag single -o .` write the PNG to the current folder, not to `diagrams/` (#7).
- A clamp with no `hab` or `depth`, or an array mooring without an inline design, stops with a `Config error` naming it (#8).
- `moordiag hardware` and `moordiag single` finish at `--dpi` below 300 (#10).
- `--no-hab` labels each element with its depth in the hardware and single diagrams (#10).
- `split_lengths` keeps a rope's total length when no instrument is clamped on it (#10).
- The array metadata table uses the deployment or planned position when `seabed_latitude` is empty and shows `N/A` for a missing water depth; the A4 table shows a latitude or longitude of 0 (#12).

### Removed
- The PyPI publish workflow and `scripts/`; moordiag is installed from GitHub and run with its command (#5, #7).

## [0.1.0] - 2026-12-21

### Fixed
- Output names from YAMLs of record (`<name>_<n>_<year>.mooring.yaml`, enriched or not) no longer keep the `.mooring` suffix.

### Changed
- Page headers and the metadata table show the YAML's `name` field when it has one, else the name from the filename.
- Dependencies are declared in `pyproject.toml` (extras `test`, `docs`, `dev`); `requirements*.txt` are removed, so install with `pip install -e ".[dev]"`.
- The docs deploy replaces the `gh-pages` branch with one commit each run.
