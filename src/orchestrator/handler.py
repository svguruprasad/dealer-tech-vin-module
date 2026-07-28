"""Orchestrator Lambda handler — thin entry point for VIN decode requests.

Parses the Lambda event, delegates to the orchestration service,
and formats the response. All business logic lives in service.py.
"""

import json
import logging

from orchestrator.service import decode_vin, DEFAULT_MILEAGE, DEFAULT_CONDITION

logger = logging.getLogger(__name__)


def handler(event, context):
    """Lambda handler — parse input, delegate, format response."""
    body = event.get("body")
    if isinstance(body, str):
        body = json.loads(body)
    elif body is None:
        body = event

    vin = body.get("vin", "")
    mileage = body.get("mileage", DEFAULT_MILEAGE)
    condition = body.get("condition", DEFAULT_CONDITION)

    try:
        result = decode_vin(vin, mileage, condition)
    except Exception as exc:
        logger.warning("Unexpected error decoding VIN %s: %s", vin, type(exc).__name__)
        return _response(500, {"error": "INTERNAL_ERROR", "message": "An unexpected error occurred"})

    if not result["success"]:
        return _response(400, {
            "error": result["error"],
            "validation": result["validation"],
            "message": result["message"],
        })

    return _response(200, result["data"])


def _response(status_code: int, body: dict) -> dict:
    """Format Lambda proxy response."""
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, default=str),
    }
