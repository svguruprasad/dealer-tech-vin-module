"""Tests for VIN structure decoding."""

import pytest
from src.vin_decoder.decoder import decode_vin_structure


class TestDecodeVinStructure:
    def test_decodes_valid_vin(self):
        result = decode_vin_structure("11111111111111111")
        assert result["decoded"] is True
        assert result["vehicle_info"] is not None
        assert result["confidence"] in ("high", "medium", "low")

    def test_resolves_known_wmi(self):
        # 5YJ = Tesla
        result = decode_vin_structure("5YJSA1E21LF123456")
        assert result["vehicle_info"]["manufacturer"] == "Tesla"
        assert result["vehicle_info"]["country"] == "United States"
        assert result["vehicle_info"]["is_ev"] is True

    def test_resolves_german_manufacturer(self):
        # WBA = BMW
        result = decode_vin_structure("WBAPH5C55BA123456")
        info = result["vehicle_info"]
        assert info["manufacturer"] == "BMW"
        assert info["country"] == "Germany"

    def test_unknown_wmi_returns_country_from_first_char(self):
        # 9XX = Brazil (unknown specific manufacturer)
        result = decode_vin_structure("9XXXX1111X1111111")
        info = result["vehicle_info"]
        assert info["country"] == "Brazil"

    def test_model_year_resolution(self):
        # Position 10 = 'N' -> [1992, 2022]
        result = decode_vin_structure("1G1YY22G9N5104367")
        years = result["vehicle_info"]["model_years"]
        assert 1992 in years or 2022 in years

    def test_fleet_detection(self):
        result = decode_vin_structure("1G1YY22G965F04367")
        assert result["vehicle_info"]["is_fleet"] is True

    def test_non_fleet(self):
        result = decode_vin_structure("1G1YY22G965104367")
        assert result["vehicle_info"]["is_fleet"] is False

    def test_empty_vin_not_decoded(self):
        result = decode_vin_structure("")
        assert result["decoded"] is False
        assert result["vehicle_info"] is None
        assert result["confidence"] == "none"

    def test_short_vin_not_decoded(self):
        result = decode_vin_structure("ABC")
        assert result["decoded"] is False

    def test_ev_detection_by_wmi(self):
        result = decode_vin_structure("5YKSA1E21LF123456")
        assert result["vehicle_info"]["is_ev"] is True

    def test_confidence_medium_or_higher_for_known_wmi(self):
        # 5YJ = Tesla, known WMI with single model year disambiguation
        result = decode_vin_structure("5YJSA1E21LF123456")
        assert result["confidence"] in ("high", "medium")

    def test_confidence_low_for_undecoded_vin(self):
        result = decode_vin_structure("ABC")
        assert result["confidence"] == "none"
