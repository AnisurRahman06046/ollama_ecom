#!/usr/bin/env python3
"""Test script to verify LLM timeout issues are fixed."""

import asyncio
import time
import httpx


async def test_query(question: str, shop_id: int = 10):
    """Test a single query."""
    async with httpx.AsyncClient(timeout=120.0) as client:
        print(f"\n{'='*50}")
        print(f"Testing: {question}")
        print(f"{'='*50}")

        start = time.time()

        try:
            response = await client.post(
                "http://localhost:8000/api/ask/optimized",
                json={"question": question, "shop_id": shop_id}
            )

            duration = time.time() - start
            result = response.json()

            print(f"✓ Response in {duration:.2f}s")
            print(f"  Method: {result.get('metadata', {}).get('method', 'unknown')}")
            print(f"  Success: {result.get('success', False)}")

            if result.get('success'):
                print(f"  Answer: {result.get('answer', '')[:100]}...")
                print(f"  Results: {len(result.get('results', []))} items")
            else:
                print(f"  Error: {result.get('error', 'Unknown error')}")

            # Check if it was a timeout
            if "timeout" in str(result.get('answer', '')).lower():
                print("  ⚠️ TIMEOUT OCCURRED - LLM took too long")
            elif result.get('metadata', {}).get('method') == 'timeout_fallback':
                print("  ⚠️ Used timeout fallback - but got results!")

            return result

        except httpx.TimeoutException:
            print(f"✗ HTTP timeout after {time.time() - start:.2f}s")
            return None
        except Exception as e:
            print(f"✗ Error: {e}")
            return None


async def main():
    """Run tests."""
    print("\n🚀 Testing LLM Timeout Fixes\n")

    # Test queries that were timing out
    test_queries = [
        "provide me a list of 5 products",
        "show me 10 orders",
        "how many products do I have?",
        "what is my total revenue?",
        "list customers who ordered more than 5 times",  # Complex query
        "show products with price between $50 and $200",  # Filter query
    ]

    results = []
    for query in test_queries:
        result = await test_query(query)
        results.append((query, result))
        await asyncio.sleep(1)  # Small delay between requests

    # Summary
    print(f"\n\n{'='*50}")
    print("SUMMARY")
    print(f"{'='*50}")

    successful = 0
    timed_out = 0
    failed = 0

    for query, result in results:
        if result is None:
            failed += 1
            print(f"✗ {query[:40]:40} - Failed")
        elif "timeout" in str(result.get('answer', '')).lower():
            timed_out += 1
            print(f"⚠️ {query[:40]:40} - Timed out")
        elif result.get('success'):
            successful += 1
            method = result.get('metadata', {}).get('method', 'unknown')
            print(f"✓ {query[:40]:40} - Success ({method})")
        else:
            failed += 1
            print(f"✗ {query[:40]:40} - Error")

    print(f"\nResults: {successful} successful, {timed_out} timed out, {failed} failed")

    if timed_out > 0:
        print("\n⚠️ Some queries are still timing out. Consider:")
        print("  1. Using a smaller/faster LLM model")
        print("  2. Simplifying the prompts further")
        print("  3. Adding more template patterns")
        print("  4. Pre-loading the model in Ollama")


if __name__ == "__main__":
    asyncio.run(main())