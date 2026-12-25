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


def test_single_no_hab_asks_for_depths(monkeypatch, tmp_path) -> None:
    """``moordiag single --no-hab`` passes ``use_depth=True`` to the diagram."""
    import moordiag.single
    from moordiag.cli import main

    seen = {}

    def fake_generate(config, **kwargs):
        seen.update(kwargs)

    monkeypatch.setattr(moordiag.single, "generate_single_diagram", fake_generate)
    monkeypatch.setattr(
        "sys.argv",
        [
            "moordiag",
            "single",
            "config/dsG1_manual.mooring.yaml",
            "-o",
            str(tmp_path),
            "--no-hab",
        ],
    )
    main()
    assert seen["use_depth"] is True
    assert seen["use_hab"] is False
