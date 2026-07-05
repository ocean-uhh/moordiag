#!/bin/bash

# Test script to generate 4 outputs for depth ordering analysis
echo "Generating test outputs for depth ordering analysis..."

# 1. Mooring diagram with depth mode
echo "1. Mooring diagram (depth mode)..."
python generate_mooring_diagram.py config/test_depth_order.mooring.yaml -o diagrams/test_mooring_depth.png
mv diagrams/test_mooring_depth.pdf diagrams/test_mooring_depth_final.pdf 2>/dev/null || true

# 2. Mooring diagram with HAB mode  
echo "2. Mooring diagram (HAB mode)..."
python generate_mooring_diagram.py config/test_depth_order.mooring.yaml -o diagrams/test_mooring_hab.png --use-hab
mv diagrams/test_mooring_hab.pdf diagrams/test_mooring_hab_final.pdf 2>/dev/null || true

# 3. Array diagram with depth mode
echo "3. Array diagram (depth mode)..."
python generate_array_diagram.py config/test_depth_order.array.yaml -o diagrams/test_array_depth.png

# 4. Array diagram with HAB mode
echo "4. Array diagram (HAB mode)..."
python generate_array_diagram.py config/test_depth_order.array.yaml -o diagrams/test_array_hab.png --use-hab

echo ""
echo "=== Test outputs generated in diagrams/ directory ==="
echo "Files to check:"
echo "1. test_mooring_depth.pdf   - Mooring diagram (depth mode)"
echo "2. test_mooring_hab.pdf     - Mooring diagram (HAB mode)"
echo "3. test_array_depth.pdf     - Array diagram (depth mode)"
echo "4. test_array_hab.pdf       - Array diagram (HAB mode)"
echo ""
echo "=== Expected behavior in ALL 4 diagrams ==="
echo "- Element 1 should appear ABOVE Element 2 (both at same depth/HAB)"
echo "- Anchor should be at BOTTOM of each mooring"
echo "- General depth order: shallow elements at top, deep elements at bottom"