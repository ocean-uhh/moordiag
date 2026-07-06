import pytest

from mooring_diagram.coordinates import CoordConverter


def test_decimal_degrees_to_ddm_exact():
    deg, mins = CoordConverter.decimal_degrees_to_ddm(65.5)
    assert deg == 65.0
    assert mins == pytest.approx(30.0)


def test_decimal_degrees_to_ddm_negative():
    deg, mins = CoordConverter.decimal_degrees_to_ddm(-30.25)
    assert deg == 30.0
    assert mins == pytest.approx(15.0)


def test_format_latitude_north():
    assert CoordConverter.format_latitude_decmin(65.5) == "65 30.000 N"


def test_format_latitude_south():
    result = CoordConverter.format_latitude_decmin(-65.5)
    assert result.endswith("S")
    assert result.startswith("65")


def test_format_longitude_west():
    assert CoordConverter.format_longitude_decmin(-30.5) == "030 30.000 W"


def test_format_longitude_east():
    result = CoordConverter.format_longitude_decmin(30.5)
    assert result.endswith("E")


