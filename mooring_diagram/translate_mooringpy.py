#!/usr/bin/env python3
"""Mooring .py File Translator

Converts dsG1.py style mooring files to YAML format by building up HAB/depth
from component lengths in the library.
"""

import yaml
import os


def load_mooring_library(library_path):
    """Load the Mooring_Library.yaml file"""
    try:
        with open(library_path, "r") as f:
            library = yaml.safe_load(f)
        print(f"Loaded library with keys: {library.keys()}")
        return library
    except Exception as e:
        print(f"Error loading library {library_path}: {e}")
        return {"components": {}}


def extract_waterdepth_from_py(py_file_path):
    """Extract waterdepth from the last line of the .py file"""
    try:
        with open(py_file_path, "r") as f:
            lines = f.readlines()

        # Look for the last line with a number
        for line in reversed(lines):
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                try:
                    # Try to parse as number (could be -1000 or similar)
                    waterdepth = abs(float(stripped.rstrip(";")))
                    if waterdepth > 100:  # Reasonable waterdepth
                        return waterdepth
                except ValueError:
                    continue

        # Fallback to default if not found
        return 700.0
    except:
        return 700.0


def parse_mooring_py_file(py_file_path):
    """Parse the .py mooring file and extract components and depths"""
    components = []
    depth_instruments = []

    with open(py_file_path, "r") as f:
        lines = f.readlines()

    # Parse the main component list (until depth_instru)
    in_components = True
    in_depths = False

    for line in lines:
        line = line.strip()

        if line == "depth_instru":
            in_components = False
            in_depths = True
            continue
        elif line == "fin":
            in_depths = False
            break

        if in_components and line:
            # Parse component line: "11 Shackle 5/8 0" or "11 Dyneema 8mm 20.0"
            parts = line.split(None, 2)  # Split into at most 3 parts
            if len(parts) >= 3:
                try:
                    component_id = int(parts[0])
                    name_and_length = parts[1:]
                    # Last part should be the length if it's a variable length component
                    length_str = name_and_length[-1]
                    try:
                        length = float(length_str)
                        component_name = " ".join(name_and_length[:-1])
                    except ValueError:
                        # Length is 0 or not specified, whole thing is name
                        length = 0.0
                        component_name = " ".join(name_and_length)

                    components.append(
                        {
                            "id": component_id,
                            "name": component_name,
                            "length": length,
                            "line_number": len(components) + 1,
                        }
                    )
                except ValueError:
                    # Skip malformed lines
                    continue

        elif in_depths and line:
            try:
                depth = float(line)
                if depth != 0.0:  # Only record non-zero depths
                    depth_instruments.append(
                        {"line_number": len(depth_instruments) + 1, "depth": depth}
                    )
                else:
                    # Still count the line for indexing
                    depth_instruments.append(
                        {"line_number": len(depth_instruments) + 1, "depth": None}
                    )
            except ValueError:
                # Count non-numeric lines too
                depth_instruments.append(
                    {"line_number": len(depth_instruments) + 1, "depth": None}
                )

    return components, depth_instruments


def identify_instruments_and_hardware(components):
    """Identify which components are instruments vs hardware"""
    # Known instrument types
    instrument_types = {
        "aquadopp": {"type": "nortek", "image": "aquadopp_beam_up.png"},
        "microcat": {"type": "sbe37", "image": "microcat.png"},
        "adcp": {"type": "ADCP", "image": "ADCP_float_down.png"},
        "wh75": {"type": "ADCP", "image": "ADCP_float_down.png"},  # 75kHz ADCP
        "75 khz": {
            "type": "ADCP",
            "image": "ADCP_float_down.png",
        },  # Alternative naming
        "rbr": {"type": "rbr", "image": "rbrsolo.png"},
        "thermistor": {"type": "rbr", "image": "rbrsolo.png"},
        "tr1050": {"type": "rbr", "image": "rbrsolo.png"},
        "solot": {"type": "rbr", "image": "rbrsolo.png"},
    }

    # Hardware component categories
    hardware_categories = {
        "pole": {
            "category": "hardware",
            "type": "float",
        },  # Recovery float - check this first
        "shackle": {"category": "hardware", "type": "shackle"},
        "soft shackle": {"category": "hardware", "type": "soft_shackle"},
        "master link": {"category": "hardware", "type": "link"},
        "pear link": {"category": "hardware", "type": "link"},
        "chain": {"category": "hardware", "type": "chain"},
        "ring": {"category": "hardware", "type": "ring"},
        "dyneema": {"category": "hardware", "type": "rope"},
        "polypropylene": {"category": "hardware", "type": "rope"},
        "wire": {"category": "hardware", "type": "wire"},
        "benthos": {"category": "hardware", "type": "release"},
        "releases": {"category": "hardware", "type": "release"},
        "train wheels": {"category": "hardware", "type": "anchor_weight"},
    }

    instruments = []
    hardware = []

    for i, component in enumerate(components):
        name_lower = component["name"].lower()

        # Check if this is a known instrument
        is_instrument = False
        for inst_name, inst_config in instrument_types.items():
            if inst_name in name_lower:
                instruments.append(
                    {
                        "component_index": i,
                        "position": len(instruments) + 1,
                        "name": component["name"],
                        "instrument_type": inst_config["type"],
                        "image": inst_config["image"],
                        "serial": "0000",  # Default serial number
                        "label": component["name"],
                        "line_number": component.get("line_number", i + 1),
                    }
                )
                is_instrument = True
                break

        # If not an instrument, check if it's hardware
        if not is_instrument:
            hardware_type = "unknown"
            hardware_category = "hardware"

            for hw_name, hw_config in hardware_categories.items():
                if hw_name in name_lower:
                    hardware_type = hw_config["type"]
                    hardware_category = hw_config["category"]
                    break

            hardware.append(
                {
                    "component_index": i,
                    "position": len(hardware) + 1,
                    "name": component["name"],
                    "hardware_type": hardware_type,
                    "category": hardware_category,
                    "id": component["id"],
                    "length": component["length"],
                }
            )

    return instruments, hardware


def calculate_depths_from_components(components, library, waterdepth=700):
    """Calculate depth/HAB for each component by building up from anchor

    Special handling for RBR instruments clamped inline on dyneema segments:
    - RBRs maintain their relative spacing along wire segments
    - Spacing is determined by the dyneema segment lengths and RBR pattern
    """
    # Component ID mapping and fallback lengths
    component_fallbacks = {
        "11": {"name": "Shackle 5/8", "length": 0.05},
        "12": {"name": "Train wheels", "length": 1.0},
        "19": {"name": "master link (ring)", "length": 0.19},
        "10": {"name": "2 Releases", "length": 1.0},
        "8": {"name": "Instruments", "length": 0.3},  # Generic instrument
        "17": {"name": "Benthos", "length": 2.0},  # Benthos release
    }

    # Start from the bottom (anchor/train wheels) and work up
    cumulative_height = 0.0  # HAB from bottom
    component_depths = []

    print(f"\nCalculating depths for {len(components)} components:")

    # Reverse the components to start from bottom (train wheels/anchor)
    for i, component in enumerate(reversed(components)):
        original_index = len(components) - 1 - i

        # Look up length in library
        component_id = str(component["id"])
        library_length = 0.0

        # First try library lookup by component ID
        if "components" in library:
            # Try direct ID lookup
            if component_id in library["components"]:
                library_length = library["components"][component_id].get(
                    "length_(m)", 0.0
                )
            else:
                # Try searching by name
                for lib_id, lib_component in library["components"].items():
                    if (
                        lib_component.get("name", "").lower()
                        == component["name"].lower()
                    ):
                        library_length = lib_component.get("length_(m)", 0.0)
                        break

        # Use fallback if not found in library
        if library_length == 0.0 and component_id in component_fallbacks:
            library_length = component_fallbacks[component_id]["length"]

        # Use specified length if > 0, otherwise use library length
        if component["length"] > 0:
            element_length = component["length"]
        else:
            element_length = library_length

        # Calculate position (center of component)
        hab = cumulative_height + (element_length / 2.0)
        depth = -(waterdepth - hab)

        print(
            f"  Component {original_index}: {component['name']} (ID {component_id}) - Length: {element_length}m, HAB: {hab:.2f}m, Depth: {depth:.2f}m"
        )

        component_depths.append(
            {
                "original_index": original_index,
                "component": component,
                "hab": hab,
                "depth": depth,
                "length": element_length,
            }
        )

        # Add this component's length to cumulative height
        cumulative_height += element_length

    # Reverse back to original order
    component_depths.reverse()

    return component_depths


def create_base_mooring_config(mooring_name):
    """Create base mooring configuration with metadata"""
    return {
        "name": mooring_name,
        "year": 2026,  # Default year
        "waterdepth": 700,  # Default waterdepth, adjust as needed
        "cruise": "TBD",
        "ship": "TBD",
        "deployment_time": "2026-01-01T00:00:00",
        "recovery_time": "2026-12-31T00:00:00",
        "latitude": 65.0,  # Placeholder
        "longitude": -30.0,  # Placeholder
    }


def build_hardware_diagram(hardware, components):
    """Build the hardware diagram with proper rope combining"""
    # Use existing rope combination logic
    hardware_images = {
        "float": "top_float.png",
        "shackle": "shackle_up.png",  # Will be adjusted based on position
        "link": "oval_link.png",
        "rope": None,  # Ropes don't have images in inline
        "release": "release_pair.png",
        "anchor_weight": "anchor_wheel.png",
        "chain": "glass_sphere.png",  # Assuming chain items are glass spheres
        "unknown": None,  # Most unknowns don't have images, but will be overridden for specific items
    }

    # Apply existing rope combination logic
    combined_hardware = []
    i = 0
    while i < len(hardware):
        hw_item = hardware[i]

        # If this is a rope, check if the next items are also ropes that can be combined
        if hw_item["hardware_type"] == "rope" and "dyneema" in hw_item["name"].lower():
            combined_length = 0.0
            combined_name = hw_item["name"]

            # Get the length from the first rope
            import re

            match = re.search(r"dyneema 8mm (\d+(?:\.\d+)?)", combined_name.lower())
            if match:
                combined_length += float(match.group(1))

            # Look ahead for more ropes to combine, BUT check original component order
            # to see if instruments were between rope segments
            j = i + 1
            while j < len(hardware):
                next_item = hardware[j]
                if (
                    next_item["hardware_type"] == "rope"
                    and "dyneema" in next_item["name"].lower()
                ):

                    # Check if there were instruments between these rope segments in original order
                    current_component_index = hw_item.get("component_index", 0)
                    next_component_index = next_item.get("component_index", 0)

                    # If the component indices are not consecutive, there were instruments between them
                    # Don't combine ropes that had instruments between them
                    instruments_between = False
                    for comp_idx in range(
                        current_component_index + 1, next_component_index
                    ):
                        if comp_idx < len(components):
                            comp = components[comp_idx]
                            # Check if this component was classified as an instrument
                            comp_name_lower = comp["name"].lower()
                            if any(
                                inst_type in comp_name_lower
                                for inst_type in [
                                    "rbr",
                                    "microcat",
                                    "aquadopp",
                                    "adcp",
                                    "thermistor",
                                ]
                            ):
                                instruments_between = True
                                break

                    if not instruments_between:
                        # Safe to combine - extract length and add to combined
                        next_match = re.search(
                            r"dyneema 8mm (\d+(?:\.\d+)?)", next_item["name"].lower()
                        )
                        if next_match:
                            combined_length += float(next_match.group(1))
                        j += 1
                    else:
                        # Don't combine - instruments were between these rope segments
                        break
                else:
                    # Hit a non-rope item - stop combining
                    break

            # Create combined rope if we found multiple
            if j > i + 1:
                combined_rope = hw_item.copy()
                # Round length to int if it's a whole number
                display_length = (
                    int(combined_length)
                    if combined_length == int(combined_length)
                    else combined_length
                )
                combined_rope["name"] = f"Dyneema 8mm {display_length}"
                combined_rope["length"] = display_length
                combined_hardware.append(combined_rope)

                print(f"  Combined rope sections into: dyneema 8mm {combined_length}m")
                i = j
            else:
                combined_hardware.append(hw_item)
                i += 1
        else:
            combined_hardware.append(hw_item)
            i += 1

    # Convert to final hardware format with images and labels
    final_hardware = []
    hw_position = 1
    for hw_item in combined_hardware:
        # Clean up labels and add images similar to existing logic
        label = hw_item["name"]
        hw_length = hw_item.get("length", 0.0)

        # Extract the actual length from the component name for ropes
        if hw_item["hardware_type"] == "rope" and "dyneema" in label.lower():
            import re

            match = re.search(r"dyneema 8mm (\d+(?:\.\d+)?)", label.lower())
            if match:
                hw_length = float(match.group(1))

        # Apply label cleanup logic
        if "soft shackle" in label.lower():
            label = "soft shackle"
            hw_length = 0.15  # Correct soft shackle length
        elif "shackle 5/8" in label.lower():
            label = "5/8 shackle"
        elif "master link" in label.lower():
            label = "ring"
        # ... (add other label cleanup as needed)

        # Get image filename
        image_file = hardware_images.get(hw_item["hardware_type"])

        # Special handling for shackles (alternate between up/down)
        if hw_item["hardware_type"] == "shackle":
            if hw_position % 2 == 0:
                image_file = "shackle_down.png"
            # soft shackles get different image
            if "soft" in label.lower():
                image_file = "soft_shackle.png"

        final_hw = {
            "position": str(hw_position),
            "label": label,
            "hardware_type": hw_item["hardware_type"],
            "category": "hardware",
            "component_id": hw_item["id"],
            "length": hw_length,
        }

        if image_file:
            final_hw["image"] = image_file

        final_hardware.append(final_hw)
        hw_position += 1

    return final_hardware


def assign_instruments_with_explicit_depths(instruments, depth_instruments):
    """Assign explicit depths to instruments that have them"""
    positioned_instruments = []

    for instrument in instruments:
        # Check if we have explicit depth from depth_instruments section
        explicit_depth = None
        original_line = instrument.get("line_number", 0)
        depth_index = original_line - 1  # Convert to 0-based index
        if depth_index < len(depth_instruments) and depth_instruments[depth_index].get(
            "depth"
        ):
            explicit_depth = depth_instruments[depth_index].get("depth")

        if explicit_depth is not None:
            positioned_instrument = instrument.copy()
            positioned_instrument["depth"] = explicit_depth
            positioned_instrument["hab"] = (
                700 + explicit_depth
            )  # Convert depth to HAB (assuming 700m water depth)
            positioned_instrument["positioning_method"] = "explicit"
            positioned_instruments.append(positioned_instrument)
            print(f"    {instrument['name']}: using explicit depth {explicit_depth}m")
        else:
            positioned_instruments.append(instrument)  # Will be positioned later

    return positioned_instruments


def assign_remaining_instrument_positions(
    positioned_instruments, all_instruments, components, library
):
    """Calculate positions for instruments without explicit depths by summing component lengths"""
    # Calculate cumulative positions from components
    cumulative_height = 0.0  # HAB from bottom
    component_positions = {}

    # Component ID mapping and fallback lengths
    component_fallbacks = {
        "11": {"name": "Shackle 5/8", "length": 0.05},
        "12": {"name": "Train wheels", "length": 1.0},
        "19": {"name": "master link (ring)", "length": 0.19},
        "10": {"name": "2 Releases", "length": 1.0},
        "8": {"name": "Instruments", "length": 0.3},  # Generic instrument
        "17": {"name": "Benthos", "length": 2.0},  # Benthos release
    }

    # Build position mapping from bottom up
    for i, component in enumerate(reversed(components)):
        original_index = len(components) - 1 - i

        # Look up length in library
        component_id = str(component["id"])
        library_length = 0.0

        # First try library lookup by component ID
        if library and "components" in library:
            if component_id in library["components"]:
                library_length = library["components"][component_id].get(
                    "length_(m)", 0.0
                )

        # Use fallback if not found in library
        if library_length == 0.0 and component_id in component_fallbacks:
            library_length = component_fallbacks[component_id]["length"]

        # Use specified length if > 0, otherwise use library length
        if component["length"] > 0:
            element_length = component["length"]
        else:
            element_length = library_length

        # Calculate position (center of component)
        hab = cumulative_height + (element_length / 2.0)
        depth = -(700 - hab)  # Convert HAB to depth (assuming 700m water depth)

        component_positions[original_index] = {
            "hab": hab,
            "depth": depth,
            "length": element_length,
        }

        # Add this component's length to cumulative height
        cumulative_height += element_length

    # Now assign calculated positions to instruments without explicit depths
    final_instruments = []
    for positioned_instrument in positioned_instruments:
        if "positioning_method" not in positioned_instrument:  # No explicit depth
            # Find the component this instrument came from
            component_index = positioned_instrument.get("component_index", 0)
            if component_index in component_positions:
                pos_info = component_positions[component_index]
                positioned_instrument["depth"] = round(pos_info["depth"], 1)
                positioned_instrument["hab"] = round(pos_info["hab"], 1)
                positioned_instrument["positioning_method"] = "calculated"
                print(
                    f"    {positioned_instrument['name']}: using calculated depth {pos_info['depth']:.1f}m (HAB: {pos_info['hab']:.1f}m)"
                )
            else:
                # Fallback
                position = positioned_instrument.get("position", 1)
                fallback_depth = -100 * position
                positioned_instrument["depth"] = fallback_depth
                positioned_instrument["hab"] = 700 + fallback_depth
                positioned_instrument["positioning_method"] = "fallback"
                print(
                    f"    {positioned_instrument['name']}: fallback depth {fallback_depth}m"
                )

        final_instruments.append(positioned_instrument)

    return final_instruments


def create_final_mooring_config(base_config, instruments, hardware):
    """Create the final YAML configuration"""
    config = base_config.copy()
    config["clamp"] = []
    config["inline"] = hardware

    # Add instruments to clamp section
    position = 1
    for instrument in instruments:
        # Use '0000' as default serial if not specified or is '0'
        serial = instrument.get("serial", "0000")
        if not serial or serial == "0":
            serial = "0000"

        element = {
            "position": str(position),
            "serial": serial,
            "label": instrument["label"],
            "image": instrument["image"],
            "filename": "",  # Add filename field
            "depth": instrument["depth"],
            "hab": instrument["hab"],
            "instrument": instrument["instrument_type"],
            "file_type": "TBD",
        }

        config["clamp"].append(element)
        position += 1

    return config


def create_mooring_yaml(
    mooring_name, components, instruments, hardware, component_depths, depth_instruments
):
    """Create the YAML mooring configuration"""
    # Create stub metadata
    mooring_config = {
        "name": mooring_name,
        "year": 2026,  # Default year
        "waterdepth": 700,  # Default waterdepth, adjust as needed
        "cruise": "TBD",
        "ship": "TBD",
        "deployment_time": "2026-01-01T00:00:00",
        "recovery_time": "2026-12-31T00:00:00",
        "latitude": 65.0,  # Placeholder
        "longitude": -30.0,  # Placeholder
        "clamp": [],
        "inline": [],
    }

    # Add instruments to clamp section
    position = 1

    for instrument in instruments:
        comp_index = instrument["component_index"]

        # Get calculated depth/HAB for this component
        depth_info = None
        for cd in component_depths:
            if cd["original_index"] == comp_index:
                depth_info = cd
                break

        # Check if we have explicit depth from depth_instruments section (for reference)
        # Use the original line number from the .py file, not the component index
        explicit_depth = None
        original_line = instrument.get(
            "line_number", comp_index + 1
        )  # line_number is 1-based
        depth_index = original_line - 1  # Convert to 0-based index
        if depth_index < len(depth_instruments) and depth_instruments[depth_index].get(
            "depth"
        ):
            explicit_depth = depth_instruments[depth_index].get("depth")

        # Use explicit depth if available first (highest priority)
        if explicit_depth is not None:
            final_depth = explicit_depth
            final_hab = (
                mooring_config["waterdepth"] + final_depth
            )  # Convert depth to HAB
            print(
                f"    {instrument['label']}: using explicit depth {final_depth:.1f}m (HAB: {final_hab:.1f}m)"
            )
        elif depth_info:
            final_depth = depth_info["depth"]
            final_hab = depth_info["hab"]
            print(
                f"    {instrument['label']}: using calculated depth {final_depth:.1f}m (HAB: {final_hab:.1f}m)"
            )
        # Special handling for Microcats - position them 1m below previous Aquadopp (lower priority)
        elif instrument["label"] == "Microcat" and position > 1:
            # Find the previous instrument (should be an Aquadopp)
            prev_instrument = None
            for prev_elem in mooring_config["clamp"]:
                if prev_elem["position"] == str(position - 1):
                    prev_instrument = prev_elem
                    break

            if prev_instrument and prev_instrument["label"] == "Aquadopp":
                final_depth = prev_instrument["depth"] - 1.0  # 1 meter below Aquadopp
                final_hab = mooring_config["waterdepth"] + final_depth
                print(
                    f"    {instrument['label']}: positioned 1m below Aquadopp at {final_depth:.1f}m (HAB: {final_hab:.1f}m)"
                )
            else:
                # Fallback to calculated depth if we can't find previous Aquadopp
                final_depth = depth_info["depth"] if depth_info else -100 * position
                final_hab = (
                    depth_info["hab"]
                    if depth_info
                    else mooring_config["waterdepth"] + final_depth
                )
                print(
                    f"    {instrument['label']}: using fallback depth {final_depth:.1f}m (HAB: {final_hab:.1f}m)"
                )
        else:
            # Fallback only if all other methods failed
            final_depth = -100 * position
            final_hab = mooring_config["waterdepth"] + final_depth
            print(
                f"    {instrument['label']}: fallback depth {final_depth:.1f}m (HAB: {final_hab:.1f}m)"
            )

        # Keep original instrument labels (don't convert Microcat to SM-p)
        label = instrument["label"]

        # Use '0000' as default serial if not specified or is '0'
        serial = instrument.get("serial", "0000")
        if not serial or serial == "0":
            serial = "0000"

        element = {
            "position": str(position),
            "serial": serial,
            "label": label,
            "image": instrument["image"],
            "filename": "",  # Add filename field
            "depth": round(final_depth, 1),
            "hab": round(final_hab, 1),
            "instrument": instrument["instrument_type"],
            "file_type": "TBD",
        }

        mooring_config["clamp"].append(element)
        position += 1

    # Hardware type to image mapping
    hardware_images = {
        "float": "top_float.png",
        "shackle": "shackle_up.png",  # Will be adjusted based on position
        "link": "oval_link.png",
        "rope": None,  # Ropes don't have images in inline
        "release": "release_pair.png",
        "anchor_weight": "anchor_wheel.png",
        "chain": "glass_sphere.png",  # Assuming chain items are glass spheres
        "unknown": None,  # Most unknowns don't have images, but will be overridden for specific items
    }

    # Combine adjacent rope sections (but preserve segments that had instruments between them)
    print("\nCombining adjacent rope sections...")
    combined_hardware = []
    i = 0
    while i < len(hardware):
        hw_item = hardware[i]

        # If this is a rope, check if the next items are also ropes that can be combined
        if hw_item["hardware_type"] == "rope" and "dyneema" in hw_item["name"].lower():
            combined_length = 0.0
            combined_name = hw_item["name"]

            # Get the length from the first rope
            import re

            match = re.search(r"dyneema 8mm (\d+(?:\.\d+)?)", combined_name.lower())
            if match:
                combined_length += float(match.group(1))

            # Look ahead for more ropes to combine, BUT check original component order
            # to see if instruments were between rope segments
            j = i + 1
            while j < len(hardware):
                next_item = hardware[j]
                if (
                    next_item["hardware_type"] == "rope"
                    and "dyneema" in next_item["name"].lower()
                ):

                    # Check if there were instruments between these rope segments in original order
                    current_component_index = hw_item.get("component_index", 0)
                    next_component_index = next_item.get("component_index", 0)

                    # If the component indices are not consecutive, there were instruments between them
                    # Don't combine ropes that had instruments between them
                    instruments_between = False
                    for comp_idx in range(
                        current_component_index + 1, next_component_index
                    ):
                        if comp_idx < len(components):
                            comp = components[comp_idx]
                            # Check if this component was classified as an instrument
                            comp_name_lower = comp["name"].lower()
                            if any(
                                inst_type in comp_name_lower
                                for inst_type in [
                                    "rbr",
                                    "microcat",
                                    "aquadopp",
                                    "adcp",
                                    "thermistor",
                                ]
                            ):
                                instruments_between = True
                                break

                    if not instruments_between:
                        # Safe to combine - extract length and add to combined
                        next_match = re.search(
                            r"dyneema 8mm (\d+(?:\.\d+)?)", next_item["name"].lower()
                        )
                        if next_match:
                            combined_length += float(next_match.group(1))
                        j += 1
                    else:
                        # Don't combine - instruments were between these rope segments
                        break
                else:
                    # Hit a non-rope item - stop combining
                    break

            # Create combined rope if we found multiple
            if j > i + 1:
                combined_rope = hw_item.copy()
                # Round length to int if it's a whole number
                display_length = (
                    int(combined_length)
                    if combined_length == int(combined_length)
                    else combined_length
                )
                combined_rope["name"] = f"Dyneema 8mm {display_length}"
                combined_rope["length"] = display_length
                combined_hardware.append(combined_rope)

                # Count actual rope sections
                rope_count = j - i
                print(
                    f"  Combined {rope_count} rope sections into: dyneema 8mm {combined_length}m"
                )

                i = j
            else:
                combined_hardware.append(hw_item)
                i += 1
        else:
            combined_hardware.append(hw_item)
            i += 1

    # Add hardware components to inline section
    print(f"\nAdding {len(combined_hardware)} hardware components:")
    hw_position = 1
    for hw_item in combined_hardware:
        comp_index = hw_item["component_index"]

        # Get calculated depth/HAB for this component
        depth_info = None
        for cd in component_depths:
            if cd["original_index"] == comp_index:
                depth_info = cd
                break

        if depth_info:
            hw_depth = depth_info["depth"]
            hw_hab = depth_info["hab"]
            hw_length = depth_info["length"]
        else:
            # Fallback
            hw_depth = -50 * hw_position
            hw_hab = mooring_config["waterdepth"] + hw_depth
            hw_length = hw_item["length"]

        print(
            f"    {hw_item['name']} (ID {hw_item['id']}) - Type: {hw_item['hardware_type']}, Depth: {hw_depth:.1f}m, HAB: {hw_hab:.1f}m, Length: {hw_length}m"
        )

        # Clean up label and determine image
        label = hw_item["name"]

        # Clean up labels to match manual format
        if "dyneema 8mm" in label.lower():
            # Extract actual length from name for dyneema
            import re

            match = re.search(r"dyneema 8mm (\d+(?:\.\d+)?)", label.lower())
            if match:
                actual_length = float(match.group(1))
                label = "dyneema 8mm"
                hw_length = (
                    int(actual_length)
                    if actual_length == int(actual_length)
                    else actual_length
                )  # Round to int if whole number
        elif "soft shackle" in label.lower():
            label = "soft shackle"
            hw_length = 0.15  # Correct soft shackle length
        elif "shackle 5/8" in label.lower():
            label = "5/8 shackle"
        elif "master link" in label.lower():
            label = "ring"
        elif "benthos 2+pole" in label.lower():
            label = "Recovery float + pole"
            # Override the hardware type mapping for recovery float
            image_file = "top_float.png"
        elif "benthos 3+chaine 3m" in label.lower():
            label = "3 glass on chain"
            hw_length = 2.25  # Correct length for 3 glass spheres
        elif "benthos 2+chaine 2m" in label.lower():
            label = "2 glass on chain"
            hw_length = 1.6  # Correct length for 2 glass spheres
        elif "2 releases" in label.lower():
            label = "2 Releases"
        elif "chain + ring" in label.lower():
            label = "Chain + Ring"
        elif "train wheels" in label.lower():
            label = "Anchor"
        elif "floating rope" in label.lower():
            # Keep the full label for floating rope
            pass  # Label stays as is
        elif "float 44" in label.lower():
            # Keep the full label for Float 44"
            pass  # Label stays as is

        # Get image filename
        image_file = hardware_images.get(hw_item["hardware_type"])

        # Special handling for shackles (alternate between up/down)
        if hw_item["hardware_type"] == "shackle":
            if hw_position % 2 == 0:
                image_file = "shackle_down.png"
            # soft shackles get different image
            if "soft" in label.lower():
                image_file = "soft_shackle.png"

        # Remove image for Chain + Ring elements
        if "chain + ring" in label.lower():
            image_file = None

        # Add image for RBR thermistors
        if "rbr" in label.lower():
            image_file = "rbrsolo.png"

        # Add image for Float 44"
        if "float 44" in label.lower():
            image_file = "ADCP_float_down.png"

        # Add image for floating rope
        if "floating rope" in label.lower():
            image_file = "top_rope.png"

        hardware_element = {
            "position": str(hw_position),
            "label": label,
            "hardware_type": hw_item["hardware_type"],
            "category": "hardware",
            "component_id": hw_item["id"],
            "length": hw_length,
        }

        # Add repeat field for glass spheres
        if "glass on chain" in label.lower():
            if "2 glass" in label:
                hardware_element["repeat"] = 2
            elif "3 glass" in label:
                hardware_element["repeat"] = 3

        # Add image only if it exists
        if image_file:
            hardware_element["image"] = image_file

        # Add serial if available
        if "serial" in hw_item and hw_item["serial"]:
            hardware_element["serial"] = hw_item["serial"]

        mooring_config["inline"].append(hardware_element)
        hw_position += 1

    # Note: Anchor is already included in hardware components as anchor_weight

    return mooring_config


def translate_mooring_py(
    py_file_path, output_path, library_path="config/Mooring_Library.yaml"
):
    """Main translation function"""
    print(f"Translating {py_file_path} to {output_path}")

    # Load library
    library = load_mooring_library(library_path)
    if not library:
        print("Warning: Could not load mooring library, using default lengths")

    # Parse the .py file
    components, depth_instruments = parse_mooring_py_file(py_file_path)

    print(f"Found {len(components)} components")
    print(
        f"Found {len([d for d in depth_instruments if d['depth'] is not None])} depth measurements"
    )

    # NEW APPROACH: Build hardware first, then position instruments

    # Step 1: Identify instruments and hardware
    instruments, hardware = identify_instruments_and_hardware(components)
    print(f"Identified {len(instruments)} instruments")
    print(f"Identified {len(hardware)} hardware components")

    # Step 2: Build complete hardware diagram (with rope combining)
    mooring_name = os.path.splitext(os.path.basename(py_file_path))[0] + "_translated"
    base_config = create_base_mooring_config(mooring_name)
    hardware_config = build_hardware_diagram(hardware, components)

    # Step 3: Assign instruments with explicit depths first
    positioned_instruments = assign_instruments_with_explicit_depths(
        instruments, depth_instruments
    )

    # Step 4: Calculate positions for remaining instruments by summing component lengths
    all_positioned_instruments = assign_remaining_instrument_positions(
        positioned_instruments, instruments, components, library
    )

    # Step 5: Create final YAML configuration
    mooring_config = create_final_mooring_config(
        base_config, all_positioned_instruments, hardware_config
    )

    # Write YAML file with custom formatting (blank lines after Microcats with '0000' serial)
    try:
        # First write to string to get the YAML content
        yaml_content = yaml.dump(
            mooring_config, default_flow_style=False, sort_keys=False
        )

        # Split into lines and add blank lines after Microcats with '0000' serial
        lines = yaml_content.split("\n")
        modified_lines = []
        i = 0
        while i < len(lines):
            line = lines[i]
            modified_lines.append(line)

            # Check if this line contains a Microcat label
            if "  label: Microcat" in line:
                # Look for the serial number in the following lines
                j = i + 1
                while j < len(lines) and j < i + 10:  # Look within next 10 lines
                    if "  serial: " in lines[j]:
                        if "'0000'" in lines[j] or '"0000"' in lines[j]:
                            # Add blank line after this Microcat block (after file_type line)
                            while j < len(lines) and "  file_type:" not in lines[j]:
                                j += 1
                            if j < len(lines) and "  file_type:" in lines[j]:
                                # Skip to after file_type line, then add blank line
                                pass  # We'll add the blank line after processing this block
                        break
                    j += 1

            # If this is the file_type line, check if it's part of a Microcat with '0000' serial
            if "  file_type: TBD" in line:
                # Look backwards to find if this is a Microcat with '0000' serial
                is_microcat_0000 = False
                microcat_found = False

                # Check up to 10 lines back for the start of this entry
                for back_idx in range(max(0, i - 10), i):
                    if "  label: Microcat" in lines[back_idx]:
                        microcat_found = True
                        # Now check if this Microcat has serial '0000'
                        for check_idx in range(back_idx, i + 1):
                            if (
                                "  serial: " in lines[check_idx]
                                and "'0000'" in lines[check_idx]
                            ):
                                is_microcat_0000 = True
                                break
                        break

                # Add blank line after Microcat with '0000' serial
                if microcat_found and is_microcat_0000:
                    modified_lines.append("")

            i += 1

        # Write the modified content
        with open(output_path, "w") as f:
            f.write("\n".join(modified_lines))

        print(f"Translation completed: {output_path}")
        return True
    except Exception as e:
        print(f"Error writing YAML file: {e}")
        return False


def main():
    """Main function"""
    import sys

    if len(sys.argv) != 2:
        print("Usage: python translate_mooringpy.py <input_file.py>")
        print("Example: python translate_mooringpy.py config/dsG2_adcp.py")
        return

    # File paths
    py_file = sys.argv[1]
    base_name = os.path.splitext(os.path.basename(py_file))[0]
    # Extract just the prefix before any underscores (e.g., dsG2_adcp -> dsG2)
    prefix = base_name.split("_")[0]
    output_file = f"config/{prefix}_translated.mooring.yaml"
    library_file = "config/Mooring_Library.yaml"

    # Check if input file exists
    if not os.path.exists(py_file):
        print(f"Error: {py_file} not found")
        return

    # Translate the file
    success = translate_mooring_py(py_file, output_file, library_file)

    if success:
        print("Translation completed successfully!")
        print("Please review the generated file and adjust:")
        print("- Serial numbers")
        print("- File types")
        print("- Metadata (cruise, ship, dates, coordinates)")
        print("- Instrument types and labels")
    else:
        print("Translation failed!")


if __name__ == "__main__":
    main()
