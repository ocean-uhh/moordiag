#!/usr/bin/env python3
"""
Calculation and data processing tools for mooring diagram generator.
"""


def sort_elements_by_depth(elements):
    """Sort elements by depth (deep to shallow for top-to-bottom display)"""
    # Sort by depth first, then by position for elements at same depth
    return sorted(elements, key=lambda x: (x['depth'], int(x.get('position', 0))), reverse=True)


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
                # Assign slightly different depths to repeat elements so they use repeat spacing
                expanded_element['depth'] = element['depth'] + (i * 0.01)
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
    
    # Special case: elements at exactly the same depth have zero spacing
    if depth_diff == 0:
        return 0
    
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


def calculate_move_distance(current_element, prev_element, image_metadata, config):
    """Calculate exact move distance between two elements using original spacing logic"""
    scale_factor = config['SCALE_FACTOR']
    image_dpi = config['IMAGE_DPI']
    
    # Current element height
    current_img_file = current_element['image']
    current_height_px = image_metadata[current_img_file]['height']
    current_height_inches = (current_height_px * scale_factor) / image_dpi
    
    # Previous element height
    prev_img_file = prev_element['image']
    prev_height_px = image_metadata[prev_img_file]['height']
    prev_height_inches = (prev_height_px * scale_factor) / image_dpi
    
    # Spacing between elements
    spacing_px = calculate_element_spacing(current_element, prev_element, config)
    spacing_inches = (spacing_px * scale_factor) / image_dpi
    
    # Simplified: move distance is just the spacing between elements
    move_distance = spacing_inches + current_height_inches/2
    
    return move_distance


def calculate_layout_positions(elements, image_metadata, config, direction='bottom_up'):
    """Calculate exact layout positions for elements using bottom_up logic (like original)"""
    if not elements:
        return []
    
    scale_factor = config['SCALE_FACTOR']
    image_dpi = config['IMAGE_DPI']
    
    # Always use bottom_up logic (deepest element at bottom, build upward)
    sorted_elements = sorted(elements, key=lambda x: x['depth'])  # Sort deepest to shallowest
    current_y_inches = 0.0
    positions = []
    
    for i, element in enumerate(sorted_elements):
        img_file = element['image']
        if img_file in image_metadata:
            height_px = image_metadata[img_file]['height']
            height_inches = (height_px * scale_factor) / image_dpi
            
            if i == 0:
                # First (deepest/anchor) element: center at half-height above y=0
                element_y = height_inches/2
            else:
                # Use exact move distance calculation
                prev_element = sorted_elements[i-1]
                move_distance = calculate_move_distance(element, prev_element, image_metadata, config)
                element_y = current_y_inches + move_distance
            
            positions.append({
                'element': element,
                'y': element_y,
                'height_inches': height_inches
            })
            
            current_y_inches = element_y + height_inches/2
    
    return positions


def calculate_plotted_height(elements, image_metadata, config):
    """Calculate height span from layout positions using bottom_up (standard)"""
    positions = calculate_layout_positions(elements, image_metadata, config, direction='bottom_up')
    if not positions:
        return 0
    
    # Calculate total height span
    max_y = max(pos['y'] + pos['height_inches']/2 for pos in positions)
    min_y = min(pos['y'] - pos['height_inches']/2 for pos in positions)
    
    return max_y - min_y


def group_elements_for_splitting(elements):
    """Group elements by their original element ID to keep repeat groups together"""
    element_groups = []
    current_group = []
    prev_orig_id = None
    
    for item in elements:
        orig_id = item['element'].get('original_element_id')
        
        if prev_orig_id is not None and orig_id != prev_orig_id:
            element_groups.append(current_group)
            current_group = [item]
        else:
            current_group.append(item)
        
        prev_orig_id = orig_id
    
    if current_group:
        element_groups.append(current_group)
    
    return element_groups


def find_column_breaks_with_positions(elements, image_metadata, config, column_height_limit):
    """Find where to break elements into columns and return with calculated positions"""
    if not elements:
        return []
    
    # First group elements to keep repeat groups together
    element_groups = group_elements_for_splitting(elements)
    
    breaks = []
    current_break = []
    
    for group in element_groups:
        # Calculate height of current break + this group
        current_elements = [item['element'] for item in current_break]
        group_elements = [item['element'] for item in group]
        test_elements = current_elements + group_elements
        test_height = calculate_plotted_height(test_elements, image_metadata, config)
        
        if test_height <= column_height_limit:
            # Group fits, add entire group to current break
            current_break.extend(group)
        else:
            # Group doesn't fit, start new break with this group
            if current_break:
                # Calculate positions for this break and add to breaks (always bottom_up for splitting)
                current_elements = [item['element'] for item in current_break]
                positions = calculate_layout_positions(current_elements, image_metadata, config, direction='bottom_up')
                breaks.append(positions)
            current_break = list(group)  # Start new break with this group
    
    # Add final break with positions
    if current_break:
        current_elements = [item['element'] for item in current_break]
        positions = calculate_layout_positions(current_elements, image_metadata, config, direction='bottom_up')
        breaks.append(positions)
    
    return breaks


def split_elements_into_pages(layout_elements, image_metadata, config):
    """Split elements into multiple pages based on actual height calculations"""
    # Sort elements by depth (deepest first - anchor at bottom)
    sorted_elements = sorted(layout_elements, key=lambda x: x['element']['depth'])
    
    # Available height per column (leaving space for extensions and margins)  
    column_height_limit = config['Y_LIMIT_TOP'] - config['Y_LIMIT_BOTTOM'] - 1.0
    print(f"Column height limit: {column_height_limit:.2f}\"")
    
    # Find all column breaks with calculated positions
    column_positions = find_column_breaks_with_positions(sorted_elements, image_metadata, config, column_height_limit)
    print(f"Found {len(column_positions)} columns needed")
    
    for i, positions in enumerate(column_positions):
        max_y = max(pos['y'] + pos['height_inches']/2 for pos in positions) if positions else 0
        min_y = min(pos['y'] - pos['height_inches']/2 for pos in positions) if positions else 0
        height = max_y - min_y
        print(f"  Column {i+1}: {len(positions)} elements, height {height:.2f}\"")
    
    # Group columns into pages (2 columns per page)
    pages = []
    for i in range(0, len(column_positions), 2):
        right_positions = column_positions[i]  # First column (deepest/anchor)
        left_positions = column_positions[i + 1] if i + 1 < len(column_positions) else []
        
        # Reverse left elements so they display shallow to deep (top to bottom)
        left_positions.reverse()
        
        pages.append({
            'left': left_positions,
            'right': right_positions,
            'has_anchor': i == 0  # First page has the anchor (deepest elements)
        })
    
    print(f"Created {len(pages)} pages")
    for i, page in enumerate(pages):
        print(f"  Page {i+1}: {len(page['left'])} left, {len(page['right'])} right, has_anchor: {page['has_anchor']}")
    
    return pages


def calculate_subplot_layout(positioned_elements, image_metadata, direction, center_x, config=None):
    """Use pre-calculated positions and adjust for left/right column placement"""
    if not positioned_elements:
        return {'elements': [], 'center_x': center_x}
    
    y_limit_top = config.get('Y_LIMIT_TOP', 10.5) if config else 10.5
    print(f"calculate_subplot_layout: direction={direction}, center_x={center_x}")
    
    layout = {
        'elements': [],
        'center_x': center_x
    }
    
    # Check if we got pre-calculated positions or need to calculate them
    if positioned_elements and isinstance(positioned_elements[0], dict) and 'y' in positioned_elements[0]:
        # Already have positions (calculated with bottom_up)
        positions = positioned_elements
    else:
        # Old format - need to extract elements and calculate positions
        elements = []
        for item in positioned_elements:
            if isinstance(item, dict) and 'element' in item:
                elements.append(item['element'])
            else:
                elements.append(item)
        
        # Calculate positions using bottom_up
        positions = calculate_layout_positions(elements, image_metadata, config or {}, direction='bottom_up')
    
    # If this is the left column (top_down), shift entire column up
    y_shift = 0
    if direction == 'top_down' and positions:
        # Find the top of the column
        max_y = max(pos['y'] + pos['height_inches']/2 for pos in positions)
        # Shift so top element is near Y_LIMIT_TOP
        y_shift = y_limit_top - max_y
    
    # Add positions with x coordinate and y shift
    for pos in positions:
        final_y = pos['y'] + y_shift
        print(f"  Element: {pos['element']['label']}, depth: {pos['element']['depth']}, y: {final_y:.2f}")
        layout['elements'].append({
            'element': pos['element'],
            'x': center_x,
            'y': final_y,
            'height_inches': pos['height_inches']
        })
    
    return layout