"""Mock Backend 4: Market Valuation — vehicle pricing and market data.

Simulates: Vehicle valuation/pricing service.

Contract: value(year, make, model, mileage, condition) -> valuations
Latency:  100ms simulated
Failure:  0% (internal pricing model, always available)
"""

import json
import os
import time

# Defaults
DEFAULT_MILEAGE = 50000  # average US vehicle mileage assumption

# Synthetic valuation model parameters
CURRENT_YEAR = 2026
BASE_VALUE = 35000  # starting MSRP for average vehicle in synthetic data
VALUE_VARIANCE_STEPS = 20  # number of steps for seed-based variance
VALUE_STEP_DOLLARS = 1000  # dollar increment per variance step
ANNUAL_DEPRECIATION_RATE = 0.12  # 12% per year
MAX_DEPRECIATION = 0.85  # cap at 85% total depreciation
MIN_MILEAGE_FACTOR = 0.5  # floor for high-mileage devaluation
MAX_MILEAGE_FOR_FACTOR = 200000  # mileage at which factor hits minimum

# Condition adjustments (industry-typical percentage multipliers)
CONDITION_MULTIPLIERS = {
    "excellent": 1.10,
    "good": 1.00,
    "fair": 0.85,
    "poor": 0.65,
}

# Valuation type factors relative to adjusted market value
WHOLESALE_FACTOR = 0.82  # dealer auction price
RETAIL_FACTOR = 1.08  # consumer-facing lot price
TRADE_IN_FACTOR = 0.88  # dealer trade-in offer

# Market timing parameters
MIN_DAYS_ON_MARKET = 25  # fastest-moving vehicles
DAYS_ON_MARKET_VARIANCE = 40  # range above minimum (25-65 days)

# Demand score generation: produces scores in 0.4-0.9 range
DEMAND_SCORE_BASE = 0.4
DEMAND_SCORE_STEPS = 6  # number of 0.1 increments above base
DEMAND_SCORE_INCREMENT = 10  # divisor to convert step to decimal (step / 10 = 0.1)


def handler(event, context):
    """Lambda handler for Market Valuation mock."""
    latency_ms = int(os.environ.get("VALUATION_LATENCY_MS", "100"))
    time.sleep(latency_ms / 1000)

    year = event.get("year")
    make = event.get("make", "")
    model = event.get("model", "")
    mileage = event.get("mileage", DEFAULT_MILEAGE)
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

    base_value = BASE_VALUE + (seed % VALUE_VARIANCE_STEPS) * VALUE_STEP_DOLLARS
    age = max(0, CURRENT_YEAR - (year or CURRENT_YEAR))
    depreciation = min(MAX_DEPRECIATION, age * ANNUAL_DEPRECIATION_RATE)
    mileage_factor = max(MIN_MILEAGE_FACTOR, 1 - (mileage / MAX_MILEAGE_FOR_FACTOR))

    condition_mult = CONDITION_MULTIPLIERS.get(condition.lower(), 1.0)

    adjusted_value = base_value * (1 - depreciation) * mileage_factor * condition_mult

    wholesale = int(adjusted_value * WHOLESALE_FACTOR)
    retail = int(adjusted_value * RETAIL_FACTOR)
    trade_in = int(adjusted_value * TRADE_IN_FACTOR)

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
        "days_on_market_avg": MIN_DAYS_ON_MARKET + (seed % DAYS_ON_MARKET_VARIANCE),
        "demand_score": round(DEMAND_SCORE_BASE + (seed % DEMAND_SCORE_STEPS) / DEMAND_SCORE_INCREMENT, 1),
        "source": "market_valuation_mock",
    }
