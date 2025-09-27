"""Test script for the new schema-based LLM system."""

import asyncio
import httpx
import json
from datetime import datetime


async def test_system():
    """Test the new schema-based system."""
    base_url = "http://localhost:8000"

    async with httpx.AsyncClient(timeout=60.0) as client:
        print("=" * 60)
        print("TESTING NEW SCHEMA-BASED LLM SYSTEM")
        print("=" * 60)

        # 1. Check health
        print("\n1. Checking system health...")
        response = await client.get(f"{base_url}/api/health")
        if response.status_code == 200:
            print("✓ System is healthy")
        else:
            print(f"✗ Health check failed: {response.status_code}")
            return

        # 2. Get schema information
        print("\n2. Getting database schema...")
        response = await client.get(f"{base_url}/api/schema")
        if response.status_code == 200:
            schema_data = response.json()
            if schema_data["success"]:
                summary = schema_data["schema"]
                print(f"✓ Schema loaded successfully")
                print(f"  - Collections: {summary['statistics']['collections']}")
                print(f"  - Total documents: {summary['statistics']['total_documents']}")
                print(f"  - Total fields: {summary['statistics']['total_fields']}")
                print(f"  - Multi-tenant collections: {summary['statistics']['multi_tenant_collections']}")
                print(f"  - Collections list: {', '.join(summary['collections'])}")
            else:
                print("✗ Schema not loaded")
        else:
            print(f"✗ Failed to get schema: {response.status_code}")

        # 3. Get a shop ID to use
        print("\n3. Finding available shops...")
        response = await client.get(f"{base_url}/api/shops")
        shop_id = None
        if response.status_code == 200:
            shops_data = response.json()
            if shops_data["success"] and shops_data["shops"]:
                shop_id = shops_data["shops"][0]["id"]
                print(f"✓ Found {len(shops_data['shops'])} shops")
                print(f"  - Using shop_id: {shop_id}")
            else:
                print("✗ No shops found")
        else:
            print(f"✗ Failed to get shops: {response.status_code}")

        # 4. Test queries with the new system
        print("\n4. Testing queries with new two-step LLM flow...")
        print("-" * 40)

        test_queries = [
            "How many products do I have?",
            "What is my total sales revenue?",
            "Show me my top 5 customers",
            "List 3 orders",
            "How many orders were placed yesterday?"
        ]

        for i, query in enumerate(test_queries, 1):
            print(f"\nTest Query #{i}: {query}")

            payload = {
                "question": query,
                "shop_id": shop_id
            }

            try:
                response = await client.post(
                    f"{base_url}/api/ask",
                    json=payload
                )

                if response.status_code == 200:
                    result = response.json()
                    if result["success"]:
                        print(f"✓ Query successful")
                        print(f"  Collection: {result['metadata']['collection']}")
                        print(f"  Intent: {result['metadata']['intent']}")
                        print(f"  Results: {result['metadata']['total_results']}")
                        print(f"  Duration: {result['metadata']['duration']}s")
                        print(f"\n  Natural Answer: {result['answer'][:200]}...")
                    else:
                        print(f"✗ Query failed: {result.get('error', 'Unknown error')}")
                else:
                    print(f"✗ HTTP error: {response.status_code}")
            except Exception as e:
                print(f"✗ Exception: {e}")

        # 5. Test schema refresh
        print("\n\n5. Testing schema refresh...")
        response = await client.post(f"{base_url}/api/schema/refresh")
        if response.status_code == 200:
            refresh_data = response.json()
            if refresh_data["success"]:
                print("✓ Schema refreshed successfully")
                summary = refresh_data["summary"]
                print(f"  - Collections: {summary['statistics']['collections']}")
            else:
                print("✗ Schema refresh failed")
        else:
            print(f"✗ Failed to refresh schema: {response.status_code}")

        print("\n" + "=" * 60)
        print("TEST COMPLETE")
        print("=" * 60)


async def compare_implementations():
    """Compare old vs new implementation."""
    print("\n" + "=" * 60)
    print("COMPARISON: OLD vs NEW IMPLEMENTATION")
    print("=" * 60)

    print("\n┌─────────────────────┬──────────────────────┬──────────────────────┐")
    print("│ Aspect              │ Old Implementation   │ New Implementation   │")
    print("├─────────────────────┼──────────────────────┼──────────────────────┤")
    print("│ Schema Source       │ Hardcoded           │ Dynamic from DB      │")
    print("│ Schema Loading      │ Every query         │ Once at startup      │")
    print("│ LLM Calls          │ 1 (pipeline only)   │ 2 (query + answer)   │")
    print("│ Response Type      │ JSON + summary      │ Natural language     │")
    print("│ Schema Updates     │ Manual code change  │ Auto-refresh         │")
    print("│ Efficiency         │ Schema in prompts   │ Cached in memory     │")
    print("│ Accuracy           │ May drift from DB   │ Always current       │")
    print("└─────────────────────┴──────────────────────┴──────────────────────┘")

    print("\n✅ KEY IMPROVEMENTS:")
    print("  • Real-time schema extraction from MongoDB")
    print("  • Schema cached at startup (not sent with every query)")
    print("  • Two-step LLM flow for natural language answers")
    print("  • Automatic schema refresh capability")
    print("  • Better handling of multi-tenant data (shop_id)")
    print("  • More accurate queries based on actual DB structure")


if __name__ == "__main__":
    print(f"Starting test at {datetime.now()}")
    asyncio.run(test_system())
    asyncio.run(compare_implementations())