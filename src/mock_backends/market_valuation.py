"""Mock Backend 4: Market Valuation — vehicle pricing and market data.

Simulates: Vehicle valuation/pricing service.

Contract: value(year, make, model, mileage, condition) -> valuations
Latency:  100ms simulated
Failure:  0% (internal pricing model, always available)
"""

import json
import os
import time

def handler(event, context):
    """Lambda handler for Market Valuation mock."""
    latency_ms = int(os.environ.get("VALUATION_LATENCY_MS", "100"))
    time.sleep(latency_ms / 1000)

    year = event.get("year")
    make = event.get("make", "")
    model = event.get("model", "")
    mileage = event.get("mileage", 50000)
    condition = event.get("condition", "good")

    if not make or not model:
        return {
            "statusCode": 400,
            "body": json.dumps({"error": "MISSING_PARAMS", "message": "year, make, and model required"}),
        }

    valuation_data = _generate_synthetic_response(year, make, model, mileage, condition)

    return {
        "statusCode": 200,
        "body": json.dumps(valuation_data),
    }


def _generate_synthetic_response(year: int, make: str, model: str, mileage: int, condition: str) -> dict:
    """Generate deterministic synthetic valuation data."""
    seed = sum(ord(c) for c in f"{year}{make}{model}")
    current_year = 2026

    base_value = 35000 + (seed % 20) * 1000
    age = max(0, current_year - (year or current_year))
    depreciation = min(0.85, age * 0.12)
    mileage_factor = max(0.5, 1 - (mileage / 200000))

    condition_multipliers = {
        "excellent": 1.10,
        "good": 1.00,
        "fair": 0.85,
        "poor": 0.65,
    }
    condition_mult = condition_multipliers.get(condition.lower(), 1.0)

    adjusted_value = base_value * (1 - depreciation) * mileage_factor * condition_mult

    wholesale = int(adjusted_value * 0.82)
    retail = int(adjusted_value * 1.08)
    trade_in = int(adjusted_value * 0.88)

    trends = ["stable", "increasing", "decreasing"]
    trend = trends[seed % len(trends)]

    return {
        "year": year,
        "make": make,
        "model": model,
        "mileage": mileage,
        "condition": condition,
        "wholesale_value": wholesale,
        "retail_value": retail,
        "trade_in_value": trade_in,
        "price_trend": trend,
        "days_on_market_avg": 25 + (seed % 40),
        "demand_score": round(0.4 + (seed % 6) / 10, 1),
        "source": "market_valuation_mock",
    }
