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
SPACING_PX = 300        # Spacing between images in pixels
CLOSE_SPACING_PX = 50   # Reduced spacing for elements within 5m
REPEAT_SPACING_PX = 5   # Very small spacing for repeat elements (1/3 of close spacing)
CLOSE_THRESHOLD_M = 5   # Threshold in meters for close spacing
# ===========================

# Constants
PAGE_WIDTH = 8.27    # A4 width in inches
PAGE_HEIGHT = 11.69  # A4 height in inches
IMAGE_DPI = 3.0      # Much lower DPI to account for matplotlib scaling
MARGIN_TOP = 2.0     # Top margin in inches
Y_LIMIT_TOP = 10.5     # Upper y-axis limit
Y_LIMIT_BOTTOM = -1  # Lower y-axis limit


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


def draw_mooring_line(ax, layout, is_anchor_column=False):
    """Draw the continuous mooring line behind all images with appropriate extensions"""
    if not layout['elements']:
        return
    
    # Find the vertical extent of all images
    top_y = max(item['y'] + item['height_inches']/2 for item in layout['elements'])
    bottom_y = min(item['y'] - item['height_inches']/2 for item in layout['elements'])
    
    center_x = layout['center_x']
    
    # Extension distance
    extension = 0.3
    extended_top = top_y + extension
    
    if is_anchor_column:
        # Right column (anchor): extend above but stop at anchor bottom
        ax.plot([center_x, center_x], [bottom_y, extended_top], 
                'k-', linewidth=.5, zorder=0)
    else:
        # Left column (continued): extend both above and below
        extended_bottom = bottom_y - extension
        ax.plot([center_x, center_x], [extended_bottom, extended_top], 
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
            element = item['element']
            label_text = element['label']
            
            # Add serial number line if serial is not 'n/a'
            serial = element.get('serial', 'n/a')
            if serial and serial.lower() != 'n/a':
                label_text += "  _______"
            
            label_x = item['x'] + 0.5  # 0.5 inches to the right
            label_y = item['y']
        else:
            # Repeat group - label at middle of the group
            min_y = min(item['y'] - item['height_inches']/2 for item in group_items)
            max_y = max(item['y'] + item['height_inches']/2 for item in group_items)
            middle_y = (min_y + max_y) / 2
            
            element = group_items[0]['element']
            label_text = element['label']
            
            # Add serial number line if serial is not 'n/a'
            serial = element.get('serial', 'n/a')
            if serial and serial.lower() != 'n/a':
                label_text += "  _______"
            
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
    ax.text(title_x, title_y, mooring_name.replace('_', '-'), 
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

def calculate_group_height(group, image_metadata):
    """Calculate the total height needed for a group of elements including spacing"""
    if not group:
        return 0
    
    total_height = 0
    
    for i, item in enumerate(group):
        element = item['element']
        img_file = element['image']
        
        if img_file in image_metadata:
            height_px = image_metadata[img_file]['height']
            height_inches = (height_px * SCALE_FACTOR) / IMAGE_DPI
            total_height += height_inches
            
            # Add spacing between elements (except for first element)
            if i > 0:
                prev_element = group[i-1]['element']
                depth_diff = abs(element['depth'] - prev_element['depth'])
                
                # Determine spacing based on depth difference and repeats
                current_orig_id = element.get('original_element_id')
                prev_orig_id = prev_element.get('original_element_id')
                same_repeat_group = (current_orig_id is not None and current_orig_id == prev_orig_id)
                
                if same_repeat_group:
                    spacing_px = REPEAT_SPACING_PX
                elif depth_diff <= CLOSE_THRESHOLD_M:
                    spacing_px = CLOSE_SPACING_PX
                else:
                    spacing_px = SPACING_PX
                
                spacing_inches = (spacing_px * SCALE_FACTOR) / IMAGE_DPI
                total_height += spacing_inches
                print(f"      Spacing between {prev_element['label']} and {element['label']}: {spacing_px}px = {spacing_inches:.3f}\"")
    
    # Also add spacing between groups (when this function is called for individual elements from different groups)
    if len(group) == 1:
        # Add normal spacing for single elements (will be between groups)
        spacing_inches = (SPACING_PX * SCALE_FACTOR) / IMAGE_DPI
        total_height += spacing_inches
        print(f"      Inter-group spacing for {group[0]['element']['label']}: {SPACING_PX}px = {spacing_inches:.3f}\"")
    
    return total_height


def split_elements_into_pages(layout_elements, image_metadata):
    """Split elements into multiple pages based on actual height calculations"""
    # Sort elements by depth (deepest first - anchor at bottom)
    sorted_elements = sorted(layout_elements, key=lambda x: x['element']['depth'])
    
    # Group elements by their original element ID to keep repeat groups together
    element_groups = []
    current_group = []
    prev_orig_id = None
    
    for item in sorted_elements:
        orig_id = item['element'].get('original_element_id')
        
        if prev_orig_id is not None and orig_id != prev_orig_id:
            # Start new group
            element_groups.append(current_group)
            current_group = [item]
        else:
            current_group.append(item)
        
        prev_orig_id = orig_id
    
    # Add the last group
    if current_group:
        element_groups.append(current_group)
    
    print(f"Found {len(element_groups)} element groups")
    for i, group in enumerate(element_groups):
        height = calculate_group_height(group, image_metadata)
        if len(group) > 1:
            print(f"  Group {i+1}: {len(group)} x {group[0]['element']['label']} (repeat group) - {height:.2f}\"")
        else:
            print(f"  Group {i+1}: {group[0]['element']['label']} - {height:.2f}\"")
    
    # Available height per column (leaving space for extensions and margins)
    COLUMN_HEIGHT_LIMIT = Y_LIMIT_TOP - Y_LIMIT_BOTTOM - 1.0  # Leave 1" margin
    print(f"Column height limit: {COLUMN_HEIGHT_LIMIT:.2f}\"")
    
    pages = []
    remaining_groups = element_groups.copy()
    
    while remaining_groups:
        right_column_groups = []
        left_column_groups = []
        right_height = 0
        left_height = 0
        
        # Fill right column first (deepest elements)
        print(f"  Filling right column (limit: {COLUMN_HEIGHT_LIMIT:.2f}\")")
        for group in remaining_groups[:]:
            group_height = calculate_group_height(group, image_metadata)
            print(f"    Trying group '{group[0]['element']['label']}': {group_height:.2f}\" (current total: {right_height:.2f}\")")
            if right_height + group_height <= COLUMN_HEIGHT_LIMIT:
                right_column_groups.append(group)
                right_height += group_height
                remaining_groups.remove(group)
                print(f"      Added! New total: {right_height:.2f}\"")
            else:
                print(f"      Won't fit! Would be {right_height + group_height:.2f}\"")
                break
        
        # Fill left column with remaining groups
        print(f"  Filling left column (limit: {COLUMN_HEIGHT_LIMIT:.2f}\")")
        for group in remaining_groups[:]:
            group_height = calculate_group_height(group, image_metadata)
            print(f"    Trying group '{group[0]['element']['label']}': {group_height:.2f}\" (current total: {left_height:.2f}\")")
            if left_height + group_height <= COLUMN_HEIGHT_LIMIT:
                left_column_groups.append(group)
                left_height += group_height
                remaining_groups.remove(group)
                print(f"      Added! New total: {left_height:.2f}\"")
            else:
                print(f"      Won't fit! Would be {left_height + group_height:.2f}\"")
                break
        
        # If no groups fit in either column, force the first group to avoid infinite loop
        if not right_column_groups and not left_column_groups and remaining_groups:
            group = remaining_groups.pop(0)
            group_height = calculate_group_height(group, image_metadata)
            print(f"Warning: Group '{group[0]['element']['label']}' ({group_height:.2f}\") exceeds column height limit")
            right_column_groups = [group]
        
        # Flatten groups into elements
        right_elements = [item for group in right_column_groups for item in group]
        left_elements = [item for group in left_column_groups for item in group]
        
        # Reverse left elements so they display shallow to deep (top to bottom)
        left_elements.reverse()
        
        pages.append({
            'left': left_elements,
            'right': right_elements,
            'has_anchor': len(remaining_groups) == 0  # Last page has the anchor
        })
        
        print(f"Page {len(pages)}: Right column {right_height:.2f}\", Left column {left_height:.2f}\"")
    
    print(f"Split into {len(pages)} pages")
    for i, page in enumerate(pages):
        print(f"Page {i+1}: {len(page['left'])} left, {len(page['right'])} right, anchor: {page['has_anchor']}")
    
    return pages


def calculate_subplot_layout(elements, image_metadata, direction, center_x=PAGE_WIDTH/2, anchor_bottom_y=None):
    """Calculate layout for a subplot in either top_down or bottom_up direction"""
    if not elements:
        return {'elements': [], 'center_x': center_x}
    
    layout = {
        'elements': [],
        'center_x': center_x  # Use provided x-center
    }
    
    if direction == 'top_down':
        # Start from surface (y=10) and go down - shallow to deep
        # Sort by depth: shallowest (smallest negative numbers) first
        sorted_elements = sorted(elements, key=lambda x: x['element']['depth'], reverse=True)
        current_y_inches = Y_LIMIT_TOP
        
        for i, item in enumerate(sorted_elements):
            element = item['element']
            height_inches = item['height_inches']
            
            if i == 0:
                # First (shallowest) element: position so top edge is at upper limit
                element_y = current_y_inches - height_inches/2
            else:
                # Calculate proper spacing like in main layout
                prev_item = sorted_elements[i-1]
                prev_element = prev_item['element']
                
                # Determine spacing based on depth difference and repeats
                depth_diff = abs(element['depth'] - prev_element['depth'])
                
                current_orig_id = element.get('original_element_id')
                prev_orig_id = prev_element.get('original_element_id')
                same_repeat_group = (current_orig_id is not None and current_orig_id == prev_orig_id)
                
                if same_repeat_group:
                    spacing_px = REPEAT_SPACING_PX
                elif depth_diff <= CLOSE_THRESHOLD_M:
                    spacing_px = CLOSE_SPACING_PX
                else:
                    spacing_px = SPACING_PX
                
                spacing_inches = (spacing_px * SCALE_FACTOR) / IMAGE_DPI
                element_y = current_y_inches - height_inches/2 - spacing_inches
            
            layout['elements'].append({
                'element': element,
                'x': layout['center_x'],
                'y': element_y,
                'height_inches': height_inches
            })
            
            # Update position for next iteration (move down)
            current_y_inches = element_y - height_inches/2
            
        # If anchor_bottom_y is provided and we haven't reached it, extend the layout
        if anchor_bottom_y is not None and len(sorted_elements) > 0:
            last_item = layout['elements'][-1]
            last_bottom = last_item['y'] - last_item['height_inches']/2
            if last_bottom > anchor_bottom_y:
                # Extend the deepest element down to match anchor bottom
                adjustment = last_bottom - anchor_bottom_y
                for item in layout['elements']:
                    item['y'] -= adjustment
            
    else:  # bottom_up
        # Start from bottom (y=0) and build up - deep to shallow (anchor column)
        # Sort by depth: deepest (largest negative numbers) first
        sorted_elements = sorted(elements, key=lambda x: x['element']['depth'])
        current_y_inches = 0  # Start at y=0 for anchor
        
        for i, item in enumerate(sorted_elements):
            element = item['element']
            height_inches = item['height_inches']
            
            if i == 0:
                # First (deepest/anchor) element: position so bottom edge is at y=0
                element_y = height_inches/2
            else:
                # Calculate proper spacing like in main layout
                prev_item = sorted_elements[i-1]
                prev_element = prev_item['element']
                
                # Determine spacing based on depth difference and repeats
                depth_diff = abs(element['depth'] - prev_element['depth'])
                
                current_orig_id = element.get('original_element_id')
                prev_orig_id = prev_element.get('original_element_id')
                same_repeat_group = (current_orig_id is not None and current_orig_id == prev_orig_id)
                
                if same_repeat_group:
                    spacing_px = REPEAT_SPACING_PX
                elif depth_diff <= CLOSE_THRESHOLD_M:
                    spacing_px = CLOSE_SPACING_PX
                else:
                    spacing_px = SPACING_PX
                
                spacing_inches = (spacing_px * SCALE_FACTOR) / IMAGE_DPI
                element_y = current_y_inches + height_inches/2 + spacing_inches
            
            layout['elements'].append({
                'element': element,
                'x': layout['center_x'],
                'y': element_y,
                'height_inches': height_inches
            })
            
            # Update position for next iteration (move up)
            current_y_inches = element_y + height_inches/2
    
    return layout


def setup_subplot(ax, layout, config, subplot_type, image_metadata):
    """Setup a single subplot with its content"""
    ax.set_facecolor('white')
    ax.set_xlim(0, PAGE_WIDTH)  # Use full page width for each subplot
    ax.set_ylim(Y_LIMIT_BOTTOM, Y_LIMIT_TOP)
    ax.axis('off')
    
    # Add subplot title only for left panel
    mooring_name = config.get('name', 'Unknown')
    if subplot_type == 'left':
        ax.set_title(f'{mooring_name.replace("_", "-")} - as planned', fontsize=12, fontweight='bold')
    
    if layout['elements']:
        # Draw mooring line
        draw_mooring_line(ax, layout, is_anchor_column=(subplot_type == 'right'))
        
        # Place images
        place_images(ax, layout, image_metadata)
        
        # Add labels
        add_depth_labels(ax, layout)
        add_element_labels(ax, layout)
        
        # Add continuation indicators
        add_continuation_indicator(ax, layout, subplot_type)


def add_continuation_indicator(ax, layout, subplot_type):
    """Add dashed line and 'continued...' label to indicate mooring continues"""
    center_x = layout['center_x']
    
    if subplot_type == 'left' and layout['elements']:
        # Add indicator just below the lowest element in left column
        lowest_element = min(layout['elements'], key=lambda x: x['y'] - x['height_inches']/2)
        lowest_bottom = lowest_element['y'] - lowest_element['height_inches']/2
        y_pos = lowest_bottom - 0.3  # Just below the lowest element
        
        ax.plot([center_x - 0.3, center_x + 0.3], [y_pos, y_pos], 
                'k--', linewidth=1, zorder=5)
        ax.text(center_x + 0.4, y_pos, 'continued...', 
                fontsize=10, style='italic', verticalalignment='center', zorder=20)
    # No continuation indicator for right subplot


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
                ax.imshow(img, extent=[left, right, bottom, top], aspect='equal', zorder=1)
            else:
                print(f"Warning: No metadata found for {img_file}")
        else:
            print(f"Warning: Image {img_path} not found")


def generate_single_page(page_data, config, image_metadata, page_num, total_pages, output_dir, dpi=300):
    """Generate a single page of the mooring diagram"""
    mooring_name = config.get('name', 'mooring')
    
    if total_pages > 1:
        output_path = f"{output_dir}/{mooring_name}_page{page_num}.png"
        title = f'{mooring_name.replace("_", "-")} - page {page_num} of {total_pages}'
    else:
        output_path = f"{output_dir}/{mooring_name}.png"
        title = f'{mooring_name.replace("_", "-")} - as planned'
    
    # Create figure
    fig, ax = plt.subplots(figsize=(PAGE_WIDTH, PAGE_HEIGHT))
    fig.patch.set_facecolor('white')
    ax.set_facecolor('white')
    
    # Set up axes
    ax.set_xlim(0, PAGE_WIDTH)
    ax.set_ylim(Y_LIMIT_BOTTOM, Y_LIMIT_TOP)
    ax.axis('off')
    
    # Add title
    ax.set_title(title, fontsize=16, fontweight='bold', pad=20)
    
    # Check if we have a single column layout (center it)
    has_left = len(page_data['left']) > 0
    has_right = len(page_data['right']) > 0
    
    if has_left and has_right:
        # Two column layout
        left_layout = calculate_subplot_layout(page_data['left'], image_metadata, 'top_down', PAGE_WIDTH/4 - 0.3)
        right_layout = calculate_subplot_layout(page_data['right'], image_metadata, 'bottom_up', 3*PAGE_WIDTH/4 - 0.3)
        
        # Draw both columns
        draw_mooring_line(ax, left_layout, is_anchor_column=False)
        place_images(ax, left_layout, image_metadata)
        add_depth_labels(ax, left_layout)
        add_element_labels(ax, left_layout)
        
        # Add continuation indicator on left column if not the last page
        if page_num < total_pages:
            add_continuation_indicator(ax, left_layout, 'left')
        
        draw_mooring_line(ax, right_layout, is_anchor_column=page_data['has_anchor'])
        place_images(ax, right_layout, image_metadata)
        add_depth_labels(ax, right_layout)
        add_element_labels(ax, right_layout)
        
    elif has_right:
        # Single right column - center it
        center_layout = calculate_subplot_layout(page_data['right'], image_metadata, 'bottom_up', PAGE_WIDTH/2)
        
        draw_mooring_line(ax, center_layout, is_anchor_column=page_data['has_anchor'])
        place_images(ax, center_layout, image_metadata)
        add_depth_labels(ax, center_layout)
        add_element_labels(ax, center_layout)
        
    elif has_left:
        # Single left column - center it
        center_layout = calculate_subplot_layout(page_data['left'], image_metadata, 'top_down', PAGE_WIDTH/2)
        
        draw_mooring_line(ax, center_layout, is_anchor_column=False)
        place_images(ax, center_layout, image_metadata)
        add_depth_labels(ax, center_layout)
        add_element_labels(ax, center_layout)
        
        # Add continuation indicator if not the last page
        if page_num < total_pages:
            add_continuation_indicator(ax, center_layout, 'left')
    
    # Add metadata box to all pages
    add_metadata_box(ax, config)
    
    # Save diagram
    plt.savefig(output_path, dpi=dpi, bbox_inches='tight', 
               facecolor='white', edgecolor='none')
    plt.close()
    
    print(f"Page {page_num} saved to: {output_path}")
    return output_path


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
    pages = split_elements_into_pages(layout['elements'], image_metadata)
    
    # Generate pages (reverse order so page 1 has anchor)
    output_paths = []
    for i, page_data in enumerate(reversed(pages)):
        page_num = i + 1  # Page 1, 2, 3... (reversed from creation order)
        page_path = generate_single_page(page_data, config, image_metadata, page_num, len(pages), output_dir, dpi)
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