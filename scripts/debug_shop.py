"""Debug script to check shop data."""

import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
import os
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")
DB_NAME = os.getenv("DB_NAME")

async def debug_shop_data(shop_id: int):
    """Debug what data exists for a specific shop."""

    client = AsyncIOMotorClient(MONGO_URI)
    db = client[DB_NAME]

    print(f"\n=== Debugging Shop ID: {shop_id} ===\n")

    # Check products
    products = db['products']
    product_count = await products.count_documents({"shop_id": shop_id})
    product_count_str = await products.count_documents({"shop_id": str(shop_id)})

    print(f"Products with shop_id={shop_id} (as number): {product_count}")
    print(f"Products with shop_id='{shop_id}' (as string): {product_count_str}")

    # Get sample product to see field structure
    sample_product = await products.find_one({"shop_id": shop_id})
    if not sample_product:
        sample_product = await products.find_one({"shop_id": str(shop_id)})

    if sample_product:
        print(f"\nSample product fields: {list(sample_product.keys())}")
        print(f"Shop ID type in product: {type(sample_product.get('shop_id'))}")

    # Check orders
    orders = db['orders']
    order_count = await orders.count_documents({"shop_id": shop_id})
    order_count_str = await orders.count_documents({"shop_id": str(shop_id)})

    print(f"\nOrders with shop_id={shop_id} (as number): {order_count}")
    print(f"Orders with shop_id='{shop_id}' (as string): {order_count_str}")

    # Check if shop exists
    shops = db['shops']
    shop = await shops.find_one({"id": shop_id})
    if not shop:
        shop = await shops.find_one({"id": str(shop_id)})

    if shop:
        print(f"\nShop found: {shop.get('name', 'Unknown')}")
        print(f"Shop ID type: {type(shop.get('id'))}")
    else:
        print("\nShop not found in shops collection")

    # Check products without any shop_id filter to understand structure
    print("\n=== All Products Sample (first 5) ===")
    all_products = await products.find({}).limit(5).to_list(length=5)
    for i, p in enumerate(all_products, 1):
        shop_val = p.get('shop_id', 'NO SHOP_ID FIELD')
        print(f"{i}. Product ID: {p.get('id', p.get('_id'))}, Shop ID: {shop_val} (type: {type(shop_val)})")

    client.close()

if __name__ == "__main__":
    asyncio.run(debug_shop_data(10))