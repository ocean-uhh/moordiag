#!/bin/bash
# shellcheck shell=bash

# Generate hardware mooring diagrams using unlimited height approach
# and create optimized A4 PDFs with slicing and assembly
# Usage: ./generate_hardware.sh
# Cruise data is expected in config-msm142/

set -euo pipefail

echo "=== Generating Unlimited Hardware Diagrams ==="

mkdir -p diagrams/chunks
mkdir -p diagrams/pdf

for config_file in config-msm142/*_manual.mooring.yaml; do
    if [ -f "$config_file" ]; then
        echo "Processing: $(basename "$config_file")"

        base_filename=$(basename "$config_file" _manual.mooring.yaml)

        echo "  -> Generating unlimited height diagram..."
        python3 generate_hardware_diagram_unlimited.py "$config_file" --use-hab

        if [ -f "diagrams/${base_filename}.png" ]; then
            echo "  -> Slicing diagram into optimized chunks..."
            python3 slice_diagram.py "diagrams/${base_filename}.png" \
                --output-dir "diagrams/chunks/${base_filename}" --page-height 8.5 --debug

            if [ -d "diagrams/chunks/${base_filename}" ] && [ "$(ls -A "diagrams/chunks/${base_filename}")" ]; then
                chunk_files=$(find "diagrams/chunks/${base_filename}" -name "${base_filename}_chunk*.png" | sort -V)

                if [ -n "$chunk_files" ]; then
                    chunk_count=$(echo "$chunk_files" | wc -l | tr -d ' ')
                    echo "  -> Assembling ${chunk_count} chunks into A4 PDF..."
                    # shellcheck disable=SC2086
                    python3 assemble_a4_pdf.py $chunk_files \
                        --output "diagrams/pdf/${base_filename}_hardware_a4.pdf" \
                        --mooring-name "$base_filename" --debug
                    echo "  -> A4 PDF created: diagrams/pdf/${base_filename}_hardware_a4.pdf"
                else
                    echo "  -> Warning: No chunk files found for ${base_filename}"
                fi
            else
                echo "  -> Warning: Slicing failed for ${base_filename}"
            fi
        else
            echo "  -> Warning: Diagram generation failed for ${base_filename}"
        fi

        echo ""
    fi
done

echo "=== Hardware Diagram Generation Complete! ==="
echo "Full resolution diagrams (PNG): diagrams/*.png"
echo "Chunked images: diagrams/chunks/*/"
echo "A4 PDFs with metadata space: diagrams/pdf/*_hardware_a4.pdf"
echo ""
echo "A4 PDFs are optimized for printing with:"
echo "  - 9.5\" content height (1.5\" space for metadata)"
echo "  - Side-by-side layout (surface + middle, then anchor)"
echo "  - Dashed lines showing chunk boundaries"
echo "  - Continuous black connecting lines"
