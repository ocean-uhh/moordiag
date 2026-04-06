#!/usr/bin/env python3
"""
Mooring Diagram Generator

Generates oceanographic mooring diagrams from YAML configuration files.
"""

import argparse
import os
import sys
import yaml

import matplotlib.pyplot as plt
from matplotlib.offsetbox import AnnotationBbox, OffsetImage
from PIL import Image


# === EDITABLE PARAMETERS ===
SCALE_FACTOR = 0.006    # Increased by 20% (0.005 * 1.2)
SPACING_PX = 150        # Spacing between images in pixels
CLOSE_SPACING_PX = 10   # Reduced spacing for elements within 5m
REPEAT_SPACING_PX = -20   # Very small spacing for repeat elements (1/3 of close spacing)
CLOSE_THRESHOLD_M = 5   # Threshold in meters for close spacing
# ===========================

# Constants
PAGE_WIDTH = 8.27    # A4 width in inches
PAGE_HEIGHT = 11.69  # A4 height in inches
IMAGE_DPI = 3.0      # Much lower DPI to account for matplotlib scaling
MARGIN_TOP = 2.0     # Top margin in inches


def load_image_metadata():
    """Load image dimensions from config/images.yaml"""
    try:
        with open('config/images.yaml', 'r') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print("Error: config/images.yaml not found")
        sys.exit(1)


def load_mooring_config(config_path):
    """Load mooring configuration from YAML file"""
    try:
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print(f"Error: Configuration file {config_path} not found")
        sys.exit(1)


def sort_elements_by_depth(elements):
    """Sort elements by depth (deep to shallow for top-to-bottom display)"""
    return sorted(elements, key=lambda x: x['depth'], reverse=True)


def expand_repeats(elements):
    """Expand elements that have 'repeat' field into multiple elements"""
    expanded = []
    for orig_index, element in enumerate(elements):
        repeat_count = element.get('repeat', 1)
        for i in range(repeat_count):
            expanded_element = element.copy()
            if repeat_count > 1:
                # Keep original label without numbering
                expanded_element['is_repeat'] = True
                expanded_element['repeat_index'] = i
                expanded_element['original_element_id'] = orig_index  # Track original element
            else:
                expanded_element['original_element_id'] = orig_index
            expanded.append(expanded_element)
    return expanded

def calculate_layout(elements, image_metadata):
    """Calculate layout positions for elements - build from bottom up"""
    # First expand any elements with repeats
    expanded_elements = expand_repeats(elements)
    sorted_elements = sort_elements_by_depth(expanded_elements)
    
    center_x = PAGE_WIDTH / 2
    layout = {
        'elements': [],
        'center_x': center_x
    }
    
    # Start from bottom
    current_y_inches = 0.0
    
    # Process elements in reverse order (deepest first, at bottom)
    for i, element in enumerate(reversed(sorted_elements)):
        img_file = element['image']
        if img_file in image_metadata:
            height_px = image_metadata[img_file]['height']
            height_inches = (height_px * SCALE_FACTOR) / IMAGE_DPI
            
            if i == 0:
                # First (bottom) image: position center so bottom edge is at y=0
                element_y = height_inches/2
            else:
                # Determine spacing based on depth difference and repeats
                prev_element = list(reversed(sorted_elements))[i-1]
                prev_height_px = image_metadata[prev_element['image']]['height']
                prev_height_inches = (prev_height_px * SCALE_FACTOR) / IMAGE_DPI
                
                # Determine spacing: repeat elements get smallest spacing, 
                # close elements get medium spacing, others get normal spacing
                depth_diff = abs(element['depth'] - prev_element['depth'])
                
                # Check if these are from the same original element (same repeat group)
                current_orig_id = element.get('original_element_id')
                prev_orig_id = prev_element.get('original_element_id')
                same_repeat_group = (current_orig_id is not None and 
                                   current_orig_id == prev_orig_id)
                
                if same_repeat_group:
                    spacing_px = REPEAT_SPACING_PX  # Smallest spacing for same repeat group
                    print(f"  → Using REPEAT spacing: {spacing_px}px (same group)")
                elif depth_diff <= CLOSE_THRESHOLD_M:
                    spacing_px = CLOSE_SPACING_PX   # Medium spacing for close elements
                    print(f"  → Using CLOSE spacing: {spacing_px}px (depth diff: {depth_diff}m)")
                else:
                    spacing_px = SPACING_PX         # Normal spacing
                    print(f"  → Using NORMAL spacing: {spacing_px}px")
                
                spacing_inches = (spacing_px * SCALE_FACTOR) / IMAGE_DPI
                move_distance = height_inches/2 + spacing_inches + prev_height_inches/2
                element_y = current_y_inches + move_distance
            
            layout['elements'].append({
                'element': element,
                'x': center_x,
                'y': element_y,
                'height_inches': height_inches
            })
            
            print(f"{element['label']}: height={height_inches:.2f}\", center_Y={element_y:.2f}")
            print(f"  → bottom_edge={element_y - height_inches/2:.2f}, top_edge={element_y + height_inches/2:.2f}")
            print(f"  → matplotlib will place center at ({center_x:.2f}, {element_y:.2f})")
            
            # Update position for next iteration (top of current image)
            current_y_inches = element_y + height_inches/2
    
    # Sort the layout elements back to the original order for display
    layout['elements'] = sorted(layout['elements'], key=lambda x: x['element']['depth'], reverse=True)
    
    return layout


def draw_mooring_line(ax, layout):
    """Draw the continuous mooring line behind all images"""
    if not layout['elements']:
        return
    
    # Find the vertical extent of all images
    top_y = max(item['y'] + item['height_inches']/2 for item in layout['elements'])
    bottom_y = min(item['y'] - item['height_inches']/2 for item in layout['elements'])
    
    center_x = layout['center_x']
    
    # Draw thin black line with 2pt width, behind images (zorder=0)
    ax.plot([center_x, center_x], [bottom_y, top_y], 
            'k-', linewidth=.5, zorder=0)


def add_element_labels(ax, layout):
    """Add element labels to the right of each image or repeat group"""
    # Group elements by their original element ID to handle repeats
    element_groups = {}
    for item in layout['elements']:
        element = item['element']
        orig_id = element.get('original_element_id', 'single')
        if orig_id not in element_groups:
            element_groups[orig_id] = []
        element_groups[orig_id].append(item)
    
    # Add element labels for each group
    for group_items in element_groups.values():
        if len(group_items) == 1:
            # Single element - label at its center
            item = group_items[0]
            label_text = item['element']['label']
            label_x = item['x'] + 0.5  # 0.5 inches to the right
            label_y = item['y']
        else:
            # Repeat group - label at middle of the group
            min_y = min(item['y'] - item['height_inches']/2 for item in group_items)
            max_y = max(item['y'] + item['height_inches']/2 for item in group_items)
            middle_y = (min_y + max_y) / 2
            
            label_text = group_items[0]['element']['label']
            label_x = group_items[0]['x'] + 0.5  # 0.5 inches to the right
            label_y = middle_y
        
        # Add text label
        ax.text(label_x, label_y, label_text, 
                horizontalalignment='left', verticalalignment='center',
                fontsize=10, color='black')

def add_depth_labels(ax, layout):
    """Add depth labels to the left of each image or repeat group"""
    # Group elements by their original element ID to handle repeats
    element_groups = {}
    for item in layout['elements']:
        element = item['element']
        orig_id = element.get('original_element_id', 'single')
        if orig_id not in element_groups:
            element_groups[orig_id] = []
        element_groups[orig_id].append(item)
    
    # Add depth labels for each group
    for group_items in element_groups.values():
        if len(group_items) == 1:
            # Single element - label at its center
            item = group_items[0]
            depth_text = f"{abs(item['element']['depth'])} m"
            label_x = item['x'] - 0.5  # 0.5 inches to the left
            label_y = item['y']
        else:
            # Repeat group - label at middle of the group
            min_y = min(item['y'] - item['height_inches']/2 for item in group_items)
            max_y = max(item['y'] + item['height_inches']/2 for item in group_items)
            middle_y = (min_y + max_y) / 2
            
            depth_text = f"{abs(group_items[0]['element']['depth'])} m"
            label_x = group_items[0]['x'] - 0.5  # 0.5 inches to the left
            label_y = middle_y
        
        # Add text label
        ax.text(label_x, label_y, depth_text, 
                horizontalalignment='right', verticalalignment='center',
                fontsize=10, color='black')

def add_metadata_box(ax, config):
    """Add metadata box across bottom of page with title section and table"""
    # Extract metadata from config
    mooring_name = config.get('name', 'Unknown')
    ship = config.get('ship', 'Unknown')
    cruise = config.get('cruise', 'Unknown') 
    latitude = config.get('latitude', 'N/A')
    longitude = config.get('longitude', 'N/A')
    water_depth = config.get('waterdepth', 'N/A')
    deployment_time = config.get('deployment_time', 'N/A')
    
    # Extract date from deployment_time (YYYY-MM-DD format)
    date_str = 'N/A'
    if deployment_time != 'N/A':
        try:
            date_str = deployment_time.split('T')[0]  # Get date part before 'T'
        except:
            date_str = deployment_time
    
    # Debug output
    print(f"DEBUG - Config values:")
    print(f"  ship: '{ship}'")
    print(f"  cruise: '{cruise}'")
    print(f"  latitude: '{latitude}'")
    print(f"  longitude: '{longitude}'")
    print(f"  water_depth: '{water_depth}'")
    print(f"  date_str: '{date_str}'")
    
    # Get axis limits
    xlims = ax.get_xlim()
    ylims = ax.get_ylim()
    
    # Box spans most of page width in negative space below mooring
    box_left = xlims[0] + 0.3
    box_right = xlims[1] - 0.3
    box_width = box_right - box_left
    box_bottom = -0.9  # In negative space
    box_top = -0.1     # Just below y=0
    
    # Add background box
    from matplotlib.patches import Rectangle
    rect = Rectangle((box_left, box_bottom), box_width, box_top - box_bottom, 
                     facecolor='white', edgecolor='black', linewidth=2, zorder=10)
    ax.add_patch(rect)
    
    # Left 2/5 - Title section
    title_section_width = box_width * 0.4
    title_x = box_left + 0.2
    title_y = box_top - 0.2
    
    # Add bold title
    ax.text(title_x, title_y, mooring_name, 
            fontsize=12, fontweight='bold', color='black',
            verticalalignment='top', zorder=20)
    
    # Add subtitle
    ax.text(title_x, title_y - 0.2, "University of Hamburg",
            fontsize=9, color='black',
            verticalalignment='top', zorder=20)
    
    # Right 3/5 - Table (2 columns, 3 rows)
    table_left = box_left + title_section_width + 0.2
    table_top = box_top - 0.1
    col_width = (box_width * 0.6 - 0.4) / 2  # Divide right section into 2 columns
    row_height = 0.25  # Smaller spacing between rows
    
    # Table data: 3 rows, 2 columns
    table_data = [
        [f"Ship: FS {ship}", f"Cruise: {cruise.upper()}"],
        [f"Date: {date_str}", f"Lat: {latitude}"],
        [f"Depth: {water_depth}m", f"Long: {longitude}"]
    ]
    
    # Draw table
    for i, row in enumerate(table_data):
        y_pos = table_top - i * row_height
        # Left column
        ax.text(table_left, y_pos, row[0], 
                fontsize=10, color='black', verticalalignment='top', zorder=20)
        # Right column  
        ax.text(table_left + col_width, y_pos, row[1], 
                fontsize=10, color='black', verticalalignment='top', zorder=20)
        
        # Debug: print what we're trying to display
        print(f"Row {i}: '{row[0]}' | '{row[1]}' at y={y_pos:.2f}")
    
    # Add table grid lines
    table_right = table_left + col_width * 2
    
    # Vertical lines (full box height)
    xoff=-.1
    box_right = box_left + box_width
    # Line to separate columns
    ax.plot([table_left + col_width + xoff, table_left + col_width + xoff], 
            [box_top, box_bottom], 
            'k-', linewidth=0.5, zorder=15)
    # Line at left edge of table
    ax.plot([table_left + xoff, table_left + xoff], 
            [box_top, box_bottom], 
            'k-', linewidth=0.5, zorder=15)
    
    # Horizontal lines to separate rows (extend to box edge)
    yoff=.05
    for i in range(1, len(table_data)):
        y_line = table_top - i * row_height
        ax.plot([table_left + xoff, box_right], [y_line + yoff, y_line + yoff], 
                'k-', linewidth=0.5, zorder=15)

def place_images(ax, layout, image_metadata):
    """Place PNG images at calculated positions using imshow with exact extent"""
    for item in layout['elements']:
        element = item['element']
        img_path = f"elements/{element['image']}"
        
        if os.path.exists(img_path):
            # Load and display image
            img = Image.open(img_path)
            
            # Get original dimensions from metadata to maintain aspect ratio
            img_file = element['image']
            if img_file in image_metadata:
                original_width = image_metadata[img_file]['width']
                original_height = image_metadata[img_file]['height']
                aspect_ratio = original_width / original_height
                
                # Calculate image bounds based on center position and desired height
                center_x = item['x']
                center_y = item['y'] 
                height_inches = item['height_inches']
                width_inches = height_inches * aspect_ratio
                
                # Calculate exact bounds: [left, right, bottom, top]
                left = center_x - width_inches/2
                right = center_x + width_inches/2
                bottom = center_y - height_inches/2
                top = center_y + height_inches/2
                
                print(f"{element['label']}: extent=[{left:.2f}, {right:.2f}, {bottom:.2f}, {top:.2f}]")
                
                # Use imshow with exact extent for precise positioning
                ax.imshow(img, extent=[left, right, bottom, top], aspect='auto', zorder=1)
            else:
                print(f"Warning: No metadata found for {img_file}")
        else:
            print(f"Warning: Image {img_path} not found")


def generate_diagram(config_path, output_path=None, dpi=300):
    """Generate a mooring diagram from configuration file"""
    # Load data
    config = load_mooring_config(config_path)
    image_metadata = load_image_metadata()
    
    # Generate output path if not provided
    if output_path is None:
        os.makedirs('diagrams', exist_ok=True)
        mooring_name = config.get('name', 'mooring')
        output_path = f"diagrams/{mooring_name}_diagram.png"
    
    # Calculate layout
    layout = calculate_layout(config['elements'], image_metadata)
    
    # Create figure
    fig, ax = plt.subplots(figsize=(PAGE_WIDTH, PAGE_HEIGHT))
    fig.patch.set_facecolor('white')
    ax.set_facecolor('white')
    
    # Set up axes - centered view with negative space for table
    ax.set_xlim(0, PAGE_WIDTH)
    ax.set_ylim(-1, 8)  # Negative space for table below mooring
    #ax.axis('off')  # Commented out to show axes for debugging
    
    # Add overall figure title
    mooring_name = config.get('name', 'Unknown')
    ax.set_title(f'{mooring_name} as planned', fontsize=16, fontweight='bold', pad=20)
    
    # Draw thin black mooring line behind images
    draw_mooring_line(ax, layout)
    
    # Place images
    place_images(ax, layout, image_metadata)
    
    # Add depth labels (left side)
    add_depth_labels(ax, layout)
    
    # Add element labels (right side)  
    add_element_labels(ax, layout)
    
    # Add metadata box (bottom right)
    add_metadata_box(ax, config)
    
    # Save diagram
    plt.savefig(output_path, dpi=dpi, bbox_inches='tight', 
               facecolor='white', edgecolor='none')
    plt.close()
    
    print(f"Mooring diagram saved to: {output_path}")
    return output_path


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