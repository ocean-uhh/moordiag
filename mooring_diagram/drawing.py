#!/usr/bin/env python3
"""
Drawing and visualization functions for mooring diagram generator.
"""

import os
import matplotlib.pyplot as plt
from PIL import Image
from matplotlib.patches import Rectangle


def draw_mooring_line(ax, layout, is_anchor_column=False, is_topmost_column=False):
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
        # Right column (anchor): start at anchor top and extend above
        bottom_element = min(layout['elements'], key=lambda x: x['y'] - x['height_inches']/2)
        bottom_element_top = bottom_element['y'] + bottom_element['height_inches']/2
        ax.plot([center_x, center_x], [bottom_element_top, extended_top], 
                'k-', linewidth=.5, zorder=0)
    else:
        # Left column behavior depends on whether it's the topmost column
        extended_bottom = bottom_y - extension
        if is_topmost_column:
            # Topmost column: don't draw any line above the topmost element
            # Only draw from bottom extension to the bottom of the topmost element
            top_element = max(layout['elements'], key=lambda x: x['y'] + x['height_inches']/2)
            top_element_bottom = top_element['y'] - top_element['height_inches']/2
            
            # Only draw if there are multiple elements - if only one element, draw no line above it
            if len(layout['elements']) > 1:
                ax.plot([center_x, center_x], [extended_bottom, top_element_bottom], 
                        'k-', linewidth=.5, zorder=0)
            # If only one element on the topmost page, draw no mooring line at all
        else:
            # Continuation column: extend both above and below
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
            
            # Add serial number if it's not 'n/a' or '0000'
            serial = element.get('serial', 'n/a')
            if serial and serial.lower() != 'n/a' and serial != '0000':
                label_text += f"  {serial}"
            elif serial and serial.lower() != 'n/a':
                label_text += "  _______"
            
            right_shift = 0.5
            label_x = item['x'] + right_shift  # 0.5 inches to the right
            label_y = item['y']
        else:
            # Repeat group - label at middle of the group
            min_y = min(item['y'] - item['height_inches']/2 for item in group_items)
            max_y = max(item['y'] + item['height_inches']/2 for item in group_items)
            middle_y = (min_y + max_y) / 2
            
            element = group_items[0]['element']
            label_text = element['label']
            
            # Add serial number if it's not 'n/a' or '0000'
            serial = element.get('serial', 'n/a')
            if serial and serial.lower() != 'n/a' and serial != '0000':
                label_text += f"  {serial}"
            elif serial and serial.lower() != 'n/a':
                label_text += "  _______"
            
            label_x = group_items[0]['x'] + 0.5  # 0.5 inches to the right
            label_y = middle_y
        
        # Add text label
        ax.text(label_x, label_y, label_text, 
                horizontalalignment='left', verticalalignment='center',
                fontsize=10, color='black')


def add_depth_labels(ax, layout, use_hab=False):
    """Add depth labels to the left of each image or repeat group (always shows depth values)"""
    # Group elements by their original element ID to handle repeats
    element_groups = {}
    for item in layout['elements']:
        element = item['element']
        orig_id = element.get('original_element_id', 'single')
        if orig_id not in element_groups:
            element_groups[orig_id] = []
        element_groups[orig_id].append(item)
    
    # Add depth labels for each group (always display depth, never HAB)
    for group_items in element_groups.values():
        element = group_items[0]['element']
        
        # Always display depth value with minus sign
        if 'depth' in element:
            value = element['depth']
            depth_text = f"-{round(abs(value))} m"
        elif 'hab' in element:
            # This shouldn't happen since we auto-calculate missing values, but as fallback
            depth_text = "N/A (no depth)"
        else:
            depth_text = "N/A"
        
        if len(group_items) == 1:
            # Single element - label at its center
            item = group_items[0]
            left_shift = 0.5
            label_x = item['x'] - left_shift  # 0.5 inches to the left
            label_y = item['y']
        else:
            # Repeat group - label at middle of the group
            min_y = min(item['y'] - item['height_inches']/2 for item in group_items)
            max_y = max(item['y'] + item['height_inches']/2 for item in group_items)
            middle_y = (min_y + max_y) / 2
            
            label_x = group_items[0]['x'] - 0.5  # 0.5 inches to the left
            label_y = middle_y
        
        # Add text label
        ax.text(label_x, label_y, depth_text, 
                horizontalalignment='right', verticalalignment='center',
                fontsize=10, color='black')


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
                
                
                # Use imshow with exact extent for precise positioning
                ax.imshow(img, extent=[left, right, bottom, top], aspect='equal', zorder=1)
            else:
                print(f"Warning: No metadata found for {img_file}")
        else:
            print(f"Warning: Image {img_path} not found")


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
    
    
    # Get axis limits
    xlims = ax.get_xlim()
    
    # Box spans most of page width in negative space below mooring
    box_left = xlims[0] + 0.3
    box_right = xlims[1] - 0.3
    box_width = box_right - box_left
    box_bottom = -1.3  # In negative space
    box_top = -0.5     # Just below y=0
    
    # Add background box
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
        
    
    # Add table grid lines
    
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