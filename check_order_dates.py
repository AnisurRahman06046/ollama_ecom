#!/usr/bin/env python3
"""Check what dates are available in the orders collection."""

import asyncio
from app.core.database import mongodb_client
from app.utils.logger import logger
import json
from datetime import datetime


async def check_order_dates():
    """Check available dates in orders collection."""

    # Connect to database
    await mongodb_client.connect()
    db = mongodb_client.database

    print("="*60)
    print("CHECKING ORDER DATES IN DATABASE")
    print("="*60)

    # 1. Count total orders
    total_count = await db["order"].count_documents({})
    print(f"\nTotal orders in database: {total_count}")

    if total_count == 0:
        print("No orders found in database!")
        return

    # 2. Get date range
    oldest = await db["order"].find_one(sort=[("created_at", 1)])
    newest = await db["order"].find_one(sort=[("created_at", -1)])

    if oldest and newest:
        print(f"\nDate range:")
        print(f"  Oldest order: {oldest.get('created_at')}")
        print(f"  Newest order: {newest.get('created_at')}")

    # 3. Group by year and month
    # First ensure created_at exists and is a date
    pipeline = [
        {"$match": {"created_at": {"$exists": True}}},
        {
            "$addFields": {
                "year": {"$year": {"$toDate": "$created_at"}},
                "month": {"$month": {"$toDate": "$created_at"}}
            }
        },
        {
            "$group": {
                "_id": {
                    "year": "$year",
                    "month": "$month"
                },
                "count": {"$sum": 1},
                "total_sales": {"$sum": "$grand_total"}
            }
        },
        {"$sort": {"_id.year": -1, "_id.month": -1}}
    ]

    results = await db["order"].aggregate(pipeline).to_list(None)

    print(f"\nOrders by month:")
    print(f"{'Year-Month':<12} {'Orders':<10} {'Total Sales':<15}")
    print("-" * 40)

    month_names = {
        1: "January", 2: "February", 3: "March", 4: "April",
        5: "May", 6: "June", 7: "July", 8: "August",
        9: "September", 10: "October", 11: "November", 12: "December"
    }

    for result in results[:12]:  # Show last 12 months
        year = result["_id"]["year"]
        month = result["_id"]["month"]
        month_name = month_names.get(month, str(month))
        count = result["count"]
        total = result.get("total_sales", 0)

        print(f"{year}-{month:02d} ({month_name[:3]})  {count:<10} ${total:,.2f}")

    # 4. Check specific shops
    print("\n" + "="*60)
    print("CHECKING BY SHOP")
    print("="*60)

    shop_pipeline = [
        {
            "$group": {
                "_id": "$shop_id",
                "count": {"$sum": 1},
                "earliest": {"$min": "$created_at"},
                "latest": {"$max": "$created_at"}
            }
        },
        {"$sort": {"count": -1}},
        {"$limit": 5}
    ]

    shop_results = await db["order"].aggregate(shop_pipeline).to_list(5)

    print(f"\nTop 5 shops by order count:")
    print(f"{'Shop ID':<10} {'Orders':<10} {'Date Range':<30}")
    print("-" * 50)

    for shop in shop_results:
        shop_id = shop["_id"]
        count = shop["count"]
        earliest = shop.get("earliest", "N/A")
        latest = shop.get("latest", "N/A")

        if isinstance(earliest, datetime) and isinstance(latest, datetime):
            date_range = f"{earliest.strftime('%Y-%m-%d')} to {latest.strftime('%Y-%m-%d')}"
        else:
            date_range = "N/A"

        print(f"{shop_id:<10} {count:<10} {date_range:<30}")

    # 5. Check for June/July specifically
    print("\n" + "="*60)
    print("CHECKING JUNE/JULY DATA")
    print("="*60)

    for year in [2024, 2023, 2022]:
        june_count = await db["order"].count_documents({
            "created_at": {
                "$gte": datetime(year, 6, 1),
                "$lt": datetime(year, 7, 1)
            }
        })

        july_count = await db["order"].count_documents({
            "created_at": {
                "$gte": datetime(year, 7, 1),
                "$lt": datetime(year, 8, 1)
            }
        })

        if june_count > 0 or july_count > 0:
            print(f"\n{year}:")
            print(f"  June: {june_count} orders")
            print(f"  July: {july_count} orders")

    await mongodb_client.disconnect()


if __name__ == "__main__":
    asyncio.run(check_order_dates())