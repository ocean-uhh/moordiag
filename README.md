# Mooring Diagram Generator

Generate oceanographic mooring diagrams from YAML configuration files.

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
```

## Usage

### Individual Mooring Diagrams

Generate a diagram from a mooring configuration:
```bash
python3 generate_mooring_diagram.py config/test_simple.mooring.yaml
```

### Array Diagrams

Generate an array diagram showing multiple moorings horizontally ordered by water depth:
```bash
# Default (keeps glass spheres, removes n/a serials)
python3 generate_array_diagram.py config/dsTriangles_2026.array.yaml

# Remove glass spheres
python3 generate_array_diagram.py config/dsTriangles_2026.array.yaml --remove-glass

# Keep all elements including n/a serials
python3 generate_array_diagram.py config/dsTriangles_2026.array.yaml --keep-na-serial

# Custom filtering
python3 generate_array_diagram.py config/dsTriangles_2026.array.yaml --remove-labels thermistor
```

### Command Line Options

- `-o, --output`: Specify output file path (default: `diagrams/{mooring_name}_diagram.png`)
- `--line-width`: Mooring line width in points (default: 2.0)
- `--dpi`: Output resolution in DPI (default: 300)

### Example

```bash
# Basic usage
python3 generate_mooring_diagram.py config/test_simple.mooring.yaml

# Custom output and line width
python3 generate_mooring_diagram.py config/test_simple.mooring.yaml -o my_diagram.png --line-width 3.0

# High resolution output
python3 generate_mooring_diagram.py config/test_simple.mooring.yaml --dpi 600
```

## File Structure

- `config/`: Mooring configuration files (*.mooring.yaml)
- `config/images.yaml`: Auto-generated image metadata (dimensions)
- `elements/`: PNG images for mooring elements
- `diagrams/`: Generated diagram outputs
- `generate_mooring_diagram.py`: Main script

## Configuration Format

Mooring YAML files should contain:
- Metadata: name, cruise, coordinates, dates
- `elements`: List of mooring components with position, depth, image filename, label, and serial number

See `config/test_simple.mooring.yaml` for an example.

## How It Works

1. Loads mooring configuration and image metadata
2. Sorts elements by depth (shallow to deep)
3. Calculates layout with even spacing regardless of actual depth values
4. Draws continuous mooring line behind all images
5. Places PNG images along the line in depth order
6. Outputs high-quality A4-sized diagram