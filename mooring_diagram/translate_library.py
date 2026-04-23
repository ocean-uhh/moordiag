#!/usr/bin/env python3
"""
Mooring Library Translator

Converts Mooring_Library.xls to Mooring_Library.yaml format.
"""

import pandas as pd
import yaml
import os
import re


def read_mooring_library_xls(xls_path):
    """Read the Mooring_Library.xls file and extract ALL column information"""
    
    try:
        # Read the Excel file - try different sheet names
        df = None
        sheet_names_to_try = [0, 'Sheet1', 'Library', 'Components', 'Mooring Library']
        
        for sheet in sheet_names_to_try:
            try:
                df = pd.read_excel(xls_path, sheet_name=sheet, engine='xlrd')
                print(f"Successfully read sheet: {sheet}")
                break
            except Exception as e:
                print(f"Failed to read sheet {sheet}: {e}")
                continue
        
        if df is None:
            print("Could not read any sheet from Excel file")
            return None
            
    except Exception as e:
        print(f"Error reading Excel file: {e}")
        return None
    
    # Print detailed information about the structure
    print(f"\nExcel file structure:")
    print(f"Shape: {df.shape[0]} rows x {df.shape[1]} columns")
    print(f"\nColumn names:")
    for i, col in enumerate(df.columns):
        print(f"  {i:2d}: '{col}'")
    
    print(f"\nFirst 10 rows:")
    print(df.head(10).to_string())
    
    print(f"\nData types:")
    print(df.dtypes)
    
    return df


def parse_value_with_units(value_str):
    """Parse a value that might contain units like '0.5 m' or just '0.5'"""
    
    if pd.isna(value_str) or value_str == '':
        return {'value': None, 'units': None}
    
    # Convert to string if it's a number
    value_str = str(value_str).strip()
    
    # Look for patterns like "0.5 m", "2.3 kg", etc.
    match = re.match(r'^([0-9]*\.?[0-9]+)\s*([a-zA-Z]+)?', value_str)
    
    if match:
        number = float(match.group(1))
        units = match.group(2) if match.group(2) else None
        return {'value': number, 'units': units}
    else:
        # Try to parse as just a number
        try:
            return {'value': float(value_str), 'units': None}
        except ValueError:
            # Return as string if can't parse as number
            return {'value': value_str, 'units': None}


def convert_library_to_yaml(df, output_path):
    """Convert the library DataFrame to comprehensive YAML format"""
    
    if df is None:
        return False
    
    # Initialize the library structure
    library = {
        'metadata': {
            'description': 'Mooring component library extracted from Excel file',
            'source_file': 'Mooring_Library.xls',
            'extracted_columns': list(df.columns),
            'total_components': len(df)
        },
        'components': {}
    }
    
    # Process each row in the DataFrame
    for index, row in df.iterrows():
        
        # Skip completely empty rows
        if row.isna().all():
            continue
        
        # Use the first column as component ID, or row index if empty
        component_id = row.iloc[0] if not pd.isna(row.iloc[0]) else f"row_{index}"
        component_id = str(component_id).strip()
        
        if component_id == '':
            component_id = f"row_{index}"
        
        # Create component entry
        component = {
            'excel_row': index + 2  # Excel rows start at 1, plus header
        }
        
        # Process each column
        for col_idx, col_name in enumerate(df.columns):
            cell_value = row.iloc[col_idx]
            
            # Skip empty cells
            if pd.isna(cell_value):
                continue
            
            # Clean up column name for YAML key
            clean_col_name = str(col_name).strip().lower().replace(' ', '_').replace('/', '_')
            
            # Parse the value looking for units
            parsed = parse_value_with_units(cell_value)
            
            if parsed['units']:
                # Value with units - create structured entry
                component[clean_col_name] = parsed['value']
                component[f"{clean_col_name}_units"] = parsed['units']
            else:
                # Plain value
                component[clean_col_name] = parsed['value']
        
        # Add to library
        library['components'][component_id] = component
    
    # Write to YAML file
    try:
        with open(output_path, 'w') as f:
            yaml.dump(library, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
        print(f"Library converted to: {output_path}")
        return True
    except Exception as e:
        print(f"Error writing YAML file: {e}")
        return False


def create_fallback_library():
    """Create a fallback library if Excel reading fails"""
    
    return {
        'metadata': {
            'description': 'Fallback mooring component library',
            'note': 'Created because Excel file could not be read - please update manually'
        },
        'components': {
            '11': {'name': 'Shackle 5/8', 'length': 0.05, 'length_units': 'm'},
            '12': {'name': 'Soft Shackle', 'length': 0.03, 'length_units': 'm'}, 
            '19': {'name': 'master link (ring)', 'length': 0.19, 'length_units': 'm'},
            '10': {'name': '2 Releases', 'length': 1.0, 'length_units': 'm'},
            '8': {'name': 'Aquadopp', 'length': 0.5, 'length_units': 'm'},
            '8': {'name': 'Microcat', 'length': 0.3, 'length_units': 'm'}
        }
    }


def main():
    """Main function to convert Mooring_Library.xls to YAML"""
    
    # File paths
    xls_path = "config/Mooring_Library.xls"
    yaml_path = "config/Mooring_Library.yaml"
    
    # Check if Excel file exists
    if not os.path.exists(xls_path):
        print(f"Error: {xls_path} not found")
        print("Creating fallback library instead...")
        library = create_fallback_library()
        success = convert_library_to_yaml(None, yaml_path)
        return
    
    print(f"Converting {xls_path} to {yaml_path}")
    print("Reading Excel file and extracting ALL columns...")
    
    # Read the Excel file
    df = read_mooring_library_xls(xls_path)
    
    if df is not None:
        # Convert to YAML with all columns
        success = convert_library_to_yaml(df, yaml_path)
        
        if success:
            print("\nConversion completed successfully!")
            print(f"✓ Extracted {len(df)} components")
            print(f"✓ Preserved {len(df.columns)} columns")
            print(f"✓ Parsed values with units (e.g., '0.5 m' → length: 0.5, length_units: 'm')")
            print(f"✓ Generated comprehensive YAML: {yaml_path}")
        else:
            print("Conversion failed!")
    else:
        print("Could not read Excel file, creating fallback library...")
        library = create_fallback_library()
        with open(yaml_path, 'w') as f:
            yaml.dump(library, f, default_flow_style=False)
        print(f"Fallback library created: {yaml_path}")


if __name__ == '__main__':
    main()