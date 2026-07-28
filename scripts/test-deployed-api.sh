#!/bin/bash
# Run this AFTER cdk deploy to test the live API Gateway endpoint.
# Fetches the API URL and key from CloudFormation stack outputs.

set -e

STACK_NAME="VinDecoderStack"

echo "Fetching stack outputs..."
API_URL=$(aws cloudformation describe-stacks --stack-name $STACK_NAME \
  --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text)
API_KEY_ID=$(aws cloudformation describe-stacks --stack-name $STACK_NAME \
  --query "Stacks[0].Outputs[?OutputKey=='ApiKeyId'].OutputValue" --output text)
API_KEY=$(aws apigateway get-api-key --api-key $API_KEY_ID --include-value \
  --query "value" --output text)

echo ""
echo "API URL:  $API_URL"
echo "API Key:  ${API_KEY:0:8}..."
echo ""

echo "=== Test 1: Decode a Tesla VIN (EV) ==="
curl -s -X POST "${API_URL}decode" \
  -H "x-api-key: ${API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{"vin": "5YJSA1E21LF123456"}' | python3 -m json.tool
echo ""

echo "=== Test 2: Decode a Ford VIN with mileage/condition ==="
curl -s -X POST "${API_URL}decode" \
  -H "x-api-key: ${API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{"vin": "1FAHP3F29CL123456", "mileage": 45000, "condition": "good"}' | python3 -m json.tool
echo ""

echo "=== Test 3: Invalid VIN (should return 400) ==="
curl -s -X POST "${API_URL}decode" \
  -H "x-api-key: ${API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{"vin": "INVALID"}' | python3 -m json.tool
echo ""

echo "=== Test 4: GET endpoint ==="
curl -s -X GET "${API_URL}decode/5YJSA1E21LF123456" \
  -H "x-api-key: ${API_KEY}" | python3 -m json.tool
echo ""

echo "=== Test 5: No API key (should return 403) ==="
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" -X POST "${API_URL}decode" \
  -H "Content-Type: application/json" \
  -d '{"vin": "5YJSA1E21LF123456"}')
echo "Response code without API key: $HTTP_CODE (expected: 403)"
echo ""

echo "=== All tests complete ==="
echo ""
echo "Dashboard: https://console.aws.amazon.com/cloudwatch/home#dashboards:name=VinDecoder-Operations"
