"""Orchestrator Lambda handler — entry point for VIN decode requests.

Receives a VIN, validates it, then invokes 4 backends in parallel.
Aggregates results with graceful degradation when backends fail.
Caches results in DynamoDB. Publishes decode events to EventBridge.
"""

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

import boto3

from ..vin_decoder import decode_vin_structure
from ..mock_backends import nhtsa_vpic, trim_package, recall_safety, market_valuation


BACKEND_TIMEOUT_SECONDS = 3.0
CACHE_TTL_SECONDS = 86400 * 30  # 30 days

# AWS clients — initialized outside handler for connection reuse across invocations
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


def handler(event, context):
    """Lambda handler for the VIN decode orchestrator."""
    start_time = time.time()

    body = event.get("body")
    if isinstance(body, str):
        body = json.loads(body)
    elif body is None:
        body = event

    vin = body.get("vin", "")
    mileage = body.get("mileage", 50000)
    condition = body.get("condition", "good")

    structure_result = decode_vin_structure(vin)

    if not structure_result["decoded"]:
        return _response(400, {
            "error": "DECODE_FAILED",
            "validation": structure_result["validation"],
            "message": "VIN could not be decoded from structure",
        })

    # Check cache first
    cached = _cache_get(vin)
    if cached:
        cached["metadata"] = {
            "decode_time_ms": int((time.time() - start_time) * 1000),
            "cache_hit": True,
            "backends_called": 0,
            "backends_succeeded": 0,
        }
        return _response(200, cached)

    vehicle_info = structure_result["vehicle_info"]
    year = vehicle_info["model_years"][0] if vehicle_info["model_years"] else 2022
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

    # Cache the result (only if fully or partially resolved)
    if aggregated.get("fully_resolved") or aggregated["metadata"]["backends_succeeded"] >= 3:
        _cache_put(vin, aggregated)

    # Publish decode event
    _publish_event(vin, aggregated)

    return _response(200, aggregated)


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
    except Exception:
        pass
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
    except Exception:
        pass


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
    except Exception:
        pass


def _call_backends_parallel(vin: str, year: int, make: str, model: str, mileage: int, condition: str) -> dict:
    """Call all 4 backends in parallel with timeout."""
    results = {
        "nhtsa": None,
        "trim": None,
        "recall": None,
        "valuation": None,
    }

    def call_nhtsa():
        return nhtsa_vpic.handler({"vin": vin}, None)

    def call_trim():
        return trim_package.handler({"year": year, "make": make, "model": model}, None)

    def call_recall():
        return recall_safety.handler({"year": year, "make": make, "model": model}, None)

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

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {executor.submit(fn): name for name, fn in tasks.items()}
        for future in as_completed(futures, timeout=BACKEND_TIMEOUT_SECONDS):
            name = futures[future]
            try:
                results[name] = future.result()
            except Exception:
                results[name] = {"statusCode": 500, "body": json.dumps({"error": "BACKEND_TIMEOUT"})}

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


def _response(status_code: int, body: dict) -> dict:
    """Format Lambda proxy response."""
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, default=str),
    }
