"""Mock Backend 1: NHTSA vPIC — vehicle specs lookup.

Simulates: National Highway Traffic Safety Administration Vehicle Product
Information Catalog API.

Contract: decode(vin) -> vehicle specs
Latency:  200ms simulated (real NHTSA averages 800ms-2.5s)
Failure:  Configurable error rate (default 5%)
"""

import json
import os
import time
import random

# Minimum VIN length for partial decode (positions 1-11 provide WMI + VDS + plant)
MIN_VIN_LENGTH = 11

# Synthetic data generation parameters
SYNTHETIC_BASE_YEAR = 2020
SYNTHETIC_YEAR_RANGE = 7  # generates model years 2020-2026
MODEL_SEED_DIVISOR = 7  # additional variation in model selection beyond simple modulo


def handler(event, context):
    """Lambda handler for NHTSA vPIC mock."""
    latency_ms = int(os.environ.get("NHTSA_LATENCY_MS", "200"))
    failure_rate = float(os.environ.get("NHTSA_FAILURE_RATE", "0.05"))

    time.sleep(latency_ms / 1000)

    if random.random() < failure_rate:
        return {
            "statusCode": 503,
            "body": json.dumps({
                "error": "NHTSA_UNAVAILABLE",
                "message": "Simulated NHTSA API outage",
            }),
        }

    vin = event.get("vin", "")
    if not vin or len(vin) < MIN_VIN_LENGTH:
        return {
            "statusCode": 400,
            "body": json.dumps({"error": "INVALID_VIN", "message": f"VIN must be at least {MIN_VIN_LENGTH} characters"}),
        }

    vehicle_data = _generate_synthetic_response(vin)

    return {
        "statusCode": 200,
        "body": json.dumps(vehicle_data),
    }


def _generate_synthetic_response(vin: str) -> dict:
    """Generate deterministic synthetic vehicle data from VIN characters."""
    char_sum = sum(ord(c) for c in vin)

    makes = ["Chevrolet", "Ford", "Toyota", "Honda", "Tesla", "BMW", "Mercedes-Benz", "Hyundai"]
    models_map = {
        "Chevrolet": ["Silverado", "Malibu", "Equinox", "Traverse"],
        "Ford": ["F-150", "Mustang", "Explorer", "Escape"],
        "Toyota": ["Camry", "RAV4", "Corolla", "Highlander"],
        "Honda": ["Civic", "CR-V", "Accord", "Pilot"],
        "Tesla": ["Model 3", "Model Y", "Model S", "Model X"],
        "BMW": ["3 Series", "5 Series", "X3", "X5"],
        "Mercedes-Benz": ["C-Class", "E-Class", "GLE", "GLC"],
        "Hyundai": ["Tucson", "Elantra", "Santa Fe", "Palisade"],
    }

    make = makes[char_sum % len(makes)]
    models = models_map[make]
    model = models[(char_sum // MODEL_SEED_DIVISOR) % len(models)]

    engines = ["2.0L I4", "2.5L I4", "3.5L V6", "5.0L V8", "Electric Motor", "2.0L I4 Turbo"]
    drive_types = ["FWD", "RWD", "AWD", "4WD"]
    fuel_types = ["Gasoline", "Diesel", "Electric", "Hybrid"]
    body_classes = ["Sedan", "SUV", "Pickup Truck", "Coupe", "Hatchback", "Crossover"]

    year_code = vin[9] if len(vin) >= 10 else "T"  # position 10 holds model year code
    year = SYNTHETIC_BASE_YEAR + (ord(year_code) % SYNTHETIC_YEAR_RANGE)

    return {
        "vin": vin,
        "year": year,
        "make": make,
        "model": model,
        "body_class": body_classes[char_sum % len(body_classes)],
        "engine_cylinders": [4, 4, 6, 8, 0, 4][char_sum % 6],
        "engine_displacement": engines[char_sum % len(engines)],
        "drive_type": drive_types[char_sum % len(drive_types)],
        "fuel_type": fuel_types[char_sum % len(fuel_types)],
        "plant_city": ["Detroit", "Georgetown", "San Antonio", "Fremont", "Munich"][char_sum % 5],
        "plant_country": ["United States", "United States", "United States", "United States", "Germany"][char_sum % 5],
        "source": "nhtsa_vpic_mock",
    }
