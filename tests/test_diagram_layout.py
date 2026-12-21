"""Layout regression tests: chunk and page counts of the hardware and single diagrams.

The diagrams are fragile: a small change can move a mooring from one A4 page to two, or a
chunk from the left column to the right. The assembler places chunks two per page, left then
right, and centres a lone last chunk, so the chunk count and the page count of each PDF fix
the column of each chunk. The expected numbers were measured on v0.1.0.
"""

import shutil
import sys
from pathlib import Path

import pytest
from pypdf import PdfReader

from moordiag import cli

CONFIG_DIR = Path(__file__).parent.parent / "config"

# (command, config stem, chunks, pages of the assembled PDF), measured on v0.1.0
LAYOUTS = [
    ("hardware", "dsG1", 2, 1),
    ("hardware", "dsG2", 3, 2),
    ("hardware", "dsG3", 3, 2),
    ("hardware", "dsK1", 3, 2),
    ("hardware", "dsK2", 2, 1),
    ("hardware", "dsK3", 2, 1),
    ("single", "dsG1", 1, 1),
    ("single", "dsG2", 2, 1),
    ("single", "dsG3", 2, 1),
    ("single", "dsK1", 2, 1),
    ("single", "dsK2", 1, 1),
    ("single", "dsK3", 2, 1),
]


@pytest.mark.parametrize(("command", "stem", "n_chunks", "n_pages"), LAYOUTS)
def test_diagram_layout(tmp_path, monkeypatch, command, stem, n_chunks, n_pages):
    config = tmp_path / f"{stem}_manual.mooring.yaml"
    shutil.copy(CONFIG_DIR / config.name, config)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["moordiag", command, str(config), "-o", str(out)])

    assert cli.main() == 0
    assert len(list((out / "chunks").glob("*.png"))) == n_chunks
    pdf = out / f"{stem}_{command}.pdf"
    assert len(PdfReader(str(pdf)).pages) == n_pages
