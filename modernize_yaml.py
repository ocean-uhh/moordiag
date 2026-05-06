#!/usr/bin/env python3
"""
Modernize YAML files to use clamp_id instead of position for clamp instruments.
This resolves conflicts between clamp instruments and inline hardware positions.
"""

import yaml
import glob
import os
import shutil
from datetime import datetime

def modernize_yaml_file(filepath):
    """
    Modernize a single YAML file to use clamp_id for clamp instruments
    """
    print(f"Processing: {filepath}")
    
    # Create backup
    backup_path = f"{filepath}.backup.{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    shutil.copy2(filepath, backup_path)
    print(f"  Backup created: {backup_path}")
    
    # Load YAML
    with open(filepath, 'r') as f:
        data = yaml.safe_load(f)
    
    # Check if this file has clamp section
    if 'clamp' not in data:
        print(f"  No 'clamp' section found, skipping")
        return
    
    changes = 0
    
    # Update clamp section
    for clamp_item in data['clamp']:
        if 'position' in clamp_item:
            clamp_item['clamp_id'] = clamp_item['position']
            del clamp_item['position']
            changes += 1
    
    if changes > 0:
        # Save the modernized YAML
        with open(filepath, 'w') as f:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False, indent=2)
        print(f"  Updated {changes} clamp instruments with clamp_id")
    else:
        print(f"  No changes needed")
        # Remove backup if no changes were made
        os.remove(backup_path)

def main():
    """
    Modernize all YAML files in config/ directory
    """
    config_dir = "config"
    yaml_files = glob.glob(f"{config_dir}/*.yaml")
    
    # Filter out enriched files and backups
    yaml_files = [f for f in yaml_files if not f.endswith('_enriched.yaml') and 'backup' not in f]
    
    print(f"Found {len(yaml_files)} YAML files to modernize")
    print("="*50)
    
    for yaml_file in sorted(yaml_files):
        try:
            modernize_yaml_file(yaml_file)
        except Exception as e:
            print(f"  ERROR processing {yaml_file}: {e}")
        print()
    
    print("="*50)
    print("Modernization complete!")
    print("Note: Enriched files should be regenerated from their source files")

if __name__ == "__main__":
    main()