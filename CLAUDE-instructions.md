# Mooring Diagram Generator Instructions

## Overview
We are creating a mooring graphic for diagrams of oceanographic moorings. The configuration is given in the config/ directory, with test_simple.mooring.yaml as our test case.

## Requirements

### Data Structure
- Mooring consists of metadata (displayed in a table later)
- Elements have position and depth values:
  - Negative depth = below sea surface
  - Positive depth = height above bottom
- Images are stored in elements/ directory as PNG files with white/transparent backgrounds

### Image Configuration
- Need images.yaml config file with:
  - Element name
  - Position
  - Image filename
  - Height in pixels (determined from PNG file dimensions)

### Diagram Layout
1. Stack elements by relative depth order (not actual spacing)
2. Draw continuous 2pt black line from bottom of shallowest image to top of deepest image
3. Line should be behind all images
4. In test_simple.mooring.yaml:
   - Shallowest: position 1, "top_float.png", depth -200
   - Deepest: position 3, "anchor_wheel.png", depth -700
   - Middle: "release_pair.png" (line goes behind this)

### Output Requirements
- A4 PDF or PNG format
- White background
- No plot elements (frames, axes, ticks)
- Crisp output quality
- Command line script accepting mooring.yaml file
- Output to diagrams/ directory

### Future Features (to plan for)
- Text legend with: mooring name, cruise, deployment lat/lon, seabed lat/lon, deployment date, instrument summary table
- Text annotations: labels, serial numbers, depth values (e.g., "-200" becomes "200 m")
- Annotations placed left and right of plotted images

### Technical Approach
- Use plotting package for PNG placement
- Command line script: `script.py config/mooring.yaml` → `diagrams/output.png`
- Configurable line width (2pt default)