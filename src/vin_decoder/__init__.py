"""VIN Decoder module — parses, validates, and decodes 17-character VINs."""

from .parser import parse_vin
from .validator import validate_vin, validate_check_digit
from .decoder import decode_vin_structure

__all__ = ["parse_vin", "validate_vin", "validate_check_digit", "decode_vin_structure"]
