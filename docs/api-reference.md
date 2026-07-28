# API Reference

## Base URL

After deployment: `https://<api-id>.execute-api.<region>.amazonaws.com/v1/`

## Authentication

All endpoints require an API key passed in the `x-api-key` header.

## Endpoints

### POST /decode

Decode a VIN with optional mileage and condition for valuation.

**Request:**
```json
{
  "vin": "1FAHP3F29CL123456",
  "mileage": 45000,
  "condition": "good"
}
```

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `vin` | string | Yes | — | 17-character Vehicle Identification Number |
| `mileage` | integer | No | 50000 | Current odometer reading |
| `condition` | string | No | "good" | Vehicle condition: excellent, good, fair, poor |

**Response (200 — Success):**
```json
{
  "vin": "1FAHP3F29CL123456",
  "confidence": "medium",
  "vehicle": {
    "year": 2022,
    "make": "Ford",
    "model": "Mustang",
    "body_class": "Coupe",
    "engine": "5.0L V8",
    "drive_type": "RWD",
    "fuel_type": "Gasoline",
    "is_ev": false
  },
  "trim": {
    "trim_level": "Premium",
    "option_packages": [...],
    "standard_features": [...],
    "msrp": 42000,
    "transmission": "10-Speed Automatic"
  },
  "recalls": {
    "open_recalls": [...],
    "recall_count": 1,
    "safety_ratings": {
      "overall": 4,
      "frontal_crash": 4,
      "side_crash": 5,
      "rollover": 3
    }
  },
  "valuation": {
    "wholesale_value": 28500,
    "retail_value": 34200,
    "trade_in_value": 29800,
    "price_trend": "stable",
    "days_on_market_avg": 32,
    "demand_score": 0.7
  },
  "degradation_flags": [],
  "fully_resolved": true,
  "metadata": {
    "decode_time_ms": 245,
    "cache_hit": false,
    "backends_called": 4,
    "backends_succeeded": 4
  }
}
```

**Response (200 — Partial, with degradation):**
```json
{
  "vin": "1FAHP3F29CL123456",
  "confidence": "medium",
  "vehicle": {
    "year": 2022,
    "make": "Ford",
    "model": "Unknown",
    "body_class": "Sedan",
    "engine": null,
    "drive_type": null,
    "fuel_type": null,
    "is_ev": false
  },
  "trim": {...},
  "recalls": null,
  "valuation": {...},
  "degradation_flags": ["nhtsa_unavailable", "recall_unavailable"],
  "fully_resolved": false,
  "metadata": {
    "decode_time_ms": 312,
    "cache_hit": false,
    "backends_called": 4,
    "backends_succeeded": 2
  }
}
```

**Response (400 — Invalid VIN):**
```json
{
  "error": "DECODE_FAILED",
  "validation": {
    "valid": false,
    "errors": ["Check digit mismatch: position 9 is '5', expected '9'"],
    "warnings": [],
    "normalized_vin": "1FAHP3F25CL123456"
  },
  "message": "VIN could not be decoded from structure"
}
```

### GET /decode/{vin}

Same as POST but VIN is in the path. Mileage and condition use defaults.

**Example:**
```
GET /decode/1FAHP3F29CL123456
```

## Response Fields

### confidence
- `high` — VIN is valid, manufacturer known, single model year resolved
- `medium` — VIN partially resolved, some ambiguity
- `low` — VIN has validation issues, limited decode possible
- `none` — VIN could not be decoded at all

### degradation_flags
Array of strings indicating which backends failed:
- `nhtsa_unavailable` — vehicle specs from structure only
- `trim_unavailable` — no trim/package data
- `recall_unavailable` — no recall/safety data
- `valuation_unavailable` — no market pricing

### metadata.cache_hit
When `true`, the result was served from DynamoDB cache (no backends called). Cache TTL is 30 days.

## Error Codes

| HTTP | Error | Meaning |
|------|-------|---------|
| 400 | `DECODE_FAILED` | VIN too short, invalid characters, or structure unparseable |
| 403 | — | Missing or invalid API key |
| 429 | — | Usage plan quota exceeded (10,000 requests/day) |
| 500 | — | Unexpected internal error |

## Rate Limits

| Limit | Value |
|-------|-------|
| Requests per second | 100 |
| Burst | 50 |
| Daily quota | 10,000 |
