# Integration Guide — For RapidForge

This document describes how to replace each mock backend with a real service. Each swap is independent — replace one at a time while others remain mocked.

## Interface Contracts

Each backend Lambda has a fixed interface contract. When replacing a mock with a real implementation, the new Lambda must accept the same input and return the same output shape.

### Backend 1: NHTSA vPIC

**Input:**
```json
{"vin": "1FAHP3F29CL123456"}
```

**Output (success):**
```json
{
  "statusCode": 200,
  "body": "{\"vin\":\"...\",\"year\":2022,\"make\":\"Ford\",\"model\":\"Mustang\",\"body_class\":\"Coupe\",\"engine_cylinders\":8,\"engine_displacement\":\"5.0L V8\",\"drive_type\":\"RWD\",\"fuel_type\":\"Gasoline\",\"plant_city\":\"Detroit\",\"plant_country\":\"United States\",\"source\":\"nhtsa_vpic\"}"
}
```

**Output (failure):**
```json
{
  "statusCode": 503,
  "body": "{\"error\":\"NHTSA_UNAVAILABLE\",\"message\":\"...\"}"
}
```

**Real implementation notes:**
- Call NHTSA vPIC API: `https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVin/{vin}?format=json`
- Map NHTSA response fields to the output contract above
- Implement circuit breaker: if 3 consecutive failures within 60 seconds, open circuit for 30 seconds
- Timeout: 3 seconds (real NHTSA averages 800ms-2.5s)

---

### Backend 2: Trim/Package DB

**Input:**
```json
{"year": 2022, "make": "Ford", "model": "Mustang"}
```

**Output (success):**
```json
{
  "statusCode": 200,
  "body": "{\"year\":2022,\"make\":\"Ford\",\"model\":\"Mustang\",\"trim_level\":\"Premium\",\"option_packages\":[...],\"standard_features\":[...],\"msrp\":42000,\"transmission\":\"10-Speed Automatic\",\"interior_color_options\":[...],\"exterior_color_options\":[...],\"source\":\"trim_package\"}"
}
```

**Real implementation notes:**
- Query the existing RDS PostgreSQL trim database
- Or: migrate trim data to DynamoDB for serverless access (recommended)
- Export script: `SELECT * FROM trims WHERE year=$1 AND make=$2 AND model=$3`
- This backend should never fail (internal data) — no circuit breaker needed

---

### Backend 3: Recall/Safety

**Input:**
```json
{"year": 2022, "make": "Ford", "model": "Mustang"}
```

**Output (success):**
```json
{
  "statusCode": 200,
  "body": "{\"year\":2022,\"make\":\"Ford\",\"model\":\"Mustang\",\"open_recalls\":[{\"campaign_number\":\"...\",\"component\":\"...\",\"summary\":\"...\",\"remedy\":\"...\"}],\"recall_count\":1,\"safety_ratings\":{\"overall\":4,\"frontal_crash\":4,\"side_crash\":5,\"rollover\":3},\"source\":\"recall_safety\"}"
}
```

**Real implementation notes:**
- NHTSA Recalls API: `https://api.nhtsa.gov/recalls/recallsByVehicle?make={make}&model={model}&modelYear={year}`
- Safety ratings API: `https://api.nhtsa.gov/SafetyRatings/modelyear/{year}/make/{make}/model/{model}`
- Implement circuit breaker (same as Backend 1)

---

### Backend 4: Market Valuation

**Input:**
```json
{"year": 2022, "make": "Ford", "model": "Mustang", "mileage": 45000, "condition": "good"}
```

**Output (success):**
```json
{
  "statusCode": 200,
  "body": "{\"year\":2022,\"make\":\"Ford\",\"model\":\"Mustang\",\"mileage\":45000,\"condition\":\"good\",\"wholesale_value\":28500,\"retail_value\":34200,\"trade_in_value\":29800,\"price_trend\":\"stable\",\"days_on_market_avg\":32,\"demand_score\":0.7,\"source\":\"market_valuation\"}"
}
```

**Real implementation notes:**
- Connect to your existing valuation model/service
- If no internal service exists, consider a third-party API (KBB, Black Book, J.D. Power)
- This backend should be highly available (internal pricing model)

---

## Swap Process (Per Backend)

1. **Create new Lambda** with the real implementation following the contract above
2. **Run the test harness** against the new Lambda: `pytest tests/integration/ -k "backend_name"`
3. **Update the Step Functions state machine** to point to the new Lambda ARN
4. **Deploy**: `cdk deploy`
5. **Validate**: run full integration test suite, check CloudWatch dashboard

Repeat for each backend independently.

## Production Cutover (After All Backends Are Real)

1. Deploy the full stack to the production account
2. Configure API Gateway with a weighted routing stage:
   - Start: 5% to new stack, 95% to existing EC2 monolith
   - Monitor error rate and latency in CloudWatch
   - Increase: 25% → 50% → 100% over 2-4 weeks
3. Decommission EC2 fleet after 30-day parallel-run confirms stability

## Validation

The test harness at `tests/` validates each backend independently:
- Does it accept the expected input?
- Does it return the expected output shape?
- Does it handle errors gracefully?
- Does the orchestrator aggregate correctly when one backend fails?

Run after each swap: `python3 -m pytest tests/ -v`
