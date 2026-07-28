"""Mock Backend 3: Recall/Safety — open recalls and safety ratings.

Simulates: Recall notification and safety rating service.

Contract: lookup(year, make, model) -> recalls + ratings
Latency:  150ms simulated
Failure:  Configurable error rate (default 3%)
"""

import json
import os
import time
import random

# Synthetic recall generation: produces 0 to MAX-1 recalls per vehicle
MAX_SYNTHETIC_RECALLS = 4  # generates 0-3 recalls deterministically from seed


def handler(event, context):
    """Lambda handler for Recall/Safety mock."""
    latency_ms = int(os.environ.get("RECALL_LATENCY_MS", "150"))
    failure_rate = float(os.environ.get("RECALL_FAILURE_RATE", "0.03"))

    time.sleep(latency_ms / 1000)

    if random.random() < failure_rate:
        return {
            "statusCode": 503,
            "body": json.dumps({
                "error": "RECALL_SERVICE_UNAVAILABLE",
                "message": "Simulated recall service outage",
            }),
        }

    year = event.get("year")
    make = event.get("make", "")
    model = event.get("model", "")

    if not make or not model:
        return {
            "statusCode": 400,
            "body": json.dumps({"error": "MISSING_PARAMS", "message": "year, make, and model required"}),
        }

    recall_data = _generate_synthetic_response(year, make, model)

    return {
        "statusCode": 200,
        "body": json.dumps(recall_data),
    }


def _generate_synthetic_response(year: int, make: str, model: str) -> dict:
    """Generate deterministic synthetic recall and safety data."""
    seed = sum(ord(c) for c in f"{year}{make}{model}")

    recall_pool = [
        {
            "campaign_number": "24V-087",
            "component": "Air Bags",
            "summary": "Front passenger airbag inflator may produce excessive internal pressure",
            "remedy": "Dealers will replace the front passenger airbag inflator free of charge",
        },
        {
            "campaign_number": "24V-192",
            "component": "Fuel System",
            "summary": "Fuel pump module may fail causing engine stall",
            "remedy": "Dealers will replace the fuel pump module free of charge",
        },
        {
            "campaign_number": "23V-445",
            "component": "Electrical System",
            "summary": "Battery management system software may cause unexpected shutdown",
            "remedy": "Dealers will update the battery management software free of charge",
        },
        {
            "campaign_number": "24V-301",
            "component": "Steering",
            "summary": "Power steering assist may intermittently fail",
            "remedy": "Dealers will replace the electric power steering motor free of charge",
        },
        {
            "campaign_number": "24V-056",
            "component": "Brakes",
            "summary": "Brake caliper mounting bolts may loosen over time",
            "remedy": "Dealers will inspect and replace brake caliper bolts free of charge",
        },
    ]

    # Deterministic recall count: 0-3 based on seed
    recall_count = seed % MAX_SYNTHETIC_RECALLS
    open_recalls = recall_pool[:recall_count]

    # Safety ratings 1-5
    safety_ratings = {
        "overall": min(5, max(1, 5 - (seed % 3))),
        "frontal_crash": min(5, max(1, 4 - (seed % 2))),
        "side_crash": min(5, max(1, 5 - ((seed // 3) % 2))),
        "rollover": min(5, max(1, 3 + (seed % 3))),
    }

    return {
        "year": year,
        "make": make,
        "model": model,
        "open_recalls": open_recalls,
        "recall_count": len(open_recalls),
        "safety_ratings": safety_ratings,
        "source": "recall_safety_mock",
    }
