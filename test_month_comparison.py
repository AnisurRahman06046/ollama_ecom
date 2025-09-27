#!/usr/bin/env python3
"""Test script for month comparison queries."""

import requests
import json
import time

def test_month_comparison():
    """Test various month comparison queries."""

    base_url = "http://localhost:8000"

    test_queries = [
        {
            "question": "compare the sales with june and july month?",
            "description": "Original problematic query"
        },
        {
            "question": "Compare June and July sales",
            "description": "Simple month comparison"
        },
        {
            "question": "Show me sales comparison between June vs July",
            "description": "Explicit vs comparison"
        },
        {
            "question": "What's the revenue difference between June and July?",
            "description": "Revenue difference query"
        },
        {
            "question": "Compare March and April sales",
            "description": "Different months"
        }
    ]

    print("="*80)
    print("TESTING MONTH COMPARISON QUERIES")
    print("="*80)

    for test in test_queries:
        print(f"\n{'='*60}")
        print(f"Test: {test['description']}")
        print(f"Question: {test['question']}")
        print("-"*60)

        # Test with enhanced endpoint
        print("\nUsing Enhanced Endpoint (/api/ask/enhanced):")
        start = time.time()

        response = requests.post(
            f"{base_url}/api/ask/enhanced",
            json={
                "question": test["question"],
                "shop_id": 1
            }
        )

        duration = time.time() - start
        result = response.json()

        if result.get("success"):
            print(f"✓ Success in {duration:.2f}s")
            print(f"Answer:\n{result.get('answer', 'N/A')}")

            metadata = result.get("metadata", {})
            print(f"\nMetadata:")
            print(f"  Query Type: {metadata.get('query_type')}")
            print(f"  Method: {metadata.get('method')}")
            print(f"  KPI: {metadata.get('kpi')}")

            if "months_compared" in metadata:
                print(f"  Months: {metadata['months_compared']}")

            # Show raw results if available
            if result.get("results"):
                print(f"\nRaw Results:")
                for r in result["results"]:
                    print(f"  {json.dumps(r, default=str)}")
        else:
            print(f"✗ Failed in {duration:.2f}s")
            print(f"Error: {result.get('error', 'Unknown error')}")

        # Compare with original endpoint
        print("\nUsing Original Endpoint (/api/ask) for comparison:")
        start = time.time()

        response = requests.post(
            f"{base_url}/api/ask",
            json={
                "question": test["question"],
                "shop_id": 1
            }
        )

        duration = time.time() - start
        result = response.json()

        if result.get("success"):
            print(f"✓ Success in {duration:.2f}s")
            print(f"Answer: {result.get('answer', 'N/A')[:100]}...")
        else:
            print(f"✗ Failed in {duration:.2f}s")
            print(f"Error: {result.get('error', 'Unknown error')}")

    print("\n" + "="*80)
    print("TESTING COMPLETE")
    print("="*80)

if __name__ == "__main__":
    test_month_comparison()