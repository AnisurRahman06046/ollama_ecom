"""Quick baseline performance test."""

import asyncio
import httpx
import time


async def test_baseline():
    """Test current performance baseline."""
    print("=" * 60)
    print("📊 BASELINE PERFORMANCE TEST")
    print("=" * 60)

    async with httpx.AsyncClient(timeout=120.0) as client:
        # Test 1: Simple count query
        print("\n1. Testing simple count query...")
        start = time.time()
        response = await client.post(
            "http://localhost:8000/api/ask",
            json={
                "question": "How many products do I have?",
                "shop_id": 10
            }
        )
        elapsed = time.time() - start

        if response.status_code == 200:
            data = response.json()
            print(f"   ✅ Success in {elapsed:.2f}s")
            print(f"   Answer: {data.get('answer', '')[:100]}...")
            print(f"   Method: {data.get('metadata', {}).get('method')}")
        else:
            print(f"   ❌ Failed: {response.status_code}")

        print(f"\n⚠️  Current Performance: {elapsed:.2f}s")
        print(f"🎯 Target with optimizations: <5s")
        print(f"📈 Expected improvement: {int((elapsed - 5) / elapsed * 100)}%")


if __name__ == "__main__":
    asyncio.run(test_baseline())