#!/usr/bin/env python3
"""Test script for sales report optimization."""

import asyncio
import time
import httpx
from typing import Dict, Any


async def test_sales_report(endpoint: str = "http://localhost:8000"):
    """Test sales report queries with the optimized endpoint."""

    # Test queries
    test_queries = [
        {
            "question": "provide me a sales report for this month",
            "shop_id": 10
        },
        {
            "question": "quick sales summary",
            "shop_id": 10
        },
        {
            "question": "total revenue last 7 days",
            "shop_id": 10
        },
        {
            "question": "sales report for today",
            "shop_id": 10
        },
        {
            "question": "top selling products this week",
            "shop_id": 10
        }
    ]

    async with httpx.AsyncClient(timeout=30.0) as client:
        print("Testing Sales Report Optimization\n" + "="*50)

        for i, query_data in enumerate(test_queries, 1):
            print(f"\nTest {i}: {query_data['question']}")
            print("-" * 40)

            start = time.time()

            try:
                # Test optimized endpoint
                response = await client.post(
                    f"{endpoint}/api/ask/optimized",
                    json=query_data
                )

                duration = time.time() - start
                result = response.json()

                if result.get("success"):
                    print(f"✓ Success in {duration:.2f}s")
                    print(f"  Method: {result.get('metadata', {}).get('method', 'unknown')}")
                    print(f"  Answer preview: {result['answer'][:100]}...")

                    # Check if it was handled by timeout fallback
                    if result.get('metadata', {}).get('method') == 'timeout_fallback':
                        print("  ⚠️ Query timed out - used fallback response")
                    elif result.get('metadata', {}).get('optimized'):
                        print("  ✓ Used optimized sales handler")
                    elif result.get('metadata', {}).get('cached'):
                        print("  ✓ Served from cache")
                else:
                    print(f"✗ Failed in {duration:.2f}s")
                    print(f"  Error: {result.get('error', 'Unknown error')}")
                    if 'timeout' in str(result.get('answer', '')).lower():
                        print("  ⚠️ Query timed out")

            except httpx.TimeoutException:
                print(f"✗ HTTP timeout after 30s")
            except Exception as e:
                print(f"✗ Error: {e}")

        # Test caching
        print("\n\nTesting Cache Performance\n" + "="*50)

        cache_query = {
            "question": "quick sales summary",
            "shop_id": 10
        }

        # First call (should populate cache)
        print("First call (populating cache)...")
        start = time.time()
        response = await client.post(
            f"{endpoint}/api/ask/optimized",
            json=cache_query
        )
        first_duration = time.time() - start
        result = response.json()
        print(f"  Duration: {first_duration:.3f}s")
        print(f"  Cached: {result.get('metadata', {}).get('cached', False)}")

        # Second call (should be from cache)
        print("\nSecond call (from cache)...")
        start = time.time()
        response = await client.post(
            f"{endpoint}/api/ask/optimized",
            json=cache_query
        )
        second_duration = time.time() - start
        result = response.json()
        print(f"  Duration: {second_duration:.3f}s")
        print(f"  Cached: {result.get('metadata', {}).get('cached', False)}")

        if second_duration < first_duration * 0.1:
            print("  ✓ Cache is working! Second call was >10x faster")
        else:
            print("  ⚠️ Cache might not be working properly")

        # Get cache stats
        print("\nCache Statistics:")
        response = await client.get(f"{endpoint}/api/cache/stats")
        stats = response.json()
        if stats.get("success"):
            cache_stats = stats.get("stats", {})
            print(f"  Total entries: {cache_stats.get('total_entries', 0)}")
            print(f"  Total size: {cache_stats.get('total_size', 0)} bytes")
            print(f"  Hit rate: {cache_stats.get('hit_rate', 0):.1%}")


async def test_timeout_behavior(endpoint: str = "http://localhost:8000"):
    """Test timeout behavior with complex queries."""

    print("\n\nTesting Timeout Behavior\n" + "="*50)

    # Create a very complex query that might timeout
    complex_query = {
        "question": "Generate a detailed sales report with daily breakdown, top products, customer analysis, and revenue trends for the last 6 months",
        "shop_id": 10
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        print("Testing complex query that might timeout...")
        start = time.time()

        response = await client.post(
            f"{endpoint}/api/ask/optimized",
            json=complex_query
        )

        duration = time.time() - start
        result = response.json()

        print(f"Response received in {duration:.2f}s")

        if "timeout" in str(result.get("answer", "")).lower():
            print("✓ Query timed out gracefully")
            print(f"  Fallback message: {result['answer'][:200]}...")
        elif result.get("success"):
            print("✓ Query completed successfully")
            print(f"  Results: {len(result.get('results', []))} items")
        else:
            print("✗ Query failed")
            print(f"  Error: {result.get('error', 'Unknown')}")


async def main():
    """Run all tests."""
    endpoint = "http://localhost:8000"

    print("\n🚀 Starting Sales Report Optimization Tests\n")

    # Check if API is running
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(f"{endpoint}/api/health")
            health = response.json()
            if health.get("status") == "healthy":
                print("✓ API is healthy\n")
            else:
                print("⚠️ API health check failed:", health)
                return
        except Exception as e:
            print(f"✗ Cannot connect to API at {endpoint}")
            print(f"  Error: {e}")
            print("\nMake sure the API is running with:")
            print("  python -m app.main")
            return

    # Run tests
    await test_sales_report(endpoint)
    await test_timeout_behavior(endpoint)

    print("\n\n✅ All tests completed!")
    print("\nRecommendations:")
    print("1. For slow queries, use date ranges (e.g., 'last 7 days')")
    print("2. Use 'quick sales summary' for fast overview")
    print("3. Cache is automatically used for repeated queries")


if __name__ == "__main__":
    asyncio.run(main())