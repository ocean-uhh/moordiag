#!/bin/bash

# Generate hardware mooring diagrams using unlimited height approach
# and create optimized A4 PDFs with slicing and assembly
# Usage: ./generate_hardware.sh

echo "=== Generating Unlimited Hardware Diagrams ==="

# Create output directories
mkdir -p diagrams/chunks
mkdir -p diagrams/pdf

# Generate unlimited hardware diagrams for manual mooring files
for config_file in config/*_manual.mooring.yaml; do
    if [ -f "$config_file" ]; then
        # Only process base manual files, not enriched ones
        
        echo "Processing: $(basename "$config_file")"
        
        # Extract base filename (without _manual.mooring.yaml) for consistent naming
        base_filename=$(basename "$config_file" _manual.mooring.yaml)
        
        echo "  -> Generating unlimited height diagram..."
        python generate_hardware_diagram_unlimited.py "$config_file" --use-hab
        
        # Check if the PNG was generated successfully (using YAML name, not filename)
        if [ -f "diagrams/${base_filename}.png" ]; then
            echo "  -> Slicing diagram into optimized chunks..."
            python slice_diagram.py "diagrams/${base_filename}.png" --output-dir "diagrams/chunks/${base_filename}" --page-height 8.5 --debug
            
            # Check if chunks were created successfully
            if [ -d "diagrams/chunks/${base_filename}" ] && [ "$(ls -A "diagrams/chunks/${base_filename}")" ]; then
                echo "  -> Assembling A4 PDF..."
                
                # Find all available chunk files and assemble them
                chunk_files=$(ls diagrams/chunks/${base_filename}/${base_filename}_chunk*.png 2>/dev/null | sort -V)
                
                if [ -n "$chunk_files" ]; then
                    echo "  -> Assembling $(echo "$chunk_files" | wc -l | tr -d ' ') chunks into A4 PDF..."
                    python assemble_a4_pdf.py $chunk_files \
                        --output "diagrams/pdf/${base_filename}_hardware_a4.pdf" \
                        --mooring-name "$yaml_name" --debug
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
echo "Individual diagrams (PDF): diagrams/*.pdf"
echo "Chunked images: diagrams/chunks/*/"
echo "A4 PDFs with metadata space: diagrams/pdf/*_hardware_a4.pdf"
echo "Enriched YAML files: config/*_enriched.yaml"
echo ""
echo "A4 PDFs are optimized for printing with:"
echo "  - 9.5\" content height (1.5\" space for metadata)"
echo "  - Side-by-side layout (surface + middle, then anchor)"
echo "  - Dashed lines showing chunk boundaries"
echo "  - Continuous black connecting lines"