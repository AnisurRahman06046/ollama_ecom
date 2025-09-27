#!/usr/bin/env python3
"""Test models with complex queries to find the best one."""

import asyncio
import httpx
import json
import time


async def test_model_query(model_name: str, question: str):
    """Test a model with a complex query."""

    prompt = f"""Generate MongoDB aggregation pipeline for: {question}
Shop ID: 10
Available collections: product (fields: id, name, price, category_id, shop_id), order (fields: id, user_id, grand_total, created_at, shop_id), category (fields: id, name)

Return ONLY valid JSON, no explanations:
{{
  "pipeline": [...],
  "collection": "...",
  "answer_template": "..."
}}"""

    async with httpx.AsyncClient(timeout=60.0) as client:
        start = time.time()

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

                # Parse JSON
                try:
                    parsed = json.loads(llm_response)
                    return {
                        "success": True,
                        "duration": duration,
                        "pipeline": parsed.get("pipeline", []),
                        "collection": parsed.get("collection", "unknown"),
                        "answer": parsed.get("answer_template", "No template")
                    }
                except:
                    # Try extraction
                    import re
                    json_match = re.search(r'\{.*\}', llm_response, re.DOTALL)
                    if json_match:
                        try:
                            parsed = json.loads(json_match.group())
                            return {
                                "success": True,
                                "duration": duration,
                                "pipeline": parsed.get("pipeline", []),
                                "collection": parsed.get("collection", "unknown"),
                                "answer": parsed.get("answer_template", "No template"),
                                "needed_extraction": True
                            }
                        except:
                            pass

                    return {
                        "success": False,
                        "duration": duration,
                        "error": "Invalid JSON",
                        "response_preview": llm_response[:200]
                    }
        except Exception as e:
            return {
                "success": False,
                "duration": time.time() - start,
                "error": str(e)
            }


async def main():
    """Test all models with various queries."""

    models = ["mistral:7b-instruct"]

    queries = [
        "how many categories do I have?",
        "show me products with price greater than 100",
        "what is my total revenue this month?",
        "list top 5 products by sales"
    ]

    print("🧪 Testing Models with Complex Queries")
    print("=" * 80)

    results = {}

    for model in models:
        print(f"\n📦 Model: {model}")
        print("-" * 80)
        model_results = []

        for query in queries:
            print(f"\n❓ Query: {query}")
            result = await test_model_query(model, query)

            if result["success"]:
                print(f"✅ Success in {result['duration']:.2f}s")
                print(f"   Collection: {result['collection']}")
                print(f"   Pipeline stages: {len(result['pipeline'])}")
                print(f"   Answer template: {result['answer'][:50]}...")

                if result.get("needed_extraction"):
                    print(f"   ⚠️ Needed JSON extraction")
            else:
                print(f"❌ Failed in {result['duration']:.2f}s")
                print(f"   Error: {result['error']}")

            model_results.append(result)

        results[model] = model_results

    # Summary
    print("\n\n" + "=" * 80)
    print("📊 PERFORMANCE SUMMARY")
    print("=" * 80)

    for model in models:
        model_results = results[model]
        successful = sum(1 for r in model_results if r["success"])
        avg_time = sum(r["duration"] for r in model_results) / len(model_results)

        print(f"\n{model}:")
        print(f"  ✅ Success rate: {successful}/{len(model_results)}")
        print(f"  ⏱️  Avg time: {avg_time:.2f}s")

        # Check quality
        clean_json = sum(1 for r in model_results if r.get("success") and not r.get("needed_extraction"))
        if clean_json == len(model_results):
            print(f"  🌟 Always returns clean JSON!")
        elif clean_json > 0:
            print(f"  ⚠️  Returns clean JSON {clean_json}/{len(model_results)} times")

    # Final recommendation
    print("\n" + "=" * 80)
    print("🎯 Using mistral:7b-instruct for all tasks")
    print("-" * 40)

    print("\n📝 Current .env configuration:")
    print("PIPELINE_MODEL=mistral:7b-instruct    # MongoDB/JSON generation")
    print("INTENT_MODEL=mistral:7b-instruct      # Intent classification")
    print("CONVERSATION_MODEL=mistral:7b-instruct # Natural responses")


if __name__ == "__main__":
    asyncio.run(main())