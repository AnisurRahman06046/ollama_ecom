#!/usr/bin/env python3
"""Debug script to see what LLM is actually returning."""

import asyncio
import httpx
import json

async def test_llm_directly():
    """Test Ollama directly to see what it returns."""

    prompt = """Create MongoDB pipeline for: provide me a list of 5 products
Shop ID: 10
Collections: product, category, sku, inventory, specification

Return only JSON:
{"pipeline": [...], "collection": "...", "answer_template": "..."}
"""

    print("Testing LLM with prompt:")
    print("="*50)
    print(prompt)
    print("="*50)

    # Call Ollama directly
    async with httpx.AsyncClient(timeout=120.0) as client:
        payload = {
            "model": "qwen2.5:3b",
            "prompt": prompt,
            "temperature": 0.1,
            "stream": False
        }

        print("\nCalling Ollama...")
        response = await client.post(
            "http://localhost:11434/api/generate",
            json=payload
        )

        if response.status_code == 200:
            data = response.json()
            llm_response = data.get("response", "")

            print("\nRaw LLM Response:")
            print("-"*50)
            print(llm_response)
            print("-"*50)

            # Try to parse as JSON
            print("\nAttempting to parse as JSON...")
            try:
                parsed = json.loads(llm_response)
                print("✓ Valid JSON!")
                print(json.dumps(parsed, indent=2))
            except json.JSONDecodeError as e:
                print(f"✗ JSON parsing failed: {e}")

                # Try to extract JSON from response
                print("\nTrying to extract JSON...")
                if "{" in llm_response and "}" in llm_response:
                    start = llm_response.find("{")
                    end = llm_response.rfind("}") + 1
                    json_part = llm_response[start:end]
                    print(f"Extracted: {json_part}")

                    try:
                        parsed = json.loads(json_part)
                        print("✓ Extracted JSON is valid!")
                        print(json.dumps(parsed, indent=2))
                    except:
                        print("✗ Extracted part is not valid JSON")
        else:
            print(f"✗ Ollama returned status {response.status_code}")
            print(response.text)

async def test_with_better_prompt():
    """Test with a more explicit prompt."""

    prompt = """Generate a MongoDB aggregation pipeline to list 5 products for shop_id 10.

Respond with ONLY this JSON format, no other text:
{
  "pipeline": [
    {"$match": {"shop_id": 10}},
    {"$limit": 5}
  ],
  "collection": "product",
  "answer_template": "Here are 5 products from your shop."
}"""

    print("\n\nTesting with better prompt:")
    print("="*50)
    print(prompt)
    print("="*50)

    async with httpx.AsyncClient(timeout=120.0) as client:
        payload = {
            "model": "qwen2.5:3b",
            "prompt": prompt,
            "temperature": 0.1,
            "stream": False
        }

        print("\nCalling Ollama...")
        response = await client.post(
            "http://localhost:11434/api/generate",
            json=payload
        )

        if response.status_code == 200:
            data = response.json()
            llm_response = data.get("response", "")

            print("\nRaw LLM Response:")
            print("-"*50)
            print(llm_response)
            print("-"*50)

            try:
                parsed = json.loads(llm_response)
                print("✓ Valid JSON!")
                print(json.dumps(parsed, indent=2))
            except json.JSONDecodeError as e:
                print(f"✗ JSON parsing failed: {e}")

async def main():
    print("🔍 Debugging LLM Response Issues\n")

    await test_llm_directly()
    await test_with_better_prompt()

    print("\n\nConclusions:")
    print("1. If LLM returns extra text, need better JSON extraction")
    print("2. If LLM doesn't understand format, need clearer prompt")
    print("3. If model is confused, might need different model")

if __name__ == "__main__":
    asyncio.run(main())