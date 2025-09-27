#!/usr/bin/env python3
"""Test LLM capabilities with better queries and timeout handling."""

import requests
import json
import time
import asyncio
from typing import Dict, Any

class LLMCapabilityTester:
    def __init__(self, base_url="http://localhost:8000"):
        self.base_url = base_url
        self.timeout = 60  # 60 second timeout for LLM queries

    def test_query(self, endpoint: str, question: str, shop_id: int = 10) -> Dict[str, Any]:
        """Test a single query with timeout handling."""
        url = f"{self.base_url}{endpoint}"

        print(f"\n{'='*70}")
        print(f"Query: {question}")
        print(f"Endpoint: {endpoint}")
        print("-"*70)

        try:
            start = time.time()
            response = requests.post(
                url,
                json={"question": question, "shop_id": shop_id},
                timeout=self.timeout
            )
            duration = time.time() - start

            result = response.json()

            if result.get("success"):
                metadata = result.get("metadata", {})
                print(f"✓ Success in {duration:.2f}s")
                print(f"  Query Type: {metadata.get('query_type', 'unknown')}")
                print(f"  Method: {metadata.get('method', 'unknown')}")
                print(f"  Results: {len(result.get('results', []))}")

                # Check which path was used
                if metadata.get("method") == "deterministic":
                    print("  ⚡ FAST PATH (Deterministic KPI)")
                elif metadata.get("method") == "llm_generated":
                    print("  🤖 LLM PATH (Dynamic query generation)")

                print(f"\nAnswer: {result.get('answer', 'N/A')[:200]}")

                # Show sample results
                if result.get("results"):
                    print(f"\nSample result: {json.dumps(result['results'][0], default=str)[:150]}...")

            else:
                print(f"✗ Failed in {duration:.2f}s")
                print(f"  Error: {result.get('error', 'Unknown error')[:200]}")

            return result

        except requests.Timeout:
            print(f"✗ Timeout after {self.timeout}s")
            return {"success": False, "error": "Request timed out"}
        except Exception as e:
            print(f"✗ Request failed: {e}")
            return {"success": False, "error": str(e)}

    def run_tests(self):
        """Run comprehensive tests."""

        print("="*70)
        print("LLM CAPABILITY TEST SUITE")
        print("="*70)

        # Test 1: Simple queries that should use deterministic path
        print("\n\n### TEST SET 1: KPI Queries (Should use FAST deterministic path)")
        print("-"*70)

        kpi_queries = [
            "How many products do I have?",
            "What is the total revenue?",
            "Show me top 5 products",
        ]

        for query in kpi_queries:
            self.test_query("/api/ask/enhanced", query)
            time.sleep(1)

        # Test 2: Simple LLM queries
        print("\n\n### TEST SET 2: Simple LLM Queries (Basic filtering)")
        print("-"*70)

        simple_llm_queries = [
            "List 5 products",  # Simple limit
            "Show me 3 orders",  # Simple retrieval
            "Find products with status 1",  # Simple filter
        ]

        for query in simple_llm_queries:
            result = self.test_query("/api/ask/enhanced", query)
            if not result.get("success"):
                print("  Trying with /api/ask endpoint for comparison...")
                self.test_query("/api/ask", query)
            time.sleep(1)

        # Test 3: Try different endpoints for comparison
        print("\n\n### TEST SET 3: Endpoint Comparison")
        print("-"*70)

        test_query = "Show me 5 recent orders"

        endpoints = [
            ("/api/ask", "Original system"),
            ("/api/ask/ai", "Pure AI system"),
            ("/api/ask/enhanced", "Enhanced dual-path"),
        ]

        for endpoint, description in endpoints:
            print(f"\nTesting: {description}")
            self.test_query(endpoint, test_query)
            time.sleep(1)

        # Test 4: Date-based queries
        print("\n\n### TEST SET 4: Date Queries")
        print("-"*70)

        date_queries = [
            "Show orders from September 2024",
            "Find orders from last 3 months",
        ]

        for query in date_queries:
            self.test_query("/api/ask/enhanced", query)
            time.sleep(1)

    def test_direct_pipeline(self):
        """Test with direct pipeline execution."""
        print("\n\n### TEST SET 5: Direct Pipeline Test")
        print("-"*70)

        # Test with a known working pipeline
        url = f"{self.base_url}/api/query/advanced"

        pipeline = [
            {"$match": {"shop_id": 10}},
            {"$limit": 5},
            {"$project": {"_id": 0, "id": 1, "name": 1, "price": 1}}
        ]

        print("Testing direct pipeline execution...")
        print(f"Pipeline: {json.dumps(pipeline, indent=2)}")

        response = requests.post(
            url,
            json={
                "question": "Test direct pipeline",
                "collection": "product",
                "pipeline": json.dumps(pipeline)
            },
            timeout=30
        )

        result = response.json()
        if result.get("success"):
            print(f"✓ Direct pipeline worked!")
            print(f"  Results: {len(result.get('results', []))}")
            if result.get("results"):
                print(f"  Sample: {result['results'][0]}")
        else:
            print(f"✗ Direct pipeline failed: {result.get('error')}")

    def test_specific_issues(self):
        """Test specific problematic queries."""
        print("\n\n### TEST SET 6: Debugging Specific Issues")
        print("-"*70)

        # Issue 1: Product queries seem to fail
        print("\n1. Testing product queries:")

        # First, check if products exist
        self.test_query("/api/ask/enhanced", "count products", shop_id=10)

        # Then try simple product query
        self.test_query("/api/ask/enhanced", "show me 2 products", shop_id=10)

        # Issue 2: Order queries
        print("\n2. Testing order queries:")

        self.test_query("/api/ask/enhanced", "count orders", shop_id=10)
        self.test_query("/api/ask/enhanced", "show me 2 orders", shop_id=10)


def main():
    tester = LLMCapabilityTester()

    # Run main tests
    tester.run_tests()

    # Test direct pipeline
    tester.test_direct_pipeline()

    # Debug specific issues
    tester.test_specific_issues()

    print("\n" + "="*70)
    print("TEST SUITE COMPLETED")
    print("="*70)
    print("\nSummary:")
    print("- KPI queries should be FAST (<0.5s) using deterministic path")
    print("- Simple LLM queries should take 2-5s")
    print("- Complex LLM queries may take 10-40s with current Mistral model")
    print("\nRecommendations:")
    print("1. Consider using a faster/smaller model for simple queries")
    print("2. Add timeout handling for LLM queries")
    print("3. Implement query result caching")
    print("4. Pre-compile common query patterns")


if __name__ == "__main__":
    main()