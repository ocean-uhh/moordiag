#!/bin/bash

# Generate all mooring diagrams and array diagram
# Usage: ./generate_diagrams.sh

echo "=== Generating Individual Mooring Diagrams ==="

# Find all mooring YAML files and generate individual diagrams
for config_file in config/*.mooring.yaml; do
    if [ -f "$config_file" ]; then
        echo "Generating diagram for: $(basename "$config_file")"
        python3 generate_mooring_diagram.py "$config_file" --use-hab
    fi
done

echo ""
echo "=== Generating Hardware Diagrams for Translated Files ==="

# Generate hardware diagrams for translated mooring files
#python generate_hardware_diagram.py config/dsG1_manual.mooring.yaml --use-depth
python generate_hardware_diagram.py config/dsG3_manual.mooring.yaml --use-hab
#python generate_hardware_diagram.py config/dsG2_translated.mooring.yaml --use-depth
#python generate_hardware_diagram.py config/dsK1_translated.mooring.yaml --use-depth
#python generate_hardware_diagram.py config/dsK2_translated.mooring.yaml --use-depth
#python generate_hardware_diagram.py config/dsK3_translated.mooring.yaml --use-depth
python generate_hardware_diagram_unlimited.py config/dsG2_manual.mooring_enriched.yaml --use-hab

echo ""
echo "=== Generating Hardware Diagrams with Enriched YAML ==="

# Generate enriched hardware diagrams for manual mooring files
for config_file in config/*_manual.mooring.yaml; do
    if [ -f "$config_file" ]; then
        echo "Generating enriched hardware diagram for: $(basename "$config_file")"
        python generate_hardware_diagram.py "$config_file" --use-hab
    fi
done

echo ""
echo "=== Generating Array Diagram ==="

# Generate the array diagram
python3 generate_array_diagram.py config/dsTriangles_2026.array.yaml

echo ""
echo "=== All diagrams generated successfully! ==="
echo "Individual diagrams (PNG): diagrams/*.png"
echo "Individual diagrams (PDF): diagrams/*.pdf"
echo "Hardware diagrams (PNG): diagrams/*_page*.png, diagrams/*_hardware.pdf"
echo "Enriched YAML files: config/*_enriched.mooring.yaml"
echo "Array diagram (PNG): diagrams/MIXSED_array.png"
echo "Array diagram (PDF): diagrams/MIXSED_array.pdf"