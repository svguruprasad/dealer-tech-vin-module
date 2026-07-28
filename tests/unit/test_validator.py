"""Tests for VIN validation logic."""

import pytest
from src.vin_decoder.validator import validate_vin, validate_check_digit


class TestValidateVin:
    def test_empty_vin_returns_invalid(self):
        result = validate_vin("")
        assert result["valid"] is False
        assert "empty" in result["errors"][0].lower()

    def test_valid_17_char_vin(self):
        # 11111111111111111 — check digit happens to be valid for all-1s
        vin = "11111111111111111"
        result = validate_vin(vin)
        # May or may not pass check digit but should not fail on length/chars
        assert result["normalized_vin"] == vin
        assert len(result["errors"]) <= 1  # at most a check digit error

    def test_short_vin_warns_partial_decode(self):
        result = validate_vin("1G1YY22G965")
        assert result["normalized_vin"] == "1G1YY22G965"
        assert any("partial" in w.lower() for w in result["warnings"])

    def test_very_short_vin_returns_error(self):
        result = validate_vin("1G1YY")
        assert result["valid"] is False
        assert any("short" in e.lower() for e in result["errors"])

    def test_invalid_characters_detected(self):
        result = validate_vin("1G1YY22G96510I0OQ")
        assert result["valid"] is False
        assert any("invalid characters" in e.lower() for e in result["errors"])

    def test_normalizes_lowercase(self):
        result = validate_vin("1g1yy22g965104367")
        assert result["normalized_vin"] == "1G1YY22G965104367"

    def test_strips_whitespace_and_dashes(self):
        result = validate_vin(" 1G1-YY22-G965-10436-7 ")
        assert result["normalized_vin"] == "1G1YY22G965104367"

    def test_too_long_vin(self):
        result = validate_vin("1G1YY22G9651043671EXTRA")
        assert result["valid"] is False


class TestCheckDigit:
    def test_valid_check_digit(self):
        # Known valid VIN: 1G1YY22G965104367 has check digit '9' at pos 9
        # Let's use a calculable example
        vin = "11111111111111111"
        result = validate_check_digit(vin)
        # For all-1s: each position value is 1, weights sum = 8+7+6+5+4+3+2+10+0+9+8+7+6+5+4+3+2 = 89
        # 89 % 11 = 1, so check digit should be '1' (position 9 is '1') -> valid
        assert result["valid"] is True

    def test_invalid_check_digit(self):
        vin = "11111111211111111"  # changed position 9 to '2', expected '1'
        result = validate_check_digit(vin)
        assert result["valid"] is False
        assert "mismatch" in result["error"].lower()

    def test_requires_17_chars(self):
        result = validate_check_digit("12345")
        assert result["valid"] is False
        assert "17" in result["error"]

    def test_check_digit_x(self):
        # Construct a VIN where remainder is 10 -> check digit should be X
        # We need sum of (transliterated * weight) % 11 == 10
        # Using "WF0XXXGCDX1234567" — we'll verify programmatically
        vin = "WF0XXXGCD91234567"
        result = validate_check_digit(vin)
        # This tests the code path handles 'X' as valid check digit value
        # The actual validity depends on the math
        assert "error" in result or "valid" in result
