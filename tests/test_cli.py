"""Tests for the command-line helpers in moordiag.cli."""

import pytest

from moordiag.cli import _mooring_name_from_stem


@pytest.mark.parametrize(
    ("stem", "expected"),
    [
        ("dsG1_manual.mooring", "dsG1"),
        ("dsG1_manual.mooring_enriched", "dsG1"),
        ("dsG1_manual_enriched.mooring", "dsG1"),
        ("dune2_1_2026.mooring", "dune2_1_2026"),
        ("dune2_1_2026_enriched.mooring", "dune2_1_2026"),
        ("dsTriangles_2026", "dsTriangles_2026"),
    ],
)
def test_mooring_name_from_stem(stem, expected):
    assert _mooring_name_from_stem(stem) == expected
