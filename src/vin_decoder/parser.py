"""VIN parser — extracts WMI, VDS, VIS sections from a validated VIN."""

from .validator import validate_vin


def parse_vin(vin: str) -> dict:
    """Parse a VIN into its structural components.

    VIN structure (17 characters):
        Positions 1-3:  WMI (World Manufacturer Identifier)
        Positions 4-8:  VDS (Vehicle Descriptor Section)
        Position 9:     Check digit
        Positions 10-17: VIS (Vehicle Identifier Section)
            Position 10: Model year
            Position 11: Plant code
            Positions 12-17: Sequential number

    Returns:
        dict with validation result and parsed sections
    """
    validation = validate_vin(vin)
    normalized = validation["normalized_vin"]

    result = {
        "input": vin,
        "normalized": normalized,
        "validation": validation,
        "sections": None,
    }

    if not normalized or len(normalized) < 11:
        return result

    sections = {
        "wmi": normalized[0:3],
        "vds": normalized[3:8] if len(normalized) >= 8 else normalized[3:],
        "check_digit": normalized[8] if len(normalized) >= 9 else None,
        "vis": normalized[9:] if len(normalized) > 9 else None,
        "model_year_code": normalized[9] if len(normalized) >= 10 else None,
        "plant_code": normalized[10] if len(normalized) >= 11 else None,
        "sequential_number": normalized[11:] if len(normalized) > 11 else None,
    }

    result["sections"] = sections
    return result
