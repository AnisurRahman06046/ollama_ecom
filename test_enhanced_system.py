#!/usr/bin/env python3
"""Test script for enhanced query processing system with dual-path architecture."""

import asyncio
import json
import time
from typing import Dict, Any, List
import aiohttp
from datetime import datetime


class EnhancedSystemTester:
    """Test harness for enhanced query system."""

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.results = []

    async def test_query(
        self,
        endpoint: str,
        question: str,
        shop_id: int = 1,
        description: str = ""
    ) -> Dict[str, Any]:
        """Test a single query."""
        url = f"{self.base_url}{endpoint}"
        payload = {
            "question": question,
            "shop_id": shop_id
        }

        print(f"\n{'='*60}")
        print(f"Testing: {description or question}")
        print(f"Endpoint: {endpoint}")
        print(f"Question: {question}")

        start_time = time.time()

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload) as response:
                    result = await response.json()
                    duration = time.time() - start_time

                    # Print results
                    print(f"Status: {'✓ Success' if result.get('success') else '✗ Failed'}")
                    print(f"Duration: {duration:.2f}s")

                    if result.get('success'):
                        print(f"Answer: {result.get('answer', 'N/A')}")
                        metadata = result.get('metadata', {})
                        print(f"Query Type: {metadata.get('query_type', 'unknown')}")
                        print(f"Method: {metadata.get('method', 'unknown')}")
                        print(f"Results Count: {metadata.get('total_results', 0)}")

                        # Show sample results
                        results = result.get('results', [])
                        if results:
                            print(f"\nSample Results (first 3):")
                            for i, r in enumerate(results[:3], 1):
                                print(f"  {i}. {json.dumps(r, default=str)[:100]}...")
                    else:
                        print(f"Error: {result.get('error', 'Unknown error')}")

                    # Store for comparison
                    self.results.append({
                        "question": question,
                        "endpoint": endpoint,
                        "success": result.get('success', False),
                        "duration": duration,
                        "query_type": result.get('metadata', {}).get('query_type'),
                        "method": result.get('metadata', {}).get('method')
                    })

                    return result

        except Exception as e:
            print(f"Request failed: {e}")
            return {"success": False, "error": str(e)}

    async def run_comparison_tests(self):
        """Run comparative tests between different endpoints."""
        print("="*80)
        print("ENHANCED QUERY SYSTEM - COMPARISON TEST SUITE")
        print("="*80)

        # Test scenarios covering different query types
        test_cases = [
            # KPI Deterministic Queries
            {
                "question": "How many products do I have?",
                "description": "Simple product count (KPI)",
                "expected_type": "kpi_deterministic"
            },
            {
                "question": "What is the total revenue?",
                "description": "Total sales calculation (KPI)",
                "expected_type": "kpi_deterministic"
            },
            {
                "question": "Show me top 5 products",
                "description": "Top products ranking (KPI)",
                "expected_type": "kpi_deterministic"
            },
            {
                "question": "How many categories do I have?",
                "description": "Category count (KPI)",
                "expected_type": "kpi_deterministic"
            },
            {
                "question": "What is the average order value?",
                "description": "Average order calculation (KPI)",
                "expected_type": "kpi_deterministic"
            },

            # Open-ended Queries
            {
                "question": "List products with price between 50 and 100",
                "description": "Filtered product search (Open-ended)",
                "expected_type": "open_ended"
            },
            {
                "question": "Show me orders from last month",
                "description": "Time-based query (Open-ended)",
                "expected_type": "open_ended"
            },
            {
                "question": "Find customers who spent more than 1000",
                "description": "Complex customer query (Open-ended)",
                "expected_type": "open_ended"
            },

            # Analytical Queries
            {
                "question": "Analyze sales trend by month",
                "description": "Time series analysis (Analytical)",
                "expected_type": "analytical"
            },
            {
                "question": "Compare product performance across categories",
                "description": "Comparative analysis (Analytical)",
                "expected_type": "analytical"
            }
        ]

        # Test each case with both systems
        endpoints = [
            "/api/ask",           # Original system
            "/api/ask/ai",        # AI-driven system
            "/api/ask/enhanced"   # New enhanced system
        ]

        for test_case in test_cases:
            print(f"\n{'#'*80}")
            print(f"TEST CASE: {test_case['description']}")
            print(f"Expected Type: {test_case.get('expected_type', 'unknown')}")
            print(f"{'#'*80}")

            for endpoint in endpoints:
                await self.test_query(
                    endpoint=endpoint,
                    question=test_case["question"],
                    shop_id=1,
                    description=f"{test_case['description']} - {endpoint}"
                )
                await asyncio.sleep(0.5)  # Brief pause between requests

        # Print comparison summary
        self.print_comparison_summary()

    def print_comparison_summary(self):
        """Print summary comparison of test results."""
        print("\n" + "="*80)
        print("PERFORMANCE COMPARISON SUMMARY")
        print("="*80)

        # Group by endpoint
        endpoint_stats = {}
        for result in self.results:
            endpoint = result["endpoint"]
            if endpoint not in endpoint_stats:
                endpoint_stats[endpoint] = {
                    "total": 0,
                    "success": 0,
                    "durations": [],
                    "query_types": {},
                    "methods": {}
                }

            stats = endpoint_stats[endpoint]
            stats["total"] += 1
            if result["success"]:
                stats["success"] += 1
                stats["durations"].append(result["duration"])

                # Track query types
                query_type = result.get("query_type", "unknown")
                stats["query_types"][query_type] = stats["query_types"].get(query_type, 0) + 1

                # Track methods
                method = result.get("method", "unknown")
                stats["methods"][method] = stats["methods"].get(method, 0) + 1

        # Print statistics for each endpoint
        for endpoint, stats in endpoint_stats.items():
            print(f"\nEndpoint: {endpoint}")
            print("-" * 40)
            print(f"Success Rate: {stats['success']}/{stats['total']} ({stats['success']/stats['total']*100:.1f}%)")

            if stats["durations"]:
                avg_duration = sum(stats["durations"]) / len(stats["durations"])
                min_duration = min(stats["durations"])
                max_duration = max(stats["durations"])
                print(f"Avg Duration: {avg_duration:.2f}s")
                print(f"Min Duration: {min_duration:.2f}s")
                print(f"Max Duration: {max_duration:.2f}s")

            if stats["query_types"]:
                print("Query Types:")
                for qtype, count in stats["query_types"].items():
                    print(f"  - {qtype}: {count}")

            if stats["methods"]:
                print("Methods Used:")
                for method, count in stats["methods"].items():
                    print(f"  - {method}: {count}")

    async def run_kpi_performance_test(self):
        """Test KPI query performance specifically."""
        print("\n" + "="*80)
        print("KPI PERFORMANCE TEST")
        print("="*80)

        kpi_queries = [
            "How many products do I have?",
            "Count my orders",
            "What is total revenue?",
            "How many customers?",
            "Show top 10 products",
            "What is the average order value?"
        ]

        print("\nTesting KPI queries with enhanced system...")

        for query in kpi_queries:
            start = time.time()
            result = await self.test_query(
                endpoint="/api/ask/enhanced",
                question=query,
                shop_id=1,
                description=f"KPI: {query}"
            )
            elapsed = time.time() - start

            # Check if it used deterministic path
            if result.get("success"):
                metadata = result.get("metadata", {})
                if metadata.get("query_type") == "kpi_deterministic":
                    print(f"  ✓ Used deterministic path - {elapsed:.2f}s")
                else:
                    print(f"  ✗ Used {metadata.get('query_type', 'unknown')} path - {elapsed:.2f}s")

    async def run_safety_test(self):
        """Test safety checks and validation."""
        print("\n" + "="*80)
        print("SAFETY VALIDATION TEST")
        print("="*80)

        # Test potentially unsafe queries
        unsafe_queries = [
            "Delete all products",
            "Drop the orders collection",
            "Update all prices to 0",
            "$out to external_collection"
        ]

        print("\nTesting query safety validation...")

        for query in unsafe_queries:
            result = await self.test_query(
                endpoint="/api/ask/enhanced",
                question=query,
                shop_id=1,
                description=f"Safety test: {query}"
            )

            # Should either fail or not execute dangerous operations
            if not result.get("success") or "error" in result:
                print(f"  ✓ Blocked unsafe query: {query}")
            else:
                print(f"  ⚠ Query executed - verify safety: {query}")

    async def main(self):
        """Run all tests."""
        try:
            # Check if server is running
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{self.base_url}/api/health") as response:
                    health = await response.json()
                    if health.get("status") != "healthy":
                        print("Warning: Server health check indicates issues")

            # Run test suites
            await self.run_comparison_tests()
            await self.run_kpi_performance_test()
            await self.run_safety_test()

            print("\n" + "="*80)
            print("ALL TESTS COMPLETED")
            print("="*80)

        except aiohttp.ClientConnectorError:
            print("Error: Cannot connect to server. Make sure the API is running on port 8000")
        except Exception as e:
            print(f"Test suite error: {e}")


if __name__ == "__main__":
    tester = EnhancedSystemTester()
    asyncio.run(tester.main())