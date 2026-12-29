"""Layout regression tests for the hardware and single diagrams.

The diagrams are fragile: a small change can move a mooring from one A4 page to two, or a
chunk from the left column to the right. Each test runs the CLI on an example mooring and
records, while the assembler builds the PDF, which chunk lands on which page, in which column
(left, right, or centre for a lone chunk) and whether it is aligned to the top or the bottom.
The record is compared with the layout measured on v0.1.0, and the PDF page count is checked.
"""

import inspect
import shutil
import sys
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfReader

from moordiag import CREATOR, assembler, cli

CONFIG_DIR = Path(__file__).parent.parent / "config"

# Per page, per chunk: (chunk, column, alignment), measured on v0.1.0.
TWO_PAGES = [
    [("chunk1", "left", "top"), ("chunk2", "right", "bottom")],
    [("chunk3", "centre", "bottom")],
]
ONE_PAGE_PAIR = [[("chunk1", "left", "top"), ("chunk2", "right", "bottom")]]
# A single diagram that fits one chunk names it "..._chunk", so it is bottom-aligned.
ONE_PAGE_SINGLE = [[("chunk", "centre", "bottom")]]

LAYOUTS = [
    ("hardware", "dsG1", ONE_PAGE_PAIR),
    ("hardware", "dsG2", TWO_PAGES),
    ("hardware", "dsG3", TWO_PAGES),
    ("hardware", "dsK1", TWO_PAGES),
    ("hardware", "dsK2", ONE_PAGE_PAIR),
    ("hardware", "dsK3", ONE_PAGE_PAIR),
    ("single", "dsG1", ONE_PAGE_SINGLE),
    ("single", "dsG2", ONE_PAGE_PAIR),
    ("single", "dsG3", ONE_PAGE_PAIR),
    ("single", "dsK1", ONE_PAGE_PAIR),
    ("single", "dsK2", ONE_PAGE_SINGLE),
    ("single", "dsK3", ONE_PAGE_PAIR),
    ("hardware", "test_new_elements", ONE_PAGE_SINGLE),
]


@pytest.fixture
def record_layout(monkeypatch):
    """Record the page, column and alignment of each chunk the assembler pastes."""
    pages = []
    state = {"active": False, "name": None, "width": None}

    real_assemble = assembler.assemble_chunks_to_a4
    real_new = Image.new
    real_paste = Image.Image.paste
    real_alignment = assembler.determine_chunk_alignment

    def assemble(*args, **kwargs):
        state["active"] = True
        try:
            return real_assemble(*args, **kwargs)
        finally:
            state["active"] = False

    def new(mode, size, *args, **kwargs):
        # Only the assembler's own page canvases start a page, not PIL's internal images.
        if (
            state["active"]
            and inspect.currentframe().f_back.f_globals["__name__"]
            == assembler.__name__
        ):
            pages.append([])
            state["width"] = size[0]
        return real_new(mode, size, *args, **kwargs)

    def alignment(chunk_name):
        result = real_alignment(chunk_name)
        state["name"] = chunk_name.rsplit("_", 1)[-1]
        state["align"] = result
        return result

    def paste(self, im, box=None, mask=None):
        if state["active"] and state["name"] is not None:
            centre = box[0] + im.width / 2
            half = state["width"] / 2
            if abs(centre - half) < 0.05 * state["width"]:
                column = "centre"
            else:
                column = "left" if centre < half else "right"
            pages[-1].append((state["name"], column, state["align"]))
            state["name"] = None
        return real_paste(self, im, box, mask)

    monkeypatch.setattr(assembler, "assemble_chunks_to_a4", assemble)
    monkeypatch.setattr(assembler, "determine_chunk_alignment", alignment)
    monkeypatch.setattr(Image, "new", new)
    monkeypatch.setattr(Image.Image, "paste", paste)
    return pages


@pytest.mark.parametrize(("command", "stem", "expected"), LAYOUTS)
def test_diagram_layout(tmp_path, monkeypatch, record_layout, command, stem, expected):
    config = tmp_path / f"{stem}_manual.mooring.yaml"
    shutil.copy(CONFIG_DIR / config.name, config)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["moordiag", command, str(config), "-o", str(out)])

    assert cli.main() == 0
    assert record_layout == expected
    pdf = out / f"{stem}_{command}.pdf"
    reader = PdfReader(str(pdf))
    assert len(reader.pages) == len(expected)
    # Each file records the moordiag version that drew it.
    assert reader.metadata["/Creator"] == CREATOR
    for png in out.rglob("*.png"):
        assert Image.open(png).text["Software"] == CREATOR


def test_array_diagram(tmp_path, monkeypatch):
    """The array command writes a one-page PDF that records the moordiag version."""
    for name in (
        "test_depth_order.array.yaml",
        "test_depth_order.mooring.yaml",
        "test_mooring_b.mooring.yaml",
    ):
        shutil.copy(CONFIG_DIR / name, tmp_path / name)
    out = tmp_path / "out"
    config = tmp_path / "test_depth_order.array.yaml"
    monkeypatch.setattr(sys, "argv", ["moordiag", "array", str(config), "-o", str(out)])

    assert cli.main() == 0
    reader = PdfReader(str(out / "test_depth_order_array.pdf"))
    assert len(reader.pages) == 1
    assert reader.metadata["/Creator"] == CREATOR
