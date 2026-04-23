#!/usr/bin/env python3
"""
Hardware Mooring Diagram Generator

Generates engineering/technical mooring diagrams focused on hardware components
from YAML configuration files with separate inline and clamp sections.
"""

import argparse
import os

# Import our helper modules
import yaml
from mooring_diagram.readers import load_image_metadata, load_mooring_config
from mooring_diagram.tools import (
    sort_elements_by_position, expand_repeats_hardware, 
    split_elements_into_pages, calculate_layout_positions_hardware
)
from mooring_diagram.page_generator import generate_single_page


# === USER EDITABLE PARAMETERS ===
# Image scaling and spacing for hardware diagrams
SCALE_FACTOR = 0.008        # Image scaling factor
SPACING_PX = 100           # Normal spacing between hardware components
REPEAT_SPACING_PX = 30      # Spacing within repeat groups
CLAMP_OFFSET_PX = 80        # Horizontal offset for clamp instruments

# Instrument spacing (reuse mooring diagram logic)
INSTRUMENT_SPACING_PX = 200        # Normal spacing between instruments in pixels
INSTRUMENT_CLOSE_SPACING_PX = 50   # Spacing for instruments within CLOSE_THRESHOLD_M
INSTRUMENT_CLOSE_THRESHOLD_M = 5   # HAB difference threshold for close spacing (meters)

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
    'REPEAT_SPACING_PX': REPEAT_SPACING_PX,
    'CLAMP_OFFSET_PX': CLAMP_OFFSET_PX,
    'INSTRUMENT_SPACING_PX': INSTRUMENT_SPACING_PX,
    'INSTRUMENT_CLOSE_SPACING_PX': INSTRUMENT_CLOSE_SPACING_PX,
    'INSTRUMENT_CLOSE_THRESHOLD_M': INSTRUMENT_CLOSE_THRESHOLD_M,
    'PAGE_WIDTH': PAGE_WIDTH,
    'PAGE_HEIGHT': PAGE_HEIGHT,
    'IMAGE_DPI': IMAGE_DPI,
    'MARGIN_TOP': MARGIN_TOP,
    'Y_LIMIT_TOP': Y_LIMIT_TOP,
    'Y_LIMIT_BOTTOM': Y_LIMIT_BOTTOM,
    'HARDWARE_MODE': True
}


def calculate_cumulative_heights(elements):
    """Calculate cumulative height from anchor upwards using element lengths"""
    # Reverse elements to start from anchor (highest position number) and work up
    reversed_elements = list(reversed(elements))
    
    # Start at 0 for anchor (last element in normal order)
    cumulative_height = 0.0
    
    # Calculate heights from anchor upwards
    for element in reversed_elements:
        # Store cumulative height rounded to nearest centimeter
        height_cm = round(cumulative_height, 2)
        element['cumulative_height'] = cumulative_height  # For diagram display
        element['calc_hab'] = height_cm  # Store in element for YAML tracking
        
        # Add this element's length for next element
        length = float(element.get('length', 0))
        cumulative_height += length
    
    return elements  # Return in original order


def associate_instruments_with_ropes(inline_elements, clamp_elements):
    """Associate clamp instruments with rope elements based on HAB values"""
    # Find rope elements and their HAB ranges
    rope_elements = []
    for element in inline_elements:
        if element.get('hardware_type') == 'rope':
            rope_start_hab = element.get('calc_hab', 0)
            rope_length = float(element.get('length', 0))
            rope_end_hab = rope_start_hab + rope_length
            
            rope_elements.append({
                'element': element,
                'start_hab': rope_start_hab,
                'end_hab': rope_end_hab,
                'instruments': []
            })
    
    # Associate instruments with ropes
    for instrument in clamp_elements:
        instrument_hab = instrument.get('hab', 0)
        # Convert depth to HAB if needed
        if 'depth' in instrument and instrument_hab == 0:
            waterdepth = 700  # From config
            instrument_hab = waterdepth + instrument['depth']
            instrument['hab'] = instrument_hab
        
        # Find which rope this instrument belongs to
        for rope_info in rope_elements:
            if rope_info['start_hab'] <= instrument_hab <= rope_info['end_hab']:
                rope_info['instruments'].append(instrument)
                break
    
    # Sort instruments within each rope by HAB
    for rope_info in rope_elements:
        rope_info['instruments'].sort(key=lambda x: x.get('hab', 0))
    
    return rope_elements


def process_hardware_config(config):
    """Process hardware config file - inline elements with associated clamp instruments"""
    inline_elements = config.get('inline', [])
    clamp_elements = config.get('clamp', [])
    
    # Mark element types for different processing
    for element in inline_elements:
        element['element_type'] = 'inline'
        element['position_int'] = int(element.get('position', 0))
    
    for element in clamp_elements:
        element['element_type'] = 'clamp'
        element['position_int'] = int(element.get('position', 0))
    
    # Sort by position
    inline_elements.sort(key=lambda x: x['position_int'])
    
    # Calculate cumulative heights from anchor upwards
    inline_elements = calculate_cumulative_heights(inline_elements)
    
    # Associate instruments with ropes
    rope_associations = associate_instruments_with_ropes(inline_elements, clamp_elements)
    
    # Store rope associations for later use
    for element in inline_elements:
        element['rope_associations'] = rope_associations
    
    return inline_elements


def update_yaml_with_calc_hab(config_path, elements):
    """Update the original YAML file with calculated calc_hab values"""
    # Load the original config to preserve structure and comments
    with open(config_path, 'r') as f:
        original_lines = f.readlines()
    
    # Create a lookup of position to calc_hab
    calc_hab_lookup = {}
    for element in elements:
        position = element.get('position', '')
        calc_hab = element.get('calc_hab', 0)
        calc_hab_lookup[position] = calc_hab
    
    # Process each line and add calc_hab where appropriate
    new_lines = []
    in_inline_section = False
    current_position = None
    
    for line in original_lines:
        stripped = line.strip()
        
        # Track if we're in inline section
        if stripped == 'inline:':
            in_inline_section = True
            new_lines.append(line)
            continue
        elif stripped.startswith('clamp:') or (stripped and not line.startswith(' ') and not line.startswith('-')):
            in_inline_section = False
            new_lines.append(line)
            continue
        
        # If we're in inline section, look for position lines
        if in_inline_section and stripped.startswith('position:'):
            # Extract position value
            position_parts = stripped.split("'")
            if len(position_parts) >= 2:
                current_position = position_parts[1]
            new_lines.append(line)
            continue
        
        # Add calc_hab after length line for current position
        if (in_inline_section and current_position and 
            stripped.startswith('length:') and 
            current_position in calc_hab_lookup):
            
            new_lines.append(line)
            # Add calc_hab line with same indentation as length
            indent = line[:len(line) - len(line.lstrip())]
            calc_hab_value = calc_hab_lookup[current_position]
            new_lines.append(f"{indent}calc_hab: {calc_hab_value}\n")
            current_position = None  # Reset so we don't add multiple times
            continue
        
        new_lines.append(line)
    
    # Write the updated file
    with open(config_path, 'w') as f:
        f.writelines(new_lines)
    
    print(f"Updated {config_path} with calc_hab values")


def calculate_hardware_layout(elements, image_metadata):
    """Calculate layout positions for hardware elements"""
    expanded_elements = expand_repeats_hardware(elements)
    sorted_elements = sort_elements_by_position(expanded_elements)
    
    # Use hardware-specific layout calculation
    positions = calculate_layout_positions_hardware(sorted_elements, image_metadata, CONFIG)
    
    # Convert to the format expected by the rest of the system
    center_x = PAGE_WIDTH / 2
    layout = {
        'elements': [],
        'center_x': center_x
    }
    
    for pos in positions:
        # All elements are inline hardware, center them
        layout['elements'].append({
            'element': pos['element'],
            'x': center_x,
            'y': pos['y'],
            'height_inches': pos['height_inches']
        })
    
    return layout


def generate_hardware_diagram(config_path, output_path=None, dpi=300, use_depth=False):
    """Generate hardware mooring diagram from configuration file"""
    # Load data
    config = load_mooring_config(config_path)
    image_metadata = load_image_metadata()
    
    # Process hardware configuration
    elements = process_hardware_config(config)
    
    if not elements:
        print("No inline or clamp elements found in configuration")
        return None
    
    # Update the YAML file with calculated calc_hab values
    update_yaml_with_calc_hab(config_path, elements)
    
    # Setup output directory
    if output_path is None:
        os.makedirs('diagrams', exist_ok=True)
        output_dir = 'diagrams'
    else:
        output_dir = os.path.dirname(output_path) or 'diagrams'
        os.makedirs(output_dir, exist_ok=True)
    
    # Add use_depth flag to CONFIG for this run
    current_config = CONFIG.copy()
    current_config['USE_DEPTH'] = use_depth
    current_config['WATERDEPTH'] = config.get('waterdepth', 0)
    
    # Calculate layout for all elements
    layout = calculate_hardware_layout(elements, image_metadata)
    
    # Split into pages if needed
    total_elements = len(layout['elements'])
    print(f"Processing {total_elements} hardware elements")
    pages = split_elements_into_pages(layout['elements'], image_metadata, current_config)
    
    # Generate pages
    output_paths = []
    mooring_name = config.get('name', 'hardware_mooring')
    
    # Generate individual PNG pages
    for i, page_data in enumerate(pages):
        page_num = i + 1
        
        # Pass updated CONFIG to generate_single_page
        page_path = generate_single_page(
            page_data, 
            {**config, **current_config}, 
            image_metadata, 
            page_num, 
            len(pages), 
            output_dir, 
            dpi
        )
        output_paths.append(page_path)
    
    # Combine individual PDFs into a multi-page PDF if there are multiple pages
    if len(pages) > 1:
        combined_pdf_path = f"{output_dir}/{mooring_name}_hardware.pdf"
        try:
            # Try different PDF library imports
            try:
                from pypdf import PdfWriter, PdfReader
            except ImportError:
                from PyPDF2 import PdfWriter, PdfReader
            
            writer = PdfWriter()
            
            # Add each page PDF to the combined PDF
            for output_path in output_paths:
                pdf_path = output_path.replace('.png', '.pdf')
                if os.path.exists(pdf_path):
                    with open(pdf_path, 'rb') as pdf_file:
                        reader = PdfReader(pdf_file)
                        for page in reader.pages:
                            writer.add_page(page)
            
            # Save the combined PDF
            with open(combined_pdf_path, 'wb') as output_file:
                writer.write(output_file)
            
            print(f"Multi-page hardware PDF saved to: {combined_pdf_path}")
            
            # Delete individual page PDFs after successful combination
            for output_path in output_paths:
                pdf_path = output_path.replace('.png', '.pdf')
                if os.path.exists(pdf_path):
                    os.remove(pdf_path)
                    print(f"Cleaned up: {pdf_path}")
            
        except ImportError as e:
            print(f"Warning: PDF library not available ({e})")
            print("Individual page PDFs are available instead.")
    
    if len(output_paths) == 1:
        print(f"Hardware mooring diagram saved to: {output_paths[0]}")
        return output_paths[0]
    else:
        print(f"Hardware mooring diagram saved as {len(output_paths)} pages")
        return output_paths


def main():
    """Command line interface"""
    parser = argparse.ArgumentParser(description='Generate hardware mooring diagrams')
    parser.add_argument('config_file', help='Path to hardware mooring YAML configuration file')
    parser.add_argument('-o', '--output', help='Output file path')
    parser.add_argument('--dpi', type=int, default=300,
                       help='Output resolution in DPI (default: 300)')
    parser.add_argument('--use-depth', action='store_true',
                       help='Display instrument depths instead of HAB values')
    
    args = parser.parse_args()
    
    # Generate hardware diagram
    generate_hardware_diagram(args.config_file, args.output, args.dpi, args.use_depth)


if __name__ == '__main__':
    main()