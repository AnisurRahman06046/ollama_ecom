#!/usr/bin/env python3
"""Interactive test script for the e-commerce query system."""

import asyncio
import httpx
import json
from typing import Dict, Any


async def query_api(endpoint: str, question: str, shop_id: int = 10) -> Dict[str, Any]:
    """Send a query to the API."""
    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"http://localhost:8000{endpoint}",
            json={"question": question, "shop_id": shop_id}
        )
        return response.json()


async def interactive_test():
    """Interactive testing interface."""
    print("🤖 E-commerce Query System Interactive Tester")
    print("=" * 50)
    print("\nAvailable endpoints:")
    print("1. /api/ask           - Original query processor")
    print("2. /api/ask/optimized - Optimized with templates")
    print("3. /api/ask/ai        - Clean AI-driven approach")
    print("\nType 'exit' to quit\n")

    while True:
        # Get endpoint choice
        print("\nSelect endpoint (1-3) or press Enter for optimized: ", end="")
        choice = input().strip()

        if choice == "1":
            endpoint = "/api/ask"
        elif choice == "3":
            endpoint = "/api/ask/ai"
        else:
            endpoint = "/api/ask/optimized"

        # Get question
        print("Enter your question (or 'exit' to quit): ", end="")
        question = input().strip()

        if question.lower() == 'exit':
            break

        # Get shop_id
        print("Enter shop_id (press Enter for 10): ", end="")
        shop_input = input().strip()
        shop_id = int(shop_input) if shop_input else 10

        # Process query
        print(f"\n📊 Processing: '{question}' for shop {shop_id}...")
        print("-" * 50)

        try:
            result = await query_api(endpoint, question, shop_id)

            if result.get("success"):
                # Show answer
                answer = result.get("answer", "No answer provided")
                print(f"✅ Answer: {answer}")

                # Check for placeholders
                if "{" in answer and "}" in answer:
                    print("⚠️  WARNING: Answer contains unresolved placeholders!")

                # Show metadata
                metadata = result.get("metadata", {})
                print(f"\n📈 Metadata:")
                print(f"   Method: {metadata.get('method', 'unknown')}")
                print(f"   Duration: {metadata.get('duration', 0):.2f}s")
                print(f"   Collection: {metadata.get('collection', 'unknown')}")
                print(f"   Total Results: {metadata.get('total_results', 0)}")

                # Show first result sample
                results = result.get("results", [])
                if results:
                    print(f"\n📦 Sample Result:")
                    first = results[0]
                    print(json.dumps(first, indent=2)[:500] + "...")

            else:
                print(f"❌ Failed: {result.get('error', 'Unknown error')}")
                if result.get("answer"):
                    print(f"   Message: {result.get('answer')}")

        except Exception as e:
            print(f"❌ Exception: {e}")


async def main():
    """Main entry point."""
    await interactive_test()


if __name__ == "__main__":
    print("\n" + "="*50)
    print("Starting Interactive Query Tester...")
    print("Make sure your API server is running!")
    print("="*50 + "\n")

    asyncio.run(main())