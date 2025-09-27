#!/bin/bash

echo "🧪 Testing Mistral:7b-instruct with E-commerce Queries"
echo "======================================================="

# Test 1: Category Count
echo ""
echo "Test 1: How many categories do I have?"
echo "---------------------------------------"
curl -s -X POST http://localhost:8000/api/ask/optimized \
  -H "Content-Type: application/json" \
  -d '{"question": "How many categories do I have?", "shop_id": 10}' | \
  python3 -m json.tool | grep -E "(answer|collection|method)" | head -5

# Test 2: Product List
echo ""
echo "Test 2: Provide me a list of 5 products"
echo "----------------------------------------"
curl -s -X POST http://localhost:8000/api/ask/optimized \
  -H "Content-Type: application/json" \
  -d '{"question": "provide me a list of 5 products", "shop_id": 10}' | \
  python3 -m json.tool | grep -E "(answer|collection|method)" | head -5

# Test 3: Total Revenue
echo ""
echo "Test 3: What is my total revenue?"
echo "----------------------------------"
curl -s -X POST http://localhost:8000/api/ask/optimized \
  -H "Content-Type: application/json" \
  -d '{"question": "what is my total revenue?", "shop_id": 10}' | \
  python3 -m json.tool | grep -E "(answer|collection|method)" | head -5

# Test 4: Order Count
echo ""
echo "Test 4: How many orders do I have?"
echo "-----------------------------------"
curl -s -X POST http://localhost:8000/api/ask/optimized \
  -H "Content-Type: application/json" \
  -d '{"question": "how many orders do I have?", "shop_id": 10}' | \
  python3 -m json.tool | grep -E "(answer|collection|method)" | head -5

echo ""
echo "======================================================="
echo "✅ Testing Complete!"