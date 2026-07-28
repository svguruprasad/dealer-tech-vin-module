"""VIN parser — extracts WMI, VDS, VIS sections from a validated VIN."""

from .validator import validate_vin, MIN_VIN_LENGTH_PARTIAL

# VIN section boundaries (0-indexed positions per NHTSA standard)
WMI_END = 3          # positions 1-3: World Manufacturer Identifier
VDS_END = 8          # positions 4-8: Vehicle Descriptor Section
MODEL_YEAR_POS = 9   # position 10: model year code
PLANT_CODE_POS = 10  # position 11: plant code
SEQUENTIAL_START = 11  # positions 12-17: sequential production number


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

    if not normalized or len(normalized) < MIN_VIN_LENGTH_PARTIAL:
        return result

    sections = {
        "wmi": normalized[:WMI_END],
        "vds": normalized[WMI_END:VDS_END] if len(normalized) >= VDS_END else normalized[WMI_END:],
        "check_digit": normalized[VDS_END] if len(normalized) > VDS_END else None,
        "vis": normalized[MODEL_YEAR_POS:] if len(normalized) > MODEL_YEAR_POS else None,
        "model_year_code": normalized[MODEL_YEAR_POS] if len(normalized) > MODEL_YEAR_POS else None,
        "plant_code": normalized[PLANT_CODE_POS] if len(normalized) > PLANT_CODE_POS else None,
        "sequential_number": normalized[SEQUENTIAL_START:] if len(normalized) > SEQUENTIAL_START else None,
    }

    result["sections"] = sections
    return result
