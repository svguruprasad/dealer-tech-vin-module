"""VIN validation — check digit, character set, length."""

from .constants import TRANSLITERATION, POSITION_WEIGHTS, VALID_CHARACTERS


def validate_vin(vin: str) -> dict:
    """Validate a VIN string and return structured validation result.

    Returns:
        dict with keys: valid (bool), errors (list[str]), warnings (list[str]),
        normalized_vin (str or None)
    """
    errors = []
    warnings = []

    if not vin:
        return {"valid": False, "errors": ["VIN is empty"], "warnings": [], "normalized_vin": None}

    normalized = vin.upper().strip().replace(" ", "").replace("-", "")

    if len(normalized) < 11:
        return {
            "valid": False,
            "errors": [f"VIN too short: {len(normalized)} characters (minimum 11 for partial decode)"],
            "warnings": [],
            "normalized_vin": normalized,
        }

    if len(normalized) != 17:
        if 11 <= len(normalized) < 17:
            warnings.append(f"VIN is {len(normalized)} characters — partial decode possible")
        else:
            errors.append(f"VIN must be 17 characters, got {len(normalized)}")
            return {"valid": False, "errors": errors, "warnings": warnings, "normalized_vin": normalized}

    invalid_chars = set(normalized) - VALID_CHARACTERS
    if invalid_chars:
        errors.append(f"Invalid characters: {', '.join(sorted(invalid_chars))}. VINs cannot contain I, O, or Q.")

    if len(normalized) == 17:
        check_result = validate_check_digit(normalized)
        if not check_result["valid"]:
            errors.append(check_result["error"])

    is_valid = len(errors) == 0
    return {"valid": is_valid, "errors": errors, "warnings": warnings, "normalized_vin": normalized}


def validate_check_digit(vin: str) -> dict:
    """Validate the check digit (position 9) of a 17-character VIN.

    The check digit is calculated by:
    1. Transliterating each character to its numeric value
    2. Multiplying by position weight
    3. Summing and taking mod 11
    4. Result 10 maps to 'X', otherwise the digit itself
    """
    if len(vin) != 17:
        return {"valid": False, "error": "Check digit validation requires exactly 17 characters"}

    total = 0
    for i, char in enumerate(vin):
        if char not in TRANSLITERATION:
            return {"valid": False, "error": f"Cannot transliterate character '{char}' at position {i + 1}"}
        total += TRANSLITERATION[char] * POSITION_WEIGHTS[i]

    remainder = total % 11
    expected = "X" if remainder == 10 else str(remainder)
    actual = vin[8]

    if actual != expected:
        return {
            "valid": False,
            "error": f"Check digit mismatch: position 9 is '{actual}', expected '{expected}'",
        }

    return {"valid": True, "error": None}
