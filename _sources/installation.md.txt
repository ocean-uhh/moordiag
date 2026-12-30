# Installation

moordiag is not published on PyPI. Install a tagged release from GitHub, or a clone for development.

## A tagged release

```bash
pip install "git+https://github.com/ocean-uhh/moordiag@v0.1.0"
```

## From source

```bash
git clone https://github.com/ocean-uhh/moordiag
cd moordiag
pip install -e .
```

## Development install

```bash
git clone https://github.com/ocean-uhh/moordiag
cd moordiag
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

## Requirements

- Python >= 3.9
- PyYAML >= 6.0
- Pillow >= 10.0.0
- matplotlib >= 3.7.0
