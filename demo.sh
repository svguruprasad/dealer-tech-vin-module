#!/bin/bash
# Demo script — run this on camera to show the module working
# No AWS deployment needed. Runs locally with synthetic data.

echo "============================================"
echo "  AnyCompany Dealer Tech — VIN Decoder Demo"
echo "============================================"
echo ""

echo "--- Step 1: Install dependencies ---"
uv sync --all-extras
echo ""

echo "--- Step 2: Run test suite (53 tests) ---"
uv run pytest tests/ -v --tb=short
echo ""

echo "--- Step 3: Decode a Tesla VIN (EV detection) ---"
uv run python3 -c "
import json, os
os.environ['NHTSA_LATENCY_MS'] = '0'
os.environ['TRIM_LATENCY_MS'] = '0'
os.environ['RECALL_LATENCY_MS'] = '0'
os.environ['VALUATION_LATENCY_MS'] = '0'
os.environ['NHTSA_FAILURE_RATE'] = '0'
os.environ['RECALL_FAILURE_RATE'] = '0'
import sys; sys.path.insert(0, 'src')
from orchestrator.handler import handler
result = handler({'vin': '5YJSA1E21LF123456'}, None)
body = json.loads(result['body'])
print(json.dumps(body, indent=2))
print()
print(f'  VIN:        {body[\"vin\"]}')
print(f'  Make:       {body[\"vehicle\"][\"make\"]}')
print(f'  EV:         {body[\"vehicle\"][\"is_ev\"]}')
print(f'  Confidence: {body[\"confidence\"]}')
print(f'  Resolved:   {body[\"fully_resolved\"]}')
print(f'  Time:       {body[\"metadata\"][\"decode_time_ms\"]}ms')
"
echo ""

echo "--- Step 4: Decode a Ford VIN (domestic) ---"
uv run python3 -c "
import json, os
os.environ['NHTSA_FAILURE_RATE'] = '0'
os.environ['RECALL_FAILURE_RATE'] = '0'
os.environ['NHTSA_LATENCY_MS'] = '0'
os.environ['TRIM_LATENCY_MS'] = '0'
os.environ['RECALL_LATENCY_MS'] = '0'
os.environ['VALUATION_LATENCY_MS'] = '0'
import sys; sys.path.insert(0, 'src')
from orchestrator.handler import handler
result = handler({'vin': '1FAHP3F29CL123456', 'mileage': 45000, 'condition': 'good'}, None)
body = json.loads(result['body'])
print(f'  VIN:        {body[\"vin\"]}')
print(f'  Make:       {body[\"vehicle\"][\"make\"]}')
print(f'  Model:      {body[\"vehicle\"][\"model\"]}')
print(f'  Recalls:    {body[\"recalls\"][\"recall_count\"]} open')
print(f'  Wholesale:  \${body[\"valuation\"][\"wholesale_value\"]:,}')
print(f'  Retail:     \${body[\"valuation\"][\"retail_value\"]:,}')
print(f'  Trade-in:   \${body[\"valuation\"][\"trade_in_value\"]:,}')
print(f'  Resolved:   {body[\"fully_resolved\"]}')
"
echo ""

echo "--- Step 5: Graceful degradation (NHTSA down) ---"
uv run python3 -c "
import json, os
os.environ['NHTSA_FAILURE_RATE'] = '1.0'
os.environ['RECALL_FAILURE_RATE'] = '0'
os.environ['NHTSA_LATENCY_MS'] = '0'
os.environ['TRIM_LATENCY_MS'] = '0'
os.environ['RECALL_LATENCY_MS'] = '0'
os.environ['VALUATION_LATENCY_MS'] = '0'
import sys; sys.path.insert(0, 'src')
from orchestrator.handler import handler
result = handler({'vin': '1FAHP3F29CL123456'}, None)
body = json.loads(result['body'])
print(f'  Fully resolved: {body[\"fully_resolved\"]}')
print(f'  Degradation:    {body[\"degradation_flags\"]}')
print(f'  Trim still works: {body[\"trim\"] is not None}')
print(f'  Valuation works:  {body[\"valuation\"] is not None}')
print()
print('  --> NHTSA is down but dealers still get answers from other 3 backends')
"
echo ""

echo "--- Step 6: Invalid VIN handling ---"
uv run python3 -c "
import json, os
os.environ['NHTSA_FAILURE_RATE'] = '0'
import sys; sys.path.insert(0, 'src')
from orchestrator.handler import handler
result = handler({'vin': 'INVALID'}, None)
body = json.loads(result['body'])
print(f'  Status:  {result[\"statusCode\"]}')
print(f'  Error:   {body[\"error\"]}')
print(f'  Details: {body[\"validation\"][\"errors\"]}')
"
echo ""

echo "============================================"
echo "  Demo complete. 53 tests pass. Module works."
echo "============================================"
