"""Tests for the orchestrator — end-to-end decode flow."""

import json
import os
import pytest

# Disable simulated latency for faster tests
os.environ["NHTSA_LATENCY_MS"] = "0"
os.environ["TRIM_LATENCY_MS"] = "0"
os.environ["RECALL_LATENCY_MS"] = "0"
os.environ["VALUATION_LATENCY_MS"] = "0"
os.environ["NHTSA_FAILURE_RATE"] = "0"
os.environ["RECALL_FAILURE_RATE"] = "0"

from src.orchestrator.handler import handler


class TestOrchestrator:
    def test_successful_decode(self):
        event = {"vin": "1FAHP3F29CL123456", "mileage": 45000, "condition": "good"}
        result = handler(event, None)
        assert result["statusCode"] == 200

        body = json.loads(result["body"])
        assert body["vin"] == "1FAHP3F29CL123456"
        assert body["fully_resolved"] is True
        assert body["degradation_flags"] == []
        assert body["vehicle"]["make"] is not None
        assert body["trim"] is not None
        assert body["recalls"] is not None
        assert body["valuation"] is not None

    def test_invalid_vin_returns_400(self):
        event = {"vin": "ABC"}
        result = handler(event, None)
        assert result["statusCode"] == 400

        body = json.loads(result["body"])
        assert body["error"] == "DECODE_FAILED"

    def test_empty_vin_returns_400(self):
        event = {"vin": ""}
        result = handler(event, None)
        assert result["statusCode"] == 400

    def test_decode_includes_metadata(self):
        event = {"vin": "WBA12345678901234"}
        result = handler(event, None)

        if result["statusCode"] == 200:
            body = json.loads(result["body"])
            assert "metadata" in body
            assert "decode_time_ms" in body["metadata"]
            assert body["metadata"]["backends_called"] == 4

    def test_graceful_degradation_on_backend_failure(self):
        # Force NHTSA failures
        os.environ["NHTSA_FAILURE_RATE"] = "1.0"

        event = {"vin": "1FAHP3F29CL123456", "mileage": 30000, "condition": "excellent"}
        result = handler(event, None)
        assert result["statusCode"] == 200

        body = json.loads(result["body"])
        assert "nhtsa_unavailable" in body["degradation_flags"]
        assert body["fully_resolved"] is False
        # Other backends should still return data
        assert body["trim"] is not None
        assert body["valuation"] is not None

        # Reset
        os.environ["NHTSA_FAILURE_RATE"] = "0"

    def test_default_mileage_and_condition(self):
        event = {"vin": "5YJSA1E21LF123456"}
        result = handler(event, None)
        assert result["statusCode"] == 200

        body = json.loads(result["body"])
        assert body["valuation"] is not None

    def test_tesla_detected_as_ev(self):
        event = {"vin": "5YJSA1E21LF123456"}
        result = handler(event, None)
        assert result["statusCode"] == 200

        body = json.loads(result["body"])
        assert body["vehicle"]["is_ev"] is True
