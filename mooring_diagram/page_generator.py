#!/usr/bin/env python3
"""
Page generation and layout functions for mooring diagram generator.
"""

import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from .drawing import (
    draw_mooring_line, place_images, add_depth_labels, 
    add_element_labels, add_continuation_indicator, add_metadata_box
)
from .tools import calculate_subplot_layout


def generate_single_page(page_data, config, image_metadata, page_num, total_pages, output_dir, dpi=300, temp_file=False):
    """Generate a single page of the mooring diagram"""
    mooring_name = config.get('name', 'mooring')
    use_hab = config.get('USE_HAB', False)
    
    # Get page layout parameters from config
    PAGE_WIDTH = config.get('PAGE_WIDTH', 8.27)
    PAGE_HEIGHT = config.get('PAGE_HEIGHT', 11.69)
    Y_LIMIT_TOP = config.get('Y_LIMIT_TOP', 10.5)
    Y_LIMIT_BOTTOM = config.get('Y_LIMIT_BOTTOM', -1.5)
    
    if temp_file:
        output_path = f"{output_dir}/{mooring_name}_temp_measure.png"
        title = "temp measurement"
    elif total_pages > 1:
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
    ax.axis('off')  # Turn off axes - commented out for debugging
    ax.grid(True, alpha=0.3)  # Add grid for easier reading
    
    # Add title with left and right justified elements (disabled for unlimited height mode)
    # left_title = f'{mooring_name.replace("_", "-")} (as planned)'
    # right_title = f'page {page_num}/{total_pages}'
    
    # ax.text(0.1, Y_LIMIT_TOP + 0.5, left_title, fontsize=16, fontweight='bold', 
    #         verticalalignment='bottom', horizontalalignment='left')
    # ax.text(PAGE_WIDTH - 0.1, Y_LIMIT_TOP + 0.5, right_title, fontsize=16, fontweight='bold', 
    #         verticalalignment='bottom', horizontalalignment='right')
    
    # Check if we have a single column layout (center it)
    has_left = len(page_data['left']) > 0
    has_right = len(page_data['right']) > 0
    
    if has_left and has_right:
        # Two column layout
        left_layout = calculate_subplot_layout(page_data['left'], image_metadata, 'top_down', PAGE_WIDTH/4 - 0.3, config)
        right_layout = calculate_subplot_layout(page_data['right'], image_metadata, 'bottom_up', 3*PAGE_WIDTH/4 - 0.3, config)
        
        # Determine which column has the topmost element (shallowest depth/highest HAB)
        is_topmost_page = (page_num == 1)
        left_is_topmost = False
        right_is_topmost = False
        
        if is_topmost_page:
            use_hab = config.get('USE_HAB', False)
            
            # Find the shallowest element in each column based on raw depth/HAB values
            left_shallowest = None
            right_shallowest = None
            
            if page_data['left']:
                left_elements = [item['element'] for item in page_data['left']]
                if use_hab:
                    left_shallowest = max(elem.get('hab', 0) for elem in left_elements)
                else:
                    left_shallowest = max(elem.get('depth', -9999) for elem in left_elements)  # Most negative = deepest
            
            if page_data['right']:
                right_elements = [item['element'] for item in page_data['right']]
                if use_hab:
                    right_shallowest = max(elem.get('hab', 0) for elem in right_elements)
                else:
                    right_shallowest = max(elem.get('depth', -9999) for elem in right_elements)  # Most negative = deepest
            
            # Determine which column has the topmost (shallowest) element
            if left_shallowest is not None and right_shallowest is not None:
                if left_shallowest > right_shallowest:
                    left_is_topmost = True
                else:
                    right_is_topmost = True
            elif left_shallowest is not None:
                left_is_topmost = True
            elif right_shallowest is not None:
                right_is_topmost = True
        
        # Draw both columns
        # Check if anchor is in left column (when right column is empty but page has anchor)
        left_has_anchor = page_data['has_anchor'] and len(page_data['right']) == 0
        draw_mooring_line(ax, left_layout, is_anchor_column=left_has_anchor, is_topmost_column=left_is_topmost, config=config)
        place_images(ax, left_layout, image_metadata, config)
        add_depth_labels(ax, left_layout, use_hab, config)
        add_element_labels(ax, left_layout)
        
        # Add continuation indicator on left column for all pages
        add_continuation_indicator(ax, left_layout, 'left')
        
        draw_mooring_line(ax, right_layout, is_anchor_column=page_data['has_anchor'], is_topmost_column=right_is_topmost, config=config)
        place_images(ax, right_layout, image_metadata, config)
        add_depth_labels(ax, right_layout, use_hab, config)
        add_element_labels(ax, right_layout)
        
    elif has_right:
        # Single right column - center it
        center_layout = calculate_subplot_layout(page_data['right'], image_metadata, 'bottom_up', PAGE_WIDTH/2, config)
        
        # Check if this is the topmost page for single column
        is_topmost_page = (page_num == 1)
        draw_mooring_line(ax, center_layout, is_anchor_column=page_data['has_anchor'], is_topmost_column=is_topmost_page, config=config)
        place_images(ax, center_layout, image_metadata, config)
        add_depth_labels(ax, center_layout, use_hab, config)
        add_element_labels(ax, center_layout)
        
        # Add continuation indicator if not the last page
        if page_num < total_pages:
            add_continuation_indicator(ax, center_layout, 'left')
        
    elif has_left:
        # Single left column - center it
        center_layout = calculate_subplot_layout(page_data['left'], image_metadata, 'top_down', PAGE_WIDTH/2, config)
        
        # Check if this is the topmost page for single column
        is_topmost_page = (page_num == 1)
        draw_mooring_line(ax, center_layout, is_anchor_column=page_data['has_anchor'], is_topmost_column=is_topmost_page, config=config)
        place_images(ax, center_layout, image_metadata, config)
        add_depth_labels(ax, center_layout, use_hab, config)
        add_element_labels(ax, center_layout)
        
        # Add continuation indicator if not the last page
        if page_num < total_pages:
            add_continuation_indicator(ax, center_layout, 'left')
    
    # Add metadata box to all pages
    add_metadata_box(ax, config)
    
    # Save diagram as PNG
    plt.savefig(output_path, dpi=dpi, bbox_inches='tight', 
               facecolor='white', edgecolor='none')
    
    # Also save as PDF (full paper size, no cropping)
    pdf_path = output_path.replace('.png', '.pdf')
    plt.savefig(pdf_path, facecolor='white', edgecolor='none')
    plt.close()
    
    print(f"Page {page_num} saved to: {output_path}")
    print(f"Page {page_num} PDF saved to: {pdf_path}")
    return output_path


