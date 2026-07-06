# Quickstart

This guide walks through generating a mooring diagram from a YAML configuration file.

## Prerequisites

Install the package (see [Installation](installation.md)):

```bash
pip install mooring-diagram
```

## Step 1 — Create a mooring YAML

A minimal mooring configuration (`my_mooring.yaml`):

```yaml
name: my_mooring_2026
year: 2026
waterdepth: 700
cruise: MSM142
ship: Merian
deployment_time: '2026-05-05T00:00:00'
recovery_time: '2027-05-05T00:00:00'
planned_latitude: 65.594
planned_longitude: -29.467
elements:
  - position: '1'
    serial: 'n/a'
    label: 'Recovery float'
    image: top_float.png
    hab: 500
  - position: '2'
    serial: '0001 + 0002'
    label: '2 Releases'
    image: release_pair.png
    hab: 10
  - position: '3'
    serial: 'n/a'
    label: 'Anchor'
    image: anchor_wheel.png
    hab: 0
```

Elements require either `hab` (height above bottom in metres) or `depth`
(negative metres below surface). If both are given, `hab` takes priority.

## Step 2 — Generate the diagram

```bash
python generate_hardware_diagram_unlimited.py my_mooring.yaml --use-hab
```

This produces `diagrams/my_mooring_2026.png` and a matching PDF.

## Step 3 — Multi-mooring batch generation

To generate diagrams for all moorings in a directory:

```bash
bash generate_hardware.sh
```

See `generate_hardware.sh` for configuration options.
