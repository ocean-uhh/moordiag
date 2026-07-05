# Configuration file for the Sphinx documentation builder.
#
# https://www.sphinx-doc.org/en/master/usage/configuration.html

import datetime

year = datetime.datetime.now(tz=datetime.timezone.utc).date().year

project = "mooring-diagram"
author = "Eleanor Frajka-Williams"
copyright = f"{year}, {author}"
release = "v0.1.0"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.viewcode",
    "sphinx.ext.napoleon",
    "sphinx.ext.mathjax",
    "myst_parser",
]

myst_enable_extensions = [
    "colon_fence",
    "deflist",
    "html_image",
]

templates_path = ["_templates"]
exclude_patterns = ["_build"]
source_suffix = [".rst", ".md"]

html_theme = "sphinx_rtd_theme"
html_static_path = ["_static"]
html_css_files = ["css/custom.css"]
html_logo = "_static/mooring_diagram_icon.png"

pygments_style = "sphinx"
nitpick_ignore = []
