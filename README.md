# Mooring Diagram Generator

Generate oceanographic mooring diagrams from YAML configuration files.

## Setup

```bash
python -m venv venv
source venv/bin/activate  # activate before installing or running
pip install -r requirements.txt
pip install -e .          # install the moordiag CLI
```

## Usage

The package installs a `moordiag` command with two subcommands.

### `moordiag hardware` — detailed hardware diagram

Shows every component (shackles, ropes, floats, instruments, anchor) with
HAB-based spacing so vertical positions reflect actual depths.

```bash
moordiag hardware config/dsK2_manual.mooring.yaml
moordiag hardware config/dsK2_manual.mooring.yaml -o output_dir
moordiag hardware config/dsK2_manual.mooring.yaml --hab
moordiag hardware config/dsK2_manual.mooring.yaml --dpi 150
```

Options:

| Flag | Default | Description |
|---|---|---|
| `-o, --output-dir` | `diagrams/` | Output directory |
| `--hab / --no-hab` | on | Show height-above-bottom labels (use --no-hab for depth) |
| `--dpi` | 300 | Output resolution |
| `--debug` | off | Print layout debug info |

Output: `<output_dir>/<mooring_name>.pdf` (A4 pages assembled from sliced chunks)

### `moordiag single` — streamlined single diagram

Shows instruments, floats, release, and anchor stacked by image size.
Rope lengths do not affect spacing — useful for a compact at-a-glance view.

```bash
moordiag single config/dsK2_manual.mooring.yaml
moordiag single config/dsK2_manual.mooring.yaml -o output_dir
moordiag single config/dsK2_manual.mooring.yaml --no-hab
```

Options:

| Flag | Default | Description |
|---|---|---|
| `-o, --output-dir` | `diagrams/` | Output directory |
| `--hab / --no-hab` | on | Show height-above-bottom labels |
| `--dpi` | 300 | Output resolution |
| `--debug` | off | Print layout debug info |

Output: `<output_dir>/<mooring_name>_single.pdf`

## Configuration format

Hardware YAML files use an `inline` / `clamp` structure:

```yaml
name: dsK2
year: 2026
waterdepth: 925
cruise: MSM142

clamp:          # instruments clamped to the mooring rope
- clamp_id: '1'
  label: SM-p
  image: microcat.png
  hab: 633.9

inline:         # hardware components in-line on the rope (bottom → top)
- position: '47'
  label: Anchor
  hardware_type: anchor_weight
  image: anchor_wheel.png
  length: 1.0
```

See `config/test_simple.mooring.yaml` for a minimal example.

## File structure

```
mooring_diagram/    # Python package
  cli.py            # moordiag entry point
  hardware.py       # hardware diagram generator
  single.py         # streamlined diagram generator
  drawing.py        # matplotlib drawing primitives
  page_generator.py # per-page layout and rendering
  tools.py          # layout calculation utilities
  slicer.py         # tall-diagram → page-height chunks
  assembler.py      # chunks → A4 PDF
config/             # mooring YAML configs (MSM142 cruise data)
elements/           # PNG images for mooring hardware/instruments
diagrams/           # generated output (gitignored)
```
