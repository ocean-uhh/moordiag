#!/usr/bin/env python3
"""
Mooring Diagram Generator

Generates oceanographic mooring diagrams from YAML configuration files.
"""

import argparse
import os

# Import our helper modules
from mooring_diagram.readers import load_image_metadata, load_mooring_config
from mooring_diagram.tools import (
    sort_elements_by_depth, expand_repeats, 
    split_elements_into_pages, calculate_layout_positions,
    calculate_missing_depth_or_hab
)
from mooring_diagram.page_generator import generate_single_page


# === USER EDITABLE PARAMETERS ===
# Image scaling and spacing
SCALE_FACTOR = 0.008        # Image scaling factor
SPACING_PX = 200           # Normal spacing between images in pixels
CLOSE_SPACING_PX = 50      # Spacing for elements within CLOSE_THRESHOLD_M
REPEAT_SPACING_PX = 20      # Spacing within repeat groups
CLOSE_THRESHOLD_M = 5      # Depth difference threshold for close spacing (meters)

# Page layout
PAGE_WIDTH = 8.27          # A4 width in inches
PAGE_HEIGHT = 11.69        # A4 height in inches
IMAGE_DPI = 3.0            # Image DPI scaling factor
MARGIN_TOP = 2.0           # Top margin in inches
Y_LIMIT_TOP = 10.5         # Upper y-axis limit
Y_LIMIT_BOTTOM = -1.3      # Lower y-axis limit
# ================================

# Configuration object for passing to helper functions
CONFIG = {
    'SCALE_FACTOR': SCALE_FACTOR,
    'SPACING_PX': SPACING_PX,
    'CLOSE_SPACING_PX': CLOSE_SPACING_PX,
    'REPEAT_SPACING_PX': REPEAT_SPACING_PX,
    'CLOSE_THRESHOLD_M': CLOSE_THRESHOLD_M,
    'PAGE_WIDTH': PAGE_WIDTH,
    'PAGE_HEIGHT': PAGE_HEIGHT,
    'IMAGE_DPI': IMAGE_DPI,
    'MARGIN_TOP': MARGIN_TOP,
    'Y_LIMIT_TOP': Y_LIMIT_TOP,
    'Y_LIMIT_BOTTOM': Y_LIMIT_BOTTOM
}


def calculate_layout(elements, image_metadata):
    """Calculate layout positions for elements using the tools module"""
    use_hab = CONFIG.get('USE_HAB', False)
    expanded_elements = expand_repeats(elements)
    sorted_elements = sort_elements_by_depth(expanded_elements, use_hab)
    
    # Use the refined calculation from tools module
    positions = calculate_layout_positions(sorted_elements, image_metadata, CONFIG)
    
    # Convert to the format expected by the rest of the system
    center_x = PAGE_WIDTH / 2
    layout = {
        'elements': [],
        'center_x': center_x
    }
    
    for pos in positions:
        layout['elements'].append({
            'element': pos['element'],
            'x': center_x,
            'y': pos['y'],
            'height_inches': pos['height_inches']
        })
    
    return layout


def generate_diagram(config_path, output_path=None, dpi=300, use_hab=False):
    """Generate mooring diagram(s) from configuration file"""
    # Load data
    config = load_mooring_config(config_path)
    image_metadata = load_image_metadata()
    
    # Calculate missing depth or HAB values for all elements
    waterdepth = config.get('waterdepth', 0)
    for element in config['elements']:
        calculate_missing_depth_or_hab(element, waterdepth)
    
    # Setup output directory
    if output_path is None:
        os.makedirs('diagrams', exist_ok=True)
        output_dir = 'diagrams'
    else:
        output_dir = os.path.dirname(output_path) or 'diagrams'
        os.makedirs(output_dir, exist_ok=True)
    
    # Add use_hab flag to CONFIG
    CONFIG['USE_HAB'] = use_hab
    
    # Calculate layout for all elements
    layout = calculate_layout(config['elements'], image_metadata)
    
    # Always use height-based splitting to determine optimal page layout
    total_elements = len(layout['elements'])
    print(f"Processing {total_elements} elements with height-based splitting")
    pages = split_elements_into_pages(layout['elements'], image_metadata, CONFIG)
    
    # Generate pages (reverse order so page 1 has anchor)
    output_paths = []
    mooring_name = config.get('name', 'mooring')
    
    # Generate individual PNG pages
    for i, page_data in enumerate(reversed(pages)):
        page_num = i + 1  # Page 1, 2, 3... (reversed from creation order)
        
        # Pass CONFIG to generate_single_page so it has access to layout parameters
        page_path = generate_single_page(page_data, {**config, **CONFIG}, image_metadata, page_num, len(pages), output_dir, dpi)
        output_paths.append(page_path)
    
    # Combine individual PDFs into a multi-page PDF if there are multiple pages
    if len(pages) > 1:
        combined_pdf_path = f"{output_dir}/{mooring_name}.pdf"
        try:
            from pypdf import PdfWriter
            
            writer = PdfWriter()
            
            # Add each page PDF to the combined PDF
            for output_path in output_paths:
                pdf_path = output_path.replace('.png', '.pdf')
                if os.path.exists(pdf_path):
                    with open(pdf_path, 'rb') as pdf_file:
                        from pypdf import PdfReader
                        reader = PdfReader(pdf_file)
                        for page in reader.pages:
                            writer.add_page(page)
            
            # Save the combined PDF
            with open(combined_pdf_path, 'wb') as output_file:
                writer.write(output_file)
            
            print(f"Multi-page PDF saved to: {combined_pdf_path}")
            
            # Delete individual page PDFs after successful combination
            for output_path in output_paths:
                pdf_path = output_path.replace('.png', '.pdf')
                if os.path.exists(pdf_path):
                    os.remove(pdf_path)
                    print(f"Cleaned up: {pdf_path}")
            
        except ImportError:
            print("Warning: pypdf not installed. Install with: pip install pypdf")
            print("Individual page PDFs are available instead.")
    
    if len(output_paths) == 1:
        print(f"Mooring diagram saved to: {output_paths[0]}")
        return output_paths[0]
    else:
        print(f"Mooring diagram saved as {len(output_paths)} pages")
        return output_paths


def main():
    """Command line interface"""
    parser = argparse.ArgumentParser(description='Generate oceanographic mooring diagrams')
    parser.add_argument('config_file', help='Path to mooring YAML configuration file')
    parser.add_argument('-o', '--output', help='Output file path')
    parser.add_argument('--dpi', type=int, default=300,
                       help='Output resolution in DPI (default: 300)')
    parser.add_argument('--use-hab', action='store_true',
                       help='Use height above bottom (HAB) values for positioning/sorting (depth values still displayed)')
    
    args = parser.parse_args()
    
    # Generate diagram
    generate_diagram(args.config_file, args.output, args.dpi, args.use_hab)


if __name__ == '__main__':
    main()