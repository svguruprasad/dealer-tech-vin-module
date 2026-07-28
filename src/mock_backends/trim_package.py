"""Mock Backend 2: Trim/Package DB — vehicle trim and feature lookup.

Simulates: Internal proprietary trim database (currently in RDS).

Contract: lookup(year, make, model) -> trim details
Latency:  50ms simulated
Failure:  0% (internal data, always available)
"""

import json
import os
import time

# Synthetic MSRP generation parameters
BASE_MSRP = 28000  # starting MSRP for average vehicle
MSRP_VARIANCE_STEPS = 30  # number of $1000 steps for seed variation
MSRP_STEP_DOLLARS = 1000  # dollar increment per step


def handler(event, context):
    """Lambda handler for Trim/Package DB mock."""
    latency_ms = int(os.environ.get("TRIM_LATENCY_MS", "50"))
    time.sleep(latency_ms / 1000)

    year = event.get("year")
    make = event.get("make", "")
    model = event.get("model", "")

    if not make or not model:
        return {
            "statusCode": 400,
            "body": json.dumps({"error": "MISSING_PARAMS", "message": "year, make, and model required"}),
        }

    trim_data = _generate_synthetic_response(year, make, model)

    return {
        "statusCode": 200,
        "body": json.dumps(trim_data),
    }


def _generate_synthetic_response(year: int, make: str, model: str) -> dict:
    """Generate deterministic synthetic trim data."""
    seed = sum(ord(c) for c in f"{year}{make}{model}")

    trim_levels = ["Base", "Sport", "Limited", "Premium", "Platinum"]
    transmissions = ["6-Speed Automatic", "8-Speed Automatic", "CVT", "10-Speed Automatic", "Single-Speed (EV)"]

    packages = [
        {"name": "Technology Package", "features": ["Navigation", "Premium Audio", "Wireless Charging"]},
        {"name": "Safety Package", "features": ["Adaptive Cruise", "Lane Keep Assist", "Blind Spot Monitor"]},
        {"name": "Comfort Package", "features": ["Heated Seats", "Dual-Zone Climate", "Power Liftgate"]},
        {"name": "Appearance Package", "features": ["20-inch Wheels", "Chrome Trim", "LED Fog Lights"]},
    ]

    standard_features = [
        "Air Conditioning", "Power Windows", "Power Locks", "Backup Camera",
        "Bluetooth", "USB Ports", "Keyless Entry", "Push-Button Start",
        "Apple CarPlay", "Android Auto",
    ]

    selected_trim = trim_levels[seed % len(trim_levels)]
    selected_packages = [packages[i] for i in range(seed % 3 + 1)]
    base_msrp = BASE_MSRP + (seed % MSRP_VARIANCE_STEPS) * MSRP_STEP_DOLLARS

    return {
        "year": year,
        "make": make,
        "model": model,
        "trim_level": selected_trim,
        "option_packages": selected_packages,
        "standard_features": standard_features,
        "msrp": base_msrp,
        "transmission": transmissions[seed % len(transmissions)],
        "interior_color_options": ["Black", "Gray", "Tan", "White"],
        "exterior_color_options": ["White", "Black", "Silver", "Blue", "Red", "Gray"],
        "source": "trim_package_mock",
    }
