"""
Test suite for production optimizations.
Tests all optimization features before implementation.
"""

import asyncio
import time
import json
from typing import Dict, Any, Optional
import httpx
from datetime import datetime, timedelta


class OptimizationTestSuite:
    """Test suite for validating production optimizations."""

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.client = None
        self.test_shop_id = 10
        self.results = []

    async def setup(self):
        """Setup test client."""
        self.client = httpx.AsyncClient(timeout=120.0)
        print("🔧 Test Suite Initialized")

    async def teardown(self):
        """Cleanup."""
        if self.client:
            await self.client.aclose()

    async def measure_query_time(self, question: str, use_cache: bool = False) -> Dict[str, Any]:
        """Measure query execution time."""
        start_time = time.time()

        payload = {
            "question": question,
            "shop_id": self.test_shop_id,
            "use_cache": use_cache  # For when caching is implemented
        }

        try:
            response = await self.client.post(
                f"{self.base_url}/api/ask",
                json=payload
            )

            elapsed = time.time() - start_time

            if response.status_code == 200:
                data = response.json()
                return {
                    "success": True,
                    "time": elapsed,
                    "answer": data.get("answer", ""),
                    "method": data.get("metadata", {}).get("method", "unknown"),
                    "cached": data.get("metadata", {}).get("cached", False)
                }
            else:
                return {
                    "success": False,
                    "time": elapsed,
                    "error": response.text
                }
        except Exception as e:
            return {
                "success": False,
                "time": time.time() - start_time,
                "error": str(e)
            }

    # ============= TEST 1: SYSTEM PROMPT EFFICIENCY =============
    async def test_system_prompt_efficiency(self):
        """Test if system prompt reduces query time."""
        print("\n📝 TEST 1: System Prompt Efficiency")
        print("-" * 50)

        # Test without system prompt (current implementation)
        print("Testing current implementation (schema in user prompt)...")
        result1 = await self.measure_query_time("How many products do I have?")
        print(f"  ⏱️  Time: {result1['time']:.2f}s")

        # Test with system prompt (after implementation)
        print("Testing with system prompt (when implemented)...")
        # This will use the optimized endpoint when ready
        result2 = await self.measure_query_time("How many orders do I have?")
        print(f"  ⏱️  Time: {result2['time']:.2f}s")

        # Expected: System prompt should be 30-50% faster
        improvement = ((result1['time'] - result2['time']) / result1['time']) * 100 if result1['time'] > 0 else 0

        print(f"\n  📊 Result: {improvement:.1f}% improvement expected")
        self.results.append({
            "test": "system_prompt",
            "baseline": result1['time'],
            "optimized": result2['time'],
            "improvement": improvement
        })

    # ============= TEST 2: SINGLE LLM CALL =============
    async def test_single_llm_call(self):
        """Test single LLM call for pipeline + answer."""
        print("\n🎯 TEST 2: Single LLM Call Optimization")
        print("-" * 50)

        # Current: Two separate LLM calls
        print("Testing current (2 LLM calls)...")
        start = time.time()
        result1 = await self.measure_query_time("What is my total revenue yesterday?")
        current_time = result1['time']

        print(f"  Current approach: {current_time:.2f}s")
        print(f"  Answer: {result1['answer'][:100]}...")

        # Target: Single LLM call (when implemented)
        target_time = current_time * 0.5  # Should be 50% faster
        print(f"\n  🎯 Target: <{target_time:.2f}s with single LLM call")

        self.results.append({
            "test": "single_llm_call",
            "current": current_time,
            "target": target_time,
            "expected_improvement": "50%"
        })

    # ============= TEST 3: TEMPLATE QUERIES =============
    async def test_template_queries(self):
        """Test template-based queries (no LLM)."""
        print("\n⚡ TEST 3: Template Query Performance")
        print("-" * 50)

        template_queries = [
            "How many active products do I have?",
            "What is my total sales today?",
            "How many orders do I have?",
            "Show me total revenue this month"
        ]

        for query in template_queries:
            print(f"\nTesting: '{query}'")

            # Current implementation
            result = await self.measure_query_time(query)
            print(f"  Current: {result['time']:.2f}s")

            # Template should be <1s
            if result['time'] > 1.0:
                print(f"  ⚠️  Should use template (<1s)")
            else:
                print(f"  ✅ Fast enough for template")

        self.results.append({
            "test": "template_queries",
            "message": "Common queries should be <1s with templates"
        })

    # ============= TEST 4: CACHING =============
    async def test_caching_performance(self):
        """Test cache hit performance."""
        print("\n💾 TEST 4: Caching Performance")
        print("-" * 50)

        test_query = "How many products are in stock?"

        # First call - cache miss
        print(f"First call (cache miss)...")
        result1 = await self.measure_query_time(test_query)
        print(f"  Time: {result1['time']:.2f}s")

        # Second call - should hit cache
        print(f"Second call (should hit cache)...")
        result2 = await self.measure_query_time(test_query, use_cache=True)
        print(f"  Time: {result2['time']:.2f}s")

        # Cache hit should be <0.5s
        if result2['time'] < 0.5:
            print(f"  ✅ Cache working! ({result2['time']:.2f}s)")
        else:
            print(f"  ⚠️  Cache not implemented yet")

        self.results.append({
            "test": "caching",
            "first_call": result1['time'],
            "cached_call": result2['time'],
            "cache_works": result2['time'] < 0.5
        })

    # ============= TEST 5: SMART SCHEMA CONTEXT =============
    async def test_smart_schema_context(self):
        """Test selective schema loading based on intent."""
        print("\n🎨 TEST 5: Smart Schema Context")
        print("-" * 50)

        test_cases = [
            ("product", "How many products do I have?", ["products", "inventory"]),
            ("order", "Show me recent orders", ["orders", "order_items"]),
            ("customer", "List top customers", ["customers", "orders"])
        ]

        for intent, query, expected_collections in test_cases:
            print(f"\nIntent: {intent}")
            print(f"Query: '{query}'")
            print(f"Should only load: {expected_collections}")

            result = await self.measure_query_time(query)
            print(f"  Time: {result['time']:.2f}s")

            # With smart context, should be faster
            target_time = result['time'] * 0.7
            print(f"  Target with smart context: <{target_time:.2f}s")

    # ============= TEST 6: PRODUCTION BENCHMARKS =============
    async def test_production_benchmarks(self):
        """Test against production SLA requirements."""
        print("\n🏁 TEST 6: Production Benchmarks")
        print("-" * 50)

        benchmarks = {
            "Cached query": 0.1,    # 100ms
            "Template query": 1.0,   # 1 second
            "Simple query": 5.0,     # 5 seconds
            "Complex query": 15.0    # 15 seconds
        }

        test_queries = {
            "Simple query": "How many orders today?",
            "Complex query": "Compare sales between last month and this month by category"
        }

        for query_type, target_time in benchmarks.items():
            if query_type in test_queries:
                query = test_queries[query_type]
                result = await self.measure_query_time(query)

                passed = result['time'] <= target_time
                status = "✅ PASS" if passed else "❌ FAIL"

                print(f"\n{query_type}:")
                print(f"  Target: <{target_time}s")
                print(f"  Actual: {result['time']:.2f}s")
                print(f"  Status: {status}")

    # ============= RUN ALL TESTS =============
    async def run_all_tests(self):
        """Run complete test suite."""
        print("\n" + "=" * 60)
        print("🚀 PRODUCTION OPTIMIZATION TEST SUITE")
        print("=" * 60)

        await self.setup()

        tests = [
            self.test_system_prompt_efficiency,
            self.test_single_llm_call,
            self.test_template_queries,
            self.test_caching_performance,
            self.test_smart_schema_context,
            self.test_production_benchmarks
        ]

        for test in tests:
            try:
                await test()
            except Exception as e:
                print(f"  ❌ Test failed: {e}")

        await self.teardown()

        # Print summary
        print("\n" + "=" * 60)
        print("📊 TEST SUMMARY")
        print("=" * 60)

        print("\n🎯 Performance Targets:")
        print("  • Cached queries: <100ms ⚡")
        print("  • Template queries: <1s 🚀")
        print("  • Simple queries: <5s ⏱️")
        print("  • Complex queries: <15s 🎨")

        print("\n📈 Expected Improvements:")
        print("  • System prompt: 30-50% faster")
        print("  • Single LLM call: 50% faster")
        print("  • Templates: 50x faster")
        print("  • Caching: 600x faster")

        return self.results


# ============= PERFORMANCE VALIDATOR =============
class PerformanceValidator:
    """Validate that optimizations meet requirements."""

    @staticmethod
    def validate_response_time(response_time: float, query_type: str) -> bool:
        """Check if response time meets SLA."""
        sla_limits = {
            "cached": 0.1,
            "template": 1.0,
            "simple": 5.0,
            "complex": 15.0
        }

        limit = sla_limits.get(query_type, 15.0)
        return response_time <= limit

    @staticmethod
    def calculate_improvement(baseline: float, optimized: float) -> float:
        """Calculate performance improvement percentage."""
        if baseline == 0:
            return 0
        return ((baseline - optimized) / baseline) * 100


# ============= MAIN TEST RUNNER =============
async def main():
    """Run the test suite."""
    suite = OptimizationTestSuite()
    results = await suite.run_all_tests()

    print("\n✅ Test suite complete!")
    print("\nNext steps:")
    print("1. Implement system prompt optimization")
    print("2. Implement single LLM call")
    print("3. Add template registry")
    print("4. Implement caching")
    print("5. Add smart schema context")


if __name__ == "__main__":
    asyncio.run(main())