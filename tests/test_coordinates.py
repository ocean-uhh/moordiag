import pytest

from mooring_diagram.coordinates import (
    CoordConverter,
    _validate_coordinate_bounds,
    format_ddm_comment,
)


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


def test_format_ddm_comment():
    result = format_ddm_comment(65.5, -30.5)
    assert result == "65 30.00'N, 030 30.00'W"


def test_validate_coordinate_bounds_valid():
    result = _validate_coordinate_bounds([50.0, 60.0], [-10.0, 10.0])
    assert result == (-10.0, 50.0, 10.0, 60.0)


def test_validate_coordinate_bounds_invalid_lat_order():
    with pytest.raises(ValueError, match="latitude"):
        _validate_coordinate_bounds([60.0, 50.0], [-10.0, 10.0])


def test_validate_coordinate_bounds_invalid_lon_order():
    with pytest.raises(ValueError, match="longitude"):
        _validate_coordinate_bounds([50.0, 60.0], [10.0, -10.0])


def test_validate_coordinate_bounds_out_of_range():
    with pytest.raises(ValueError):
        _validate_coordinate_bounds([91.0, 95.0], [-10.0, 10.0])
