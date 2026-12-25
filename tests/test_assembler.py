"""Tests for assembling diagram chunks into A4 PDF pages."""

import re
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from moordiag.assembler import (
    add_metadata_table,
    assemble_chunks_to_a4,
    get_a4_dimensions_px,
)


def _write_chunk(path: Path, height_inches: float, dpi: int) -> str:
    """Write a narrow chunk image with a vertical line, ``height_inches`` tall."""
    image = Image.new("RGB", (int(2 * dpi), int(height_inches * dpi)), "white")
    for y in range(image.height):
        image.putpixel((dpi, y), (0, 0, 0))
    image.save(path)
    return str(path)


@pytest.mark.parametrize("dpi", [100, 150, 300, 600])
def test_assemble_full_height_chunks_at_any_dpi(tmp_path: Path, dpi: int) -> None:
    """A 9.5-inch chunk, the slicer's target, fits the page at each dpi."""
    chunks = [_write_chunk(tmp_path / f"m_chunk_{i}.png", 9.5, dpi) for i in range(3)]
    pdf = Path(assemble_chunks_to_a4(chunks, str(tmp_path / "m.pdf"), dpi=dpi))
    content = pdf.read_bytes()
    assert len(re.findall(rb"/Type /Page\b", content)) == 2
    width_px, height_px = get_a4_dimensions_px(dpi)
    media_box = re.search(rb"/MediaBox \[ ?0 0 ([\d.]+) ([\d.]+)", content)
    assert float(media_box[1]) == pytest.approx(width_px * 72 / dpi)
    assert float(media_box[2]) == pytest.approx(height_px * 72 / dpi)


def test_assemble_raises_for_chunk_taller_than_page(tmp_path: Path) -> None:
    """A chunk that cannot fit stops with an error instead of looping."""
    chunk = _write_chunk(tmp_path / "m_chunk_0.png", 12.0, 150)
    with pytest.raises(ValueError, match="taller than the page"):
        assemble_chunks_to_a4([chunk], str(tmp_path / "m.pdf"), dpi=150)


def test_metadata_table_shows_zero_latitude(monkeypatch: pytest.MonkeyPatch) -> None:
    """A latitude of 0 is written in the table, and a missing one is left blank."""
    texts = []
    image = Image.new("RGB", (2480, 3508), "white")
    draw = ImageDraw.Draw(image)
    original_text = draw.text

    def record(xy: tuple, text: str, **kwargs: object) -> None:
        texts.append(text)
        original_text(xy, text, **kwargs)

    monkeypatch.setattr(draw, "text", record)
    add_metadata_table(draw, 2480, 3508, 100, "test", {"latitude": 0.0})
    assert "Lat: 0.0" in texts
    assert "Long:" in texts
