"""VIN decoder — resolves WMI, model year, and structural meaning from parsed VIN."""

from .parser import parse_vin
from .constants import WMI_REGISTRY, YEAR_CODES, BODY_CLASSES


def decode_vin_structure(vin: str) -> dict:
    """Decode a VIN into structured vehicle information.

    Resolves: manufacturer, country of origin, model year(s), plant code,
    and body class hints from the VIN structure alone (no backend calls).

    Returns:
        dict with decoded fields and confidence indicators
    """
    parsed = parse_vin(vin)

    if not parsed["sections"]:
        return {
            "vin": vin,
            "decoded": False,
            "validation": parsed["validation"],
            "vehicle_info": None,
            "confidence": "none",
            "decode_source": "structure_only",
        }

    sections = parsed["sections"]
    wmi = sections["wmi"]
    model_year_code = sections["model_year_code"]
    vds = sections["vds"]

    manufacturer_info = _resolve_wmi(wmi)
    model_years = _resolve_model_year(model_year_code, vds)
    body_class = _resolve_body_class(vds)

    vehicle_info = {
        "wmi": wmi,
        "manufacturer": manufacturer_info.get("manufacturer"),
        "country": manufacturer_info.get("country"),
        "model_years": model_years,
        "plant_code": sections["plant_code"],
        "body_class": body_class,
        "sequential_number": sections["sequential_number"],
        "is_ev": _detect_ev(wmi, vds),
        "is_fleet": _detect_fleet(sections.get("sequential_number", ""), sections.get("plant_code")),
    }

    confidence = _calculate_confidence(parsed["validation"], manufacturer_info, model_years)

    return {
        "vin": parsed["normalized"],
        "decoded": True,
        "validation": parsed["validation"],
        "vehicle_info": vehicle_info,
        "confidence": confidence,
        "decode_source": "structure_only",
    }


def _resolve_wmi(wmi: str) -> dict:
    """Look up WMI in the registry."""
    if wmi in WMI_REGISTRY:
        return WMI_REGISTRY[wmi]

    # Try first 2 characters for broader manufacturer match
    wmi_2 = wmi[:2]
    for key, value in WMI_REGISTRY.items():
        if key[:2] == wmi_2:
            return {**value, "match_type": "partial"}

    return {"manufacturer": "Unknown", "country": _country_from_first_char(wmi[0])}


def _country_from_first_char(char: str) -> str:
    """Derive country/region from first VIN character."""
    mapping = {
        "1": "United States", "4": "United States", "5": "United States",
        "2": "Canada",
        "3": "Mexico",
        "J": "Japan",
        "K": "South Korea",
        "L": "China",
        "S": "United Kingdom",
        "W": "Germany",
        "Y": "Sweden/Finland",
        "Z": "Italy",
        "6": "Australia",
        "7": "New Zealand/United States",
        "8": "Argentina",
        "9": "Brazil",
    }
    return mapping.get(char, "Unknown")


def _resolve_model_year(year_code: str | None, vds: str) -> list[int]:
    """Resolve model year from position 10 code.

    Returns a list because the 30-year cycle means one code maps to two years.
    Position 7 of the VIN (vds[4] since VDS is positions 4-8) can disambiguate.
    """
    if not year_code or year_code not in YEAR_CODES:
        return []

    years = YEAR_CODES[year_code]

    if len(vds) >= 4:
        seventh_char = vds[3]
        # Per VIN standard: position 7 (VDS char 4) being numeric indicates
        # the earlier year in the 30-year cycle; alphabetic indicates the later
        if seventh_char.isdigit():
            return [years[0]]
        else:
            return [years[1]] if len(years) > 1 else years

    return years


def _resolve_body_class(vds: str) -> str | None:
    """Attempt to resolve body class from VDS section."""
    if len(vds) >= 2:
        body_char = vds[1]
        return BODY_CLASSES.get(body_char)
    return None


def _detect_ev(wmi: str, vds: str) -> bool:
    """Detect if the VIN likely represents an electric vehicle."""
    ev_wmis = {"5YJ", "5YK", "7A4"}
    if wmi in ev_wmis:
        return True

    if len(vds) >= 3 and vds[2] in ("E", "e"):
        return True

    return False


def _detect_fleet(sequential: str | None, plant_code: str | None = None) -> bool:
    """Detect fleet/rental indicators from sequential number or plant code patterns."""
    if sequential and (sequential.startswith("F") or sequential.startswith("R")):
        return True
    if plant_code and plant_code in ("F", "R"):
        return True
    return False


def _calculate_confidence(validation: dict, manufacturer_info: dict, model_years: list) -> str:
    """Calculate decode confidence level."""
    score = 0

    if validation["valid"]:
        score += 1

    if manufacturer_info.get("manufacturer") != "Unknown":
        score += 1
    if manufacturer_info.get("match_type") != "partial":
        score += 1
    if model_years:
        score += 1
    if len(model_years) == 1:
        score += 1

    if score >= 4:
        return "high"
    elif score >= 2:
        return "medium"
    return "low"
