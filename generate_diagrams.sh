#!/bin/bash
# shellcheck shell=bash

# Generate all mooring diagrams and array diagram
# Usage: ./generate_diagrams.sh
# Cruise data is expected in config-msm142/

set -euo pipefail

echo "=== Generating Individual Mooring Diagrams ==="

for config_file in config-msm142/*.mooring.yaml; do
    if [ -f "$config_file" ]; then
        echo "Generating diagram for: $(basename "$config_file")"
        python3 generate_mooring_diagram.py "$config_file" --use-hab
    fi
done

echo ""
echo "=== Generating Hardware Diagrams ==="

for config_file in config-msm142/*_manual.mooring.yaml; do
    if [ -f "$config_file" ]; then
        echo "Generating hardware diagram for: $(basename "$config_file")"
        python3 generate_hardware_diagram_unlimited.py "$config_file" --use-hab
    fi
done

echo ""
echo "=== Generating Array Diagram ==="

python3 generate_array_diagram.py config-msm142/dsTriangles_2026.array.yaml

echo ""
echo "=== All diagrams generated successfully! ==="
echo "Individual diagrams (PNG): diagrams/*.png"
echo "Individual diagrams (PDF): diagrams/*.pdf"
echo "Hardware diagrams (PNG): diagrams/*_page*.png, diagrams/*_hardware.pdf"
echo "Array diagram (PNG): diagrams/MIXSED_array.png"
echo "Array diagram (PDF): diagrams/MIXSED_array.pdf"
