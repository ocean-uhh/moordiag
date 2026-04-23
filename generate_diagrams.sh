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
echo "=== Generating Array Diagram ==="

# Generate the array diagram
python3 generate_array_diagram.py config/dsTriangles_2026.array.yaml

echo ""
echo "=== All diagrams generated successfully! ==="
echo "Individual diagrams (PNG): diagrams/*.png"
echo "Individual diagrams (PDF): diagrams/*.pdf"
echo "Array diagram (PNG): diagrams/MIXSED_array.png"
echo "Array diagram (PDF): diagrams/MIXSED_array.pdf"