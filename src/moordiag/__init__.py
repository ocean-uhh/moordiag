"""moordiag — generate engineering diagrams for oceanographic moorings from YAML configuration files."""

from importlib.metadata import version

__version__ = version("moordiag")

#: Written into each diagram file (PNG ``Software``, PDF ``Creator``).
CREATOR = f"moordiag {__version__}"
