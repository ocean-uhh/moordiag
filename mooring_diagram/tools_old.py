#!/usr/bin/env python3
"""
Calculation and data processing tools for mooring diagram generator.
"""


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
                expanded_element['is_repeat'] = True
                expanded_element['repeat_index'] = i
                expanded_element['original_element_id'] = orig_index
            else:
                expanded_element['original_element_id'] = orig_index
            expanded.append(expanded_element)
    return expanded


def calculate_element_spacing(element, prev_element, config):
    """Calculate spacing between two elements based on depth and repeat groups"""
    spacing_px = config['SPACING_PX']
    close_spacing_px = config['CLOSE_SPACING_PX'] 
    repeat_spacing_px = config['REPEAT_SPACING_PX']
    close_threshold_m = config['CLOSE_THRESHOLD_M']
    
    depth_diff = abs(element['depth'] - prev_element['depth'])
    
    # Check if these are from the same original element (same repeat group)
    current_orig_id = element.get('original_element_id')
    prev_orig_id = prev_element.get('original_element_id')
    same_repeat_group = (current_orig_id is not None and current_orig_id == prev_orig_id)
    
    if same_repeat_group:
        return repeat_spacing_px
    elif depth_diff <= close_threshold_m:
        return close_spacing_px
    else:
        return spacing_px


def calculate_plotted_height(elements, image_metadata, config):
    """Calculate the actual plotted height for a list of elements as they would appear in layout"""
    if not elements:
        return 0
    
    scale_factor = config['SCALE_FACTOR']
    image_dpi = config['IMAGE_DPI']
    total_height = 0
    
    for i, element in enumerate(elements):
        # Calculate image height
        img_file = element['image']
        if img_file in image_metadata:
            height_px = image_metadata[img_file]['height']
            height_inches = (height_px * scale_factor) / image_dpi
            total_height += height_inches
            
            # Add spacing before this element (except for first)
            if i > 0:
                prev_element = elements[i-1]
                spacing_px = calculate_element_spacing(element, prev_element, config)
                spacing_inches = (spacing_px * scale_factor) / image_dpi
                total_height += spacing_inches
    
    return total_height


def calculate_group_height(group, image_metadata, config):
    """Calculate the total height needed for a group of elements including spacing"""
    if not group:
        return 0
    
    # Extract just the elements from the group
    group_elements = [item['element'] for item in group]
    return calculate_plotted_height(group_elements, image_metadata, config)


def split_elements_into_pages(layout_elements, image_metadata, config):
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
            element_groups.append(current_group)
            current_group = [item]
        else:
            current_group.append(item)
        
        prev_orig_id = orig_id
    
    if current_group:
        element_groups.append(current_group)
    
    # Available height per column (leaving space for extensions and margins)
    column_height_limit = config['Y_LIMIT_TOP'] - config['Y_LIMIT_BOTTOM'] - 1.0
    print(f"Column height limit: {column_height_limit:.2f}\"")
    
    pages = []
    remaining_groups = element_groups.copy()
    
    while remaining_groups:
        right_column_groups = []
        left_column_groups = []
        right_height = 0
        left_height = 0
        
        print(f"\n--- Filling Page {len(pages) + 1} ---")
        print(f"Remaining groups: {len(remaining_groups)}")
        
        # Fill right column first (deepest elements)
        print(f"Filling right column (limit: {column_height_limit:.2f}\"):")
        for group in remaining_groups[:]:
            group_height = calculate_group_height(group, image_metadata, config)
            print(f"  Trying '{group[0]['element']['label']}': {group_height:.3f}\" (current: {right_height:.3f}\")")
            if right_height + group_height <= column_height_limit:
                right_column_groups.append(group)
                right_height += group_height
                remaining_groups.remove(group)
                print(f"    ✓ Added! New total: {right_height:.3f}\"")
            else:
                print(f"    ✗ Would exceed limit: {right_height + group_height:.3f}\"")
                break
        
        # Fill left column with remaining groups
        print(f"Filling left column (limit: {column_height_limit:.2f}\"):")
        for group in remaining_groups[:]:
            group_height = calculate_group_height(group, image_metadata, config)
            print(f"  Trying '{group[0]['element']['label']}': {group_height:.3f}\" (current: {left_height:.3f}\")")
            if left_height + group_height <= column_height_limit:
                left_column_groups.append(group)
                left_height += group_height
                remaining_groups.remove(group)
                print(f"    ✓ Added! New total: {left_height:.3f}\"")
            else:
                print(f"    ✗ Would exceed limit: {left_height + group_height:.3f}\"")
                break
        
        # If no groups fit in either column, force the first group to avoid infinite loop
        if not right_column_groups and not left_column_groups and remaining_groups:
            group = remaining_groups.pop(0)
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
    
    return pages


def calculate_subplot_layout(elements, image_metadata, direction, center_x, config=None):
    """Calculate layout for a subplot in either top_down or bottom_up direction"""
    if not elements:
        return {'elements': [], 'center_x': center_x}
    
    # Use default values if config not provided
    if config is None:
        scale_factor = 0.006
        spacing_px = 300
        image_dpi = 3.0
        y_limit_top = 10.5
    else:
        scale_factor = config['SCALE_FACTOR']
        spacing_px = config['SPACING_PX']
        image_dpi = config['IMAGE_DPI']
        y_limit_top = config['Y_LIMIT_TOP']
    
    layout = {
        'elements': [],
        'center_x': center_x
    }
    
    # Convert elements to have height_inches if needed
    processed_elements = []
    for item in elements:
        if isinstance(item, dict) and 'element' in item:
            # Already processed
            processed_elements.append(item)
        else:
            # Raw element, need to calculate height
            img_file = item['image']
            if img_file in image_metadata:
                height_px = image_metadata[img_file]['height']
                height_inches = (height_px * scale_factor) / image_dpi
                processed_elements.append({
                    'element': item,
                    'height_inches': height_inches
                })
    
    if direction == 'top_down':
        # Start from top and go down - shallow to deep
        sorted_elements = sorted(processed_elements, key=lambda x: x['element']['depth'], reverse=True)
        current_y = y_limit_top
        
        for i, item in enumerate(sorted_elements):
            element = item['element']
            height_inches = item['height_inches']
            
            if i == 0:
                element_y = current_y - height_inches/2
            else:
                spacing_inches = (spacing_px * scale_factor) / image_dpi
                element_y = current_y - height_inches/2 - spacing_inches
            
            layout['elements'].append({
                'element': element,
                'x': center_x,
                'y': element_y,
                'height_inches': height_inches
            })
            
            
            current_y = element_y - height_inches/2
    
    else:  # bottom_up
        # Start from bottom and go up - deep to shallow
        sorted_elements = sorted(processed_elements, key=lambda x: x['element']['depth'])
        current_y = 0
        
        for i, item in enumerate(sorted_elements):
            element = item['element']
            height_inches = item['height_inches']
            
            if i == 0:
                element_y = height_inches/2
            else:
                spacing_inches = (spacing_px * scale_factor) / image_dpi
                element_y = current_y + height_inches/2 + spacing_inches
            
            layout['elements'].append({
                'element': element,
                'x': center_x,
                'y': element_y,
                'height_inches': height_inches
            })
            
            
            current_y = element_y + height_inches/2
    
    return layout