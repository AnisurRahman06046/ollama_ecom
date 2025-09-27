#!/bin/bash

# Test Commands for the New Schema-Based System
echo "=========================================="
echo "Testing Schema-Based LLM System"
echo "=========================================="

BASE_URL="http://localhost:8000"

# 1. Check if schema is loaded
echo -e "\n1️⃣ Checking Schema Status..."
curl -s "$BASE_URL/api/schema" | python3 -m json.tool | head -20

# 2. Get available shops
echo -e "\n2️⃣ Getting Available Shops..."
SHOP_RESPONSE=$(curl -s "$BASE_URL/api/shops")
echo "$SHOP_RESPONSE" | python3 -m json.tool | head -15

# Extract first shop_id
SHOP_ID=$(echo "$SHOP_RESPONSE" | python3 -c "import sys, json; data=json.load(sys.stdin); print(data['shops'][0]['id'] if data.get('shops') else 1)")
echo "Using shop_id: $SHOP_ID"

# 3. Test queries with the same API
echo -e "\n3️⃣ Testing Queries (using /api/ask - same as before)..."

echo -e "\n--- Query 1: Count Products ---"
curl -X POST "$BASE_URL/api/ask" \
  -H "Content-Type: application/json" \
  -d "{\"question\": \"How many products do I have?\", \"shop_id\": $SHOP_ID}" \
  -s | python3 -m json.tool | grep -E '"answer"|"question"|"success"|"collection"'

echo -e "\n--- Query 2: Total Sales ---"
curl -X POST "$BASE_URL/api/ask" \
  -H "Content-Type: application/json" \
  -d "{\"question\": \"What is my total sales revenue?\", \"shop_id\": $SHOP_ID}" \
  -s | python3 -m json.tool | grep -E '"answer"|"question"|"success"|"collection"'

echo -e "\n--- Query 3: List Orders ---"
curl -X POST "$BASE_URL/api/ask" \
  -H "Content-Type: application/json" \
  -d "{\"question\": \"Show me 3 recent orders\", \"shop_id\": $SHOP_ID}" \
  -s | python3 -m json.tool | grep -E '"answer"|"question"|"success"|"collection"'

# 4. View formatted schema
echo -e "\n4️⃣ View Schema (first 50 lines)..."
curl -s "$BASE_URL/api/schema" | python3 -c "import sys, json; data=json.load(sys.stdin); print(data.get('formatted', 'No schema')[:2000])"

echo -e "\n=========================================="
echo "✅ Test Complete!"
echo "=========================================="
echo ""
echo "📌 Key Points:"
echo "  • Same API endpoint (/api/ask) - backward compatible"
echo "  • Schema loaded automatically at startup"
echo "  • Natural language answers now generated"
echo "  • Schema stored in memory, not files"
echo ""
echo "🔄 To refresh schema manually:"
echo "  curl -X POST $BASE_URL/api/schema/refresh"
echo ""
echo "📊 To export schema as JSON:"
echo "  curl $BASE_URL/api/schema/export -o schema.json"