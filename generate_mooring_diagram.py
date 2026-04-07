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
    split_elements_into_pages, calculate_layout_positions
)
from mooring_diagram.page_generator import generate_single_page


# === USER EDITABLE PARAMETERS ===
# Image scaling and spacing
SCALE_FACTOR = 0.008        # Image scaling factor
SPACING_PX = 250           # Normal spacing between images in pixels
CLOSE_SPACING_PX = 50      # Spacing for elements within CLOSE_THRESHOLD_M
REPEAT_SPACING_PX = 20      # Spacing within repeat groups
CLOSE_THRESHOLD_M = 5      # Depth difference threshold for close spacing (meters)

# Page layout
PAGE_WIDTH = 8.27          # A4 width in inches
PAGE_HEIGHT = 11.69        # A4 height in inches
IMAGE_DPI = 3.0            # Image DPI scaling factor
MARGIN_TOP = 2.0           # Top margin in inches
Y_LIMIT_TOP = 10.5         # Upper y-axis limit
Y_LIMIT_BOTTOM = -1        # Lower y-axis limit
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
    expanded_elements = expand_repeats(elements)
    sorted_elements = sort_elements_by_depth(expanded_elements)
    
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


def generate_diagram(config_path, output_path=None, dpi=300):
    """Generate mooring diagram(s) from configuration file"""
    # Load data
    config = load_mooring_config(config_path)
    image_metadata = load_image_metadata()
    
    # Setup output directory
    if output_path is None:
        os.makedirs('diagrams', exist_ok=True)
        output_dir = 'diagrams'
    else:
        output_dir = os.path.dirname(output_path) or 'diagrams'
        os.makedirs(output_dir, exist_ok=True)
    
    # Calculate layout for all elements
    layout = calculate_layout(config['elements'], image_metadata)
    
    # Always use height-based splitting to determine optimal page layout
    total_elements = len(layout['elements'])
    print(f"Processing {total_elements} elements with height-based splitting")
    pages = split_elements_into_pages(layout['elements'], image_metadata, CONFIG)
    
    # Generate pages (reverse order so page 1 has anchor)
    output_paths = []
    for i, page_data in enumerate(reversed(pages)):
        page_num = i + 1  # Page 1, 2, 3... (reversed from creation order)
        
        # Pass CONFIG to generate_single_page so it has access to layout parameters
        page_path = generate_single_page(page_data, {**config, **CONFIG}, image_metadata, page_num, len(pages), output_dir, dpi)
        output_paths.append(page_path)
    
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
    
    args = parser.parse_args()
    
    # Generate diagram
    generate_diagram(args.config_file, args.output, args.dpi)


if __name__ == '__main__':
    main()