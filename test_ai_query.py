#!/usr/bin/env python3
"""Test the clean AI-driven query builder."""

import asyncio
import httpx
import json


async def test_query(endpoint: str, question: str, shop_id: int = 10):
    """Test a query against the specified endpoint."""
    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"http://localhost:8000{endpoint}",
            json={"question": question, "shop_id": shop_id}
        )
        return response.json()


async def main():
    print("🤖 Testing AI-Driven Query Builder\n" + "="*50)

    test_cases = [
        {
            "question": "how many categories do I have?",
            "expected_answer_contains": "categories"
        },
        {
            "question": "provide me a list of 5 products",
            "expected_answer_contains": "products"
        },
        {
            "question": "what is my total revenue?",
            "expected_answer_contains": "$"
        },
        {
            "question": "show me 3 most recent orders",
            "expected_answer_contains": "orders"
        },
        {
            "question": "count all active products",
            "expected_answer_contains": "active"
        }
    ]

    # Test both endpoints
    endpoints = ["/api/ask/optimized", "/api/ask/ai"]

    for endpoint in endpoints:
        print(f"\n\nTesting endpoint: {endpoint}")
        print("-"*50)

        for test in test_cases:
            question = test["question"]
            print(f"\n📝 Question: {question}")

            try:
                result = await test_query(endpoint, question)

                if result.get("success"):
                    answer = result.get("answer", "")
                    print(f"✅ Success")
                    print(f"   Answer: {answer}")

                    # Check if answer has placeholders
                    if "{" in answer and "}" in answer:
                        print(f"   ⚠️ WARNING: Answer contains unresolved placeholders!")

                    # Check if expected content is in answer
                    if test.get("expected_answer_contains"):
                        if test["expected_answer_contains"].lower() in answer.lower():
                            print(f"   ✓ Contains expected: '{test['expected_answer_contains']}'")
                        else:
                            print(f"   ✗ Missing expected: '{test['expected_answer_contains']}'")

                    # Show metadata
                    metadata = result.get("metadata", {})
                    print(f"   Method: {metadata.get('method', 'unknown')}")
                    print(f"   Duration: {metadata.get('duration', 0):.2f}s")
                    print(f"   Results: {metadata.get('total_results', 0)}")

                else:
                    print(f"❌ Failed")
                    print(f"   Error: {result.get('error', 'Unknown error')}")

            except Exception as e:
                print(f"❌ Exception: {e}")

    # Special test for proper value replacement
    print("\n\n" + "="*50)
    print("Testing Value Replacement")
    print("-"*50)

    result = await test_query("/api/ask/ai", "how many categories do I have?")
    answer = result.get("answer", "")

    print(f"Question: how many categories do I have?")
    print(f"Answer: {answer}")

    if "{count}" in answer:
        print("❌ FAILED: Placeholder {count} not replaced with actual value")
    elif "141" in answer or any(char.isdigit() for char in answer):
        print("✅ SUCCESS: Answer contains actual numeric value")
    else:
        print("⚠️ WARNING: Answer doesn't contain any numbers")

    # Show the actual results to verify
    if result.get("results"):
        print(f"Actual results: {json.dumps(result['results'], indent=2)}")


if __name__ == "__main__":
    asyncio.run(main())