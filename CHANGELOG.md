# Changelog

All notable changes to moordiag are listed here, in [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) form.

## [Unreleased]

### Added
- Layout regression tests: for the hardware and single diagrams of the six example moorings, the page, column and alignment of each chunk, and the PDF page count.
- CI: coverage gate at 57 % (measured 58 %) on one Ubuntu cell; the other cells (Ubuntu 3.10-3.13, macOS and Windows 3.12) run without coverage.

### Changed
- Ruff uses the family rule set (imports, returns, simplifications, pathlib); the diagrams are unchanged.
- Public and internal functions carry type annotations, and docstrings use numpy sections; CI runs `ruff check` and `ruff format --check`.

### Removed
- The PyPI publish workflow; moordiag is installed from GitHub (see the installation page).

## [0.1.0] - 2026-12-21

### Fixed
- Output names from YAMLs of record (`<name>_<n>_<year>.mooring.yaml`, enriched or not) no longer keep the `.mooring` suffix.

### Changed
- Page headers and the metadata table show the YAML's `name` field when it has one, else the name from the filename.
- Dependencies are declared in `pyproject.toml` (extras `test`, `docs`, `dev`); `requirements*.txt` are removed, so install with `pip install -e ".[dev]"`.
- The docs deploy replaces the `gh-pages` branch with one commit each run.
