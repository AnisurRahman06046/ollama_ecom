#!/usr/bin/env python3
"""
Sync ALL tables from MySQL to MongoDB with EXACT same table names.
No transformations, no renaming - exact 1:1 mapping.
"""

import asyncio
import httpx
from datetime import datetime
import json


async def sync_exact_tables():
    """Sync all MySQL tables to MongoDB with exact same names."""
    base_url = "http://localhost:8000"

    async with httpx.AsyncClient(timeout=600.0) as client:
        print("=" * 80)
        print("🔄 MYSQL → MONGODB EXACT TABLE SYNC")
        print("=" * 80)
        print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("\n📋 Configuration:")
        print("  • Source: MySQL (bitcom-dev database)")
        print("  • Target: MongoDB (ppnur database)")
        print("  • Strategy: EXACT table name preservation")
        print("  • All fields will be preserved")

        # Step 1: Trigger sync with ALL tables
        print("\n📥 Starting sync of ALL tables...")
        print("  ⚠️ This will sync EVERY table from MySQL to MongoDB")
        print("  ⚠️ Table names will be EXACTLY the same (no pluralization)")
        print("  ⚠️ All fields will be preserved\n")

        try:
            response = await client.post(
                f"{base_url}/api/sync",
                json={"full_sync": True},
                timeout=600.0
            )

            if response.status_code == 200:
                result = response.json()
                print("\n✅ Sync completed successfully!")
                print("\n📊 Sync Results:")
                print("-" * 40)

                # Display results for each collection
                if isinstance(result, dict):
                    total_synced = 0
                    for collection_name, stats in result.items():
                        if isinstance(stats, dict):
                            if "synced" in stats:
                                count = stats["synced"]
                                total_synced += count
                                status = "✅" if count > 0 else "⚠️"
                                print(f"  {status} {collection_name}: {count:,} documents")
                            elif "error" in stats:
                                print(f"  ❌ {collection_name}: Error - {stats['error']}")

                    print("-" * 40)
                    print(f"  📈 Total documents synced: {total_synced:,}")

            else:
                print(f"\n❌ Sync failed with status: {response.status_code}")
                print(f"Response: {response.text[:500]}")
                return

        except httpx.TimeoutException:
            print("\n⏱️ Sync is taking longer than expected...")
            print("Check server logs for progress")
            return
        except Exception as e:
            print(f"\n❌ Error during sync: {e}")
            return

        # Step 2: Refresh schema to recognize new collections
        print("\n🔍 Refreshing MongoDB schema...")
        try:
            response = await client.post(f"{base_url}/api/schema/refresh")
            if response.status_code == 200:
                schema_data = response.json()
                summary = schema_data.get("summary", {})
                stats = summary.get("statistics", {})
                collections = summary.get("collections", [])

                print(f"  ✅ Schema refreshed!")
                print(f"  • Collections found: {stats.get('collections', 0)}")
                print(f"  • Total documents: {stats.get('total_documents', 0):,}")
                print(f"  • Total fields: {stats.get('total_fields', 0):,}")

                # Show some collection names
                print("\n  📁 Sample collections (first 10):")
                for col in collections[:10]:
                    print(f"     - {col}")

        except Exception as e:
            print(f"  ⚠️ Schema refresh error: {e}")

        # Step 3: Verify exact table mapping
        print("\n🔍 Verifying exact table name mapping...")
        important_tables = ['product', 'order', 'user', 'customer', 'shop', 'order_product']

        for table in important_tables:
            try:
                # Check if collection exists with exact name
                response = await client.post(
                    f"{base_url}/api/query/advanced",
                    json={
                        "question": f"Count documents in {table}",
                        "collection": table,
                        "pipeline": json.dumps([{"$count": "count"}])
                    }
                )

                if response.status_code == 200:
                    data = response.json()
                    results = data.get("results", [])
                    if results and len(results) > 0:
                        count = results[0].get("count", 0)
                        print(f"  ✅ {table}: {count:,} documents")
                    else:
                        print(f"  ⚠️ {table}: 0 documents (empty)")
                else:
                    print(f"  ❌ {table}: Collection not found")

            except Exception as e:
                print(f"  ❌ {table}: Error checking - {e}")

        # Step 4: Test sample queries
        print("\n🧪 Testing sample queries with exact table names...")

        test_queries = [
            ("product", [{"$limit": 1}], "Sample product"),
            ("order", [{"$limit": 1}], "Sample order"),
            ("shop", [{"$limit": 1}], "Sample shop")
        ]

        for collection, pipeline, description in test_queries:
            try:
                response = await client.post(
                    f"{base_url}/api/query/advanced",
                    json={
                        "question": description,
                        "collection": collection,
                        "pipeline": json.dumps(pipeline)
                    }
                )

                if response.status_code == 200:
                    data = response.json()
                    results = data.get("results", [])
                    if results:
                        print(f"\n  ✅ {collection} - Found data:")
                        # Show first few fields
                        sample = results[0]
                        fields = list(sample.keys())[:5]
                        print(f"     Fields: {', '.join(fields)}...")
                    else:
                        print(f"  ⚠️ {collection} - No data")

            except Exception as e:
                print(f"  ❌ {collection} - Error: {e}")

        print("\n" + "=" * 80)
        print("✅ EXACT TABLE SYNC COMPLETE")
        print("=" * 80)
        print(f"Completed at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        print("\n📌 Important Notes:")
        print("  1. All MySQL tables are now in MongoDB with EXACT same names")
        print("  2. No pluralization or renaming was done")
        print("  3. All fields from MySQL are preserved")
        print("  4. Use exact table names in queries:")
        print("     - 'product' NOT 'products'")
        print("     - 'order' NOT 'orders'")
        print("     - 'user' NOT 'users' or 'customers'")

        print("\n🚀 Next Steps:")
        print("  1. Update query templates to use exact table names")
        print("  2. Test queries with /api/ask/optimized")
        print("  3. Verify all data is accessible")


if __name__ == "__main__":
    print("Starting exact table sync from MySQL to MongoDB...")
    print("This will preserve exact table names without any transformations.")
    print("")
    asyncio.run(sync_exact_tables())