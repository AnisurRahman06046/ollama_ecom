#!/usr/bin/env python3
"""Test which Ollama model works best for MongoDB query generation."""

import asyncio
import httpx
import json
import time


async def test_model(model_name: str, prompt: str):
    """Test a specific model with the prompt."""
    print(f"\n🔧 Testing model: {model_name}")
    print("-" * 50)

    start = time.time()

    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            response = await client.post(
                "http://localhost:11434/api/generate",
                json={
                    "model": model_name,
                    "prompt": prompt,
                    "temperature": 0.1,
                    "stream": False
                }
            )

            duration = time.time() - start

            if response.status_code == 200:
                data = response.json()
                llm_response = data.get("response", "")

                print(f"✅ Response received in {duration:.2f}s")
                print(f"Response preview: {llm_response[:200]}...")

                # Try to parse as JSON
                try:
                    # Try direct parsing
                    parsed = json.loads(llm_response)
                    print("✅ VALID JSON! Model returns clean JSON")
                    print(f"Pipeline: {parsed.get('pipeline', 'Not found')}")
                    return True, parsed
                except:
                    # Try to extract JSON
                    import re
                    json_match = re.search(r'\{.*\}', llm_response, re.DOTALL)
                    if json_match:
                        try:
                            parsed = json.loads(json_match.group())
                            print("⚠️  JSON found but needs extraction")
                            print(f"Pipeline: {parsed.get('pipeline', 'Not found')}")
                            return True, parsed
                        except:
                            print("❌ Invalid JSON even after extraction")
                            return False, None
                    else:
                        print("❌ No JSON found in response")
                        return False, None
            else:
                print(f"❌ HTTP error: {response.status_code}")
                return False, None

        except Exception as e:
            print(f"❌ Error: {e}")
            return False, None


async def main():
    """Test all models."""

    models = ["mistral:7b-instruct"]

    # MongoDB query generation prompt
    prompt = """Generate MongoDB aggregation pipeline for: provide me a list of 5 products
Shop ID: 10
Available collections: product, category, order

Respond with ONLY valid JSON in this exact format, no other text:
{
  "pipeline": [
    {"$match": {"shop_id": 10}},
    {"$limit": 5}
  ],
  "collection": "product",
  "answer_template": "Here are 5 products from your shop."
}"""

    print("🚀 Testing Ollama Models for MongoDB Query Generation")
    print("=" * 60)

    results = {}

    for model in models:
        success, parsed = await test_model(model, prompt)
        results[model] = {
            "success": success,
            "parsed": parsed
        }

    # Summary
    print("\n\n" + "=" * 60)
    print("📊 RESULTS SUMMARY")
    print("=" * 60)

    for model, result in results.items():
        if result["success"]:
            print(f"✅ {model:20} - Works! Generates valid JSON")
        else:
            print(f"❌ {model:20} - Failed to generate valid JSON")

    # Recommend best model
    working_models = [m for m, r in results.items() if r["success"]]
    if working_models:
        print(f"\n🎯 RECOMMENDATION: Use {working_models[0]} for PIPELINE_MODEL")

        # Generate .env update
        print("\nUpdate your .env file:")
        print(f"PIPELINE_MODEL={working_models[0]}")
    else:
        print("\n⚠️  No models generated valid JSON. You may need a different model.")


if __name__ == "__main__":
    asyncio.run(main())