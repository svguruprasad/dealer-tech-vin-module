"""Orchestration service — business logic for VIN decode workflow.

Handles: cache lookup/store, parallel backend calls, result aggregation,
event publishing. Separated from the Lambda handler for testability and
thin-handler compliance.
"""

import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

import boto3

from ..vin_decoder import decode_vin_structure
from ..mock_backends import nhtsa_vpic, trim_package, recall_safety, market_valuation

logger = logging.getLogger(__name__)

BACKEND_TIMEOUT_SECONDS = 3.0
CACHE_TTL_SECONDS = 86400 * 30  # 30 days
MIN_BACKENDS_FOR_CACHE = 3  # cache result if at least 3 of 4 backends succeed
DEFAULT_MILEAGE = 50000  # average US vehicle mileage assumption for valuation
DEFAULT_CONDITION = "good"
FALLBACK_MODEL_YEAR = 2022  # used when VIN year code cannot be resolved

_dynamodb = None
_eventbridge = None


def _get_dynamodb_table():
    global _dynamodb
    table_name = os.environ.get("CACHE_TABLE_NAME")
    if not table_name:
        return None
    if _dynamodb is None:
        _dynamodb = boto3.resource("dynamodb").Table(table_name)
    return _dynamodb


def _get_eventbridge_client():
    global _eventbridge
    bus_name = os.environ.get("EVENT_BUS_NAME")
    if not bus_name:
        return None, None
    if _eventbridge is None:
        _eventbridge = boto3.client("events")
    return _eventbridge, bus_name


def decode_vin(vin: str, mileage: int = DEFAULT_MILEAGE, condition: str = DEFAULT_CONDITION) -> dict:
    """Execute the full VIN decode workflow.

    1. Validate and structurally decode the VIN
    2. Check DynamoDB cache
    3. Call 4 backends in parallel
    4. Aggregate results with graceful degradation
    5. Cache successful results
    6. Publish decode event
    """
    start_time = time.time()

    structure_result = decode_vin_structure(vin)

    if not structure_result["decoded"]:
        return {
            "success": False,
            "error": "DECODE_FAILED",
            "validation": structure_result["validation"],
            "message": "VIN could not be decoded from structure",
        }

    cached = _cache_get(vin)
    if cached:
        cached["metadata"] = {
            "decode_time_ms": int((time.time() - start_time) * 1000),
            "cache_hit": True,
            "backends_called": 0,
            "backends_succeeded": 0,
        }
        return {"success": True, "data": cached}

    vehicle_info = structure_result["vehicle_info"]
    year = vehicle_info["model_years"][0] if vehicle_info["model_years"] else FALLBACK_MODEL_YEAR
    make = vehicle_info["manufacturer"] or "Unknown"
    model = "Unknown"

    backend_results = _call_backends_parallel(vin, year, make, model, mileage, condition)

    if backend_results["nhtsa"] and backend_results["nhtsa"].get("statusCode") == 200:
        nhtsa_data = json.loads(backend_results["nhtsa"]["body"])
        make = nhtsa_data.get("make", make)
        model = nhtsa_data.get("model", model)
        year = nhtsa_data.get("year", year)

    aggregated = _aggregate_results(structure_result, backend_results, year, make, model)
    elapsed_ms = int((time.time() - start_time) * 1000)
    aggregated["metadata"] = {
        "decode_time_ms": elapsed_ms,
        "cache_hit": False,
        "backends_called": 4,
        "backends_succeeded": sum(1 for v in backend_results.values() if v and v.get("statusCode") == 200),
    }

    if aggregated.get("fully_resolved") or aggregated["metadata"]["backends_succeeded"] >= MIN_BACKENDS_FOR_CACHE:
        _cache_put(vin, aggregated)

    _publish_event(vin, aggregated)

    return {"success": True, "data": aggregated}


def _cache_get(vin: str) -> dict | None:
    """Look up a cached decode result from DynamoDB."""
    table = _get_dynamodb_table()
    if not table:
        return None

    try:
        response = table.get_item(Key={"vin": vin})
        item = response.get("Item")
        if item and item.get("ttl", 0) > int(time.time()):
            return json.loads(item["decode_result"])
    except Exception as exc:
        logger.warning("Cache read failed for VIN %s: %s", vin, type(exc).__name__)
    return None


def _cache_put(vin: str, result: dict) -> None:
    """Store a decode result in DynamoDB with TTL."""
    table = _get_dynamodb_table()
    if not table:
        return

    try:
        table.put_item(Item={
            "vin": vin,
            "decode_result": json.dumps(result, default=str),
            "ttl": int(time.time()) + CACHE_TTL_SECONDS,
            "cached_at": datetime.now(timezone.utc).isoformat(),
        })
    except Exception as exc:
        logger.warning("Cache write failed for VIN %s: %s", vin, type(exc).__name__)


def _publish_event(vin: str, result: dict) -> None:
    """Publish a decode event to EventBridge."""
    client, bus_name = _get_eventbridge_client()
    if not client:
        return

    try:
        client.put_events(Entries=[{
            "Source": "vin-decoder",
            "DetailType": "VIN Decoded",
            "Detail": json.dumps({
                "vin": vin,
                "make": result.get("vehicle", {}).get("make"),
                "model": result.get("vehicle", {}).get("model"),
                "year": result.get("vehicle", {}).get("year"),
                "is_ev": result.get("vehicle", {}).get("is_ev"),
                "fully_resolved": result.get("fully_resolved"),
                "degradation_flags": result.get("degradation_flags", []),
                "decode_time_ms": result.get("metadata", {}).get("decode_time_ms"),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }, default=str),
            "EventBusName": bus_name,
        }])
    except Exception as exc:
        logger.warning("Event publish failed for VIN %s: %s", vin, type(exc).__name__)


RETRY_MAX_ATTEMPTS = 3
RETRY_BACKOFF_BASE_MS = 100  # exponential: 100ms, 200ms, 400ms


def _retry_on_transient(fn, max_attempts: int = RETRY_MAX_ATTEMPTS):
    """Retry a backend call with exponential backoff on transient (5xx) failures."""
    import time as _time

    last_result = None
    for attempt in range(max_attempts):
        result = fn()
        if result.get("statusCode", 500) < 500:
            return result
        last_result = result
        if attempt < max_attempts - 1:
            backoff_ms = RETRY_BACKOFF_BASE_MS * (2 ** attempt)
            _time.sleep(backoff_ms / 1000)
            logger.info("Retrying backend call (attempt %d/%d)", attempt + 2, max_attempts)
    return last_result


def _call_backends_parallel(vin: str, year: int, make: str, model: str, mileage: int, condition: str) -> dict:
    """Call all 4 backends in parallel with timeout and retry for transient failures."""
    results = {
        "nhtsa": None,
        "trim": None,
        "recall": None,
        "valuation": None,
    }

    def call_nhtsa():
        return _retry_on_transient(lambda: nhtsa_vpic.handler({"vin": vin}, None))

    def call_trim():
        return trim_package.handler({"year": year, "make": make, "model": model}, None)

    def call_recall():
        return _retry_on_transient(lambda: recall_safety.handler({"year": year, "make": make, "model": model}, None))

    def call_valuation():
        return market_valuation.handler({
            "year": year, "make": make, "model": model,
            "mileage": mileage, "condition": condition,
        }, None)

    tasks = {
        "nhtsa": call_nhtsa,
        "trim": call_trim,
        "recall": call_recall,
        "valuation": call_valuation,
    }

    with ThreadPoolExecutor(max_workers=len(tasks)) as executor:
        futures = {executor.submit(fn): name for name, fn in tasks.items()}
        for future in as_completed(futures, timeout=BACKEND_TIMEOUT_SECONDS):
            name = futures[future]
            try:
                results[name] = future.result()
            except Exception as exc:
                logger.warning("Backend %s failed: %s", name, type(exc).__name__)
                results[name] = {"statusCode": 500, "body": json.dumps({"error": "BACKEND_ERROR"})}

    return results


def _aggregate_results(structure_result: dict, backend_results: dict, year: int, make: str, model: str) -> dict:
    """Aggregate all backend results into a unified decode response."""
    degradation_flags = []

    nhtsa_data = None
    if backend_results["nhtsa"] and backend_results["nhtsa"].get("statusCode") == 200:
        nhtsa_data = json.loads(backend_results["nhtsa"]["body"])
    else:
        degradation_flags.append("nhtsa_unavailable")

    trim_data = None
    if backend_results["trim"] and backend_results["trim"].get("statusCode") == 200:
        trim_data = json.loads(backend_results["trim"]["body"])
    else:
        degradation_flags.append("trim_unavailable")

    recall_data = None
    if backend_results["recall"] and backend_results["recall"].get("statusCode") == 200:
        recall_data = json.loads(backend_results["recall"]["body"])
    else:
        degradation_flags.append("recall_unavailable")

    valuation_data = None
    if backend_results["valuation"] and backend_results["valuation"].get("statusCode") == 200:
        valuation_data = json.loads(backend_results["valuation"]["body"])
    else:
        degradation_flags.append("valuation_unavailable")

    return {
        "vin": structure_result["vin"],
        "confidence": structure_result["confidence"],
        "vehicle": {
            "year": year,
            "make": make,
            "model": model,
            "body_class": nhtsa_data.get("body_class") if nhtsa_data else structure_result["vehicle_info"].get("body_class"),
            "engine": nhtsa_data.get("engine_displacement") if nhtsa_data else None,
            "drive_type": nhtsa_data.get("drive_type") if nhtsa_data else None,
            "fuel_type": nhtsa_data.get("fuel_type") if nhtsa_data else None,
            "is_ev": structure_result["vehicle_info"]["is_ev"],
        },
        "trim": trim_data,
        "recalls": recall_data,
        "valuation": valuation_data,
        "degradation_flags": degradation_flags,
        "fully_resolved": len(degradation_flags) == 0,
    }
