#!/usr/bin/env python3
"""Simple batch test for all endpoints."""

import asyncio
import httpx
import json


async def test_endpoint(endpoint: str, question: str, shop_id: int = 10):
    """Test a single endpoint with a question."""
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            response = await client.post(
                f"http://localhost:8000{endpoint}",
                json={"question": question, "shop_id": shop_id}
            )
            return response.json()
        except Exception as e:
            return {"success": False, "error": str(e)}


async def main():
    """Run batch tests."""
    test_questions = [
        "how many products do I have?",
        "provide me a list of 5 products",
        "how many categories do I have?",
        "what is my total revenue?",
        "show me recent orders"
    ]

    endpoints = [
        "/api/ask",
        "/api/ask/optimized",
        "/api/ask/ai"
    ]

    print("🧪 Batch Testing All Endpoints")
    print("=" * 80)

    for endpoint in endpoints:
        print(f"\n\n📍 Testing endpoint: {endpoint}")
        print("-" * 80)

        for question in test_questions:
            print(f"\n❓ Question: {question}")

            result = await test_endpoint(endpoint, question)

            if result.get("success"):
                answer = result.get("answer", "")
                metadata = result.get("metadata", {})

                # Truncate long answers
                if len(answer) > 100:
                    answer = answer[:97] + "..."

                print(f"✅ Answer: {answer}")

                # Check for issues
                if "{" in answer and "}" in answer:
                    print("   ⚠️  Has placeholders!")

                print(f"   📊 Method: {metadata.get('method', 'unknown')}, Duration: {metadata.get('duration', 0):.1f}s, Results: {metadata.get('total_results', 0)}")

            else:
                error = result.get("error", result.get("answer", "Unknown error"))
                if len(error) > 100:
                    error = error[:97] + "..."
                print(f"❌ Error: {error}")

    print("\n" + "=" * 80)
    print("✅ Testing Complete!")
    print("\n📝 Summary:")
    print("- /api/ask           : Original endpoint (uses full query processor)")
    print("- /api/ask/optimized : Has templates + LLM fallback")
    print("- /api/ask/ai        : Pure AI-driven (no templates)")


if __name__ == "__main__":
    asyncio.run(main())