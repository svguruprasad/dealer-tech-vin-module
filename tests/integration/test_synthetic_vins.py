"""Integration tests — validate the full module against 50 synthetic VINs."""

import json
import os
from pathlib import Path

import pytest

os.environ["NHTSA_LATENCY_MS"] = "0"
os.environ["TRIM_LATENCY_MS"] = "0"
os.environ["RECALL_LATENCY_MS"] = "0"
os.environ["VALUATION_LATENCY_MS"] = "0"
os.environ["NHTSA_FAILURE_RATE"] = "0"
os.environ["RECALL_FAILURE_RATE"] = "0"

from src.vin_decoder.validator import validate_vin
from src.vin_decoder.decoder import decode_vin_structure
from src.orchestrator.handler import handler as orchestrator_handler


DATA_PATH = Path(__file__).parent.parent.parent / "data" / "synthetic" / "test_vins.json"


@pytest.fixture(scope="module")
def test_vins():
    with open(DATA_PATH) as f:
        return json.load(f)


@pytest.fixture(scope="module")
def vins_by_category(test_vins):
    categories = {}
    for entry in test_vins:
        cat = entry["category"]
        categories.setdefault(cat, []).append(entry)
    return categories


class TestSyntheticDataLoads:
    def test_data_file_exists(self):
        assert DATA_PATH.exists()

    def test_has_50_entries(self, test_vins):
        assert len(test_vins) == 50

    def test_has_10_categories(self, vins_by_category):
        expected = {
            "domestic", "import_japan", "import_europe", "import_korea",
            "ev", "invalid_check_digit", "invalid_characters",
            "incomplete", "malformed", "fleet",
        }
        assert set(vins_by_category.keys()) == expected


class TestDomesticVins:
    def test_all_valid(self, vins_by_category):
        for entry in vins_by_category["domestic"]:
            result = validate_vin(entry["vin"])
            assert result["valid"] is True, f"VIN {entry['vin']} should be valid: {result['errors']}"

    def test_decoded_with_us_country(self, vins_by_category):
        for entry in vins_by_category["domestic"]:
            result = decode_vin_structure(entry["vin"])
            assert result["decoded"] is True
            assert result["vehicle_info"]["country"] == "United States"


class TestImportJapan:
    def test_all_valid(self, vins_by_category):
        for entry in vins_by_category["import_japan"]:
            result = validate_vin(entry["vin"])
            assert result["valid"] is True, f"VIN {entry['vin']} should be valid: {result['errors']}"

    def test_decoded_with_japan_country(self, vins_by_category):
        for entry in vins_by_category["import_japan"]:
            result = decode_vin_structure(entry["vin"])
            assert result["decoded"] is True
            assert result["vehicle_info"]["country"] == "Japan"


class TestImportEurope:
    def test_all_valid(self, vins_by_category):
        for entry in vins_by_category["import_europe"]:
            result = validate_vin(entry["vin"])
            assert result["valid"] is True, f"VIN {entry['vin']} should be valid: {result['errors']}"

    def test_decoded_with_european_country(self, vins_by_category):
        for entry in vins_by_category["import_europe"]:
            result = decode_vin_structure(entry["vin"])
            assert result["decoded"] is True
            assert result["vehicle_info"]["country"] in ("Germany", "Sweden")


class TestImportKorea:
    def test_all_valid(self, vins_by_category):
        for entry in vins_by_category["import_korea"]:
            result = validate_vin(entry["vin"])
            assert result["valid"] is True, f"VIN {entry['vin']} should be valid: {result['errors']}"

    def test_decoded_with_korea_country(self, vins_by_category):
        for entry in vins_by_category["import_korea"]:
            result = decode_vin_structure(entry["vin"])
            assert result["decoded"] is True
            assert result["vehicle_info"]["country"] == "South Korea"


class TestEVs:
    def test_all_valid(self, vins_by_category):
        for entry in vins_by_category["ev"]:
            result = validate_vin(entry["vin"])
            assert result["valid"] is True, f"VIN {entry['vin']} should be valid: {result['errors']}"

    def test_detected_as_ev(self, vins_by_category):
        for entry in vins_by_category["ev"]:
            result = decode_vin_structure(entry["vin"])
            assert result["decoded"] is True
            assert result["vehicle_info"]["is_ev"] is True, f"VIN {entry['vin']} should be EV"


class TestInvalidCheckDigit:
    def test_all_fail_validation(self, vins_by_category):
        for entry in vins_by_category["invalid_check_digit"]:
            result = validate_vin(entry["vin"])
            assert result["valid"] is False, f"VIN {entry['vin']} should fail check digit"
            assert any("check digit" in e.lower() for e in result["errors"])


class TestInvalidCharacters:
    def test_all_fail_validation(self, vins_by_category):
        for entry in vins_by_category["invalid_characters"]:
            result = validate_vin(entry["vin"])
            assert result["valid"] is False, f"VIN {entry['vin']} should fail on invalid chars"
            assert any("invalid characters" in e.lower() for e in result["errors"])


class TestIncomplete:
    def test_partial_decode_possible(self, vins_by_category):
        for entry in vins_by_category["incomplete"]:
            result = validate_vin(entry["vin"])
            # Should have warnings about partial decode, not necessarily fully invalid
            normalized = result["normalized_vin"]
            assert normalized is not None
            assert len(normalized) >= 11


class TestMalformed:
    def test_all_fail_validation(self, vins_by_category):
        for entry in vins_by_category["malformed"]:
            result = validate_vin(entry["vin"])
            assert result["valid"] is False, f"VIN '{entry['vin']}' should be invalid"


class TestFleet:
    def test_all_valid(self, vins_by_category):
        for entry in vins_by_category["fleet"]:
            result = validate_vin(entry["vin"])
            assert result["valid"] is True, f"VIN {entry['vin']} should be valid: {result['errors']}"

    def test_detected_as_fleet(self, vins_by_category):
        for entry in vins_by_category["fleet"]:
            result = decode_vin_structure(entry["vin"])
            assert result["decoded"] is True
            assert result["vehicle_info"]["is_fleet"] is True, f"VIN {entry['vin']} should be fleet"


class TestOrchestratorEndToEnd:
    def test_valid_vin_returns_full_decode(self, vins_by_category):
        entry = vins_by_category["domestic"][0]
        event = {"vin": entry["vin"], "mileage": 45000, "condition": "good"}
        result = orchestrator_handler(event, None)
        assert result["statusCode"] == 200

        body = json.loads(result["body"])
        assert body["fully_resolved"] is True
        assert body["vehicle"]["make"] is not None
        assert body["trim"] is not None
        assert body["recalls"] is not None
        assert body["valuation"] is not None

    def test_invalid_vin_returns_400(self, vins_by_category):
        entry = vins_by_category["malformed"][0]
        event = {"vin": entry["vin"]}
        result = orchestrator_handler(event, None)
        assert result["statusCode"] == 400

    def test_ev_vin_flagged_correctly(self, vins_by_category):
        entry = vins_by_category["ev"][0]
        event = {"vin": entry["vin"]}
        result = orchestrator_handler(event, None)
        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert body["vehicle"]["is_ev"] is True
