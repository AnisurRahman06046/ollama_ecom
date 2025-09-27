"""AI-driven query builder with clean JSON handling and proper response formatting."""

import time
import json
import re
import asyncio
from typing import Any, Dict, List, Optional
from app.services.ollama_client import ollama_client
from app.services.schema_manager import schema_manager
from app.core.database import mongodb_client
from app.config import settings
from app.utils.logger import logger


class AIQueryBuilder:
    """Clean, AI-driven query builder without hardcoded templates."""

    def __init__(self):
        self.schema_manager = schema_manager

    async def build_and_execute(
        self,
        question: str,
        shop_id: int
    ) -> Dict[str, Any]:
        """
        Generate MongoDB pipeline from LLM and execute it.

        Returns:
            Complete response with formatted answer and results
        """
        start_time = time.time()

        try:
            # Step 1: Get relevant schema context
            schema_context = await self._get_schema_context(question)

            # Step 2: Build strict LLM prompt
            prompt = self._build_llm_prompt(question, shop_id, schema_context)
            logger.debug(f"LLM Prompt: {prompt[:300]}...")

            # Step 3: Call LLM
            raw_response = await ollama_client.generate(
                prompt=prompt,
                model=settings.PIPELINE_MODEL,
                temperature=0.1,
                stream=False
            )
            logger.info(f"LLM responded in {time.time() - start_time:.2f}s")

            # Step 4: Parse LLM response
            parsed = self._parse_llm_response(raw_response)
            logger.debug(f"Parsed LLM response: {parsed}")

            # Step 5: Execute MongoDB query
            collection = parsed.get("collection", "product")
            pipeline = parsed.get("pipeline", [])

            # Ensure shop_id filter
            pipeline = self._ensure_shop_filter(pipeline, shop_id, collection)

            results = await mongodb_client.execute_aggregation(
                collection_name=collection,
                pipeline=pipeline,
                max_time_ms=30000
            )

            # Step 6: Format the answer with actual values
            answer = self._format_answer(
                template=parsed.get("answer_template", "Query completed."),
                results=results,
                question=question
            )

            return {
                "success": True,
                "question": question,
                "answer": answer,
                "results": results[:100],  # Limit results
                "metadata": {
                    "shop_id": shop_id,
                    "method": "ai_generated",
                    "duration": round(time.time() - start_time, 3),
                    "collection": collection,
                    "total_results": len(results),
                    "pipeline_stages": len(pipeline)
                }
            }

        except json.JSONDecodeError as e:
            logger.error(f"JSON parsing error: {e}")
            return self._error_response(question, "LLM response was not valid JSON", time.time() - start_time)
        except Exception as e:
            logger.error(f"Query processing error: {e}", exc_info=True)
            return self._error_response(question, str(e), time.time() - start_time)

    async def _get_schema_context(self, question: str) -> Dict[str, List[str]]:
        """Get relevant schema context for the question."""
        # Get schema from manager
        full_schema = self.schema_manager.get_schema()

        if not full_schema:
            # Load schema if not available
            await self.schema_manager.load_schema()
            full_schema = self.schema_manager.get_schema()

        # Extract relevant collections based on question keywords
        question_lower = question.lower()
        relevant_collections = {}

        # Determine which collections are relevant
        if any(word in question_lower for word in ["product", "item", "sku"]):
            relevant_collections["product"] = ["id", "name", "price", "category_id", "shop_id", "status"]

        if any(word in question_lower for word in ["category", "categories"]):
            relevant_collections["category"] = ["id", "name", "parent_id", "shop_id"]

        if any(word in question_lower for word in ["order", "sale", "purchase", "transaction"]):
            relevant_collections["order"] = ["id", "order_number", "user_id", "grand_total", "shop_id", "created_at"]

        if any(word in question_lower for word in ["customer", "user", "buyer"]):
            relevant_collections["customer"] = ["id", "name", "email", "phone", "total_spent"]

        if any(word in question_lower for word in ["inventory", "stock"]):
            relevant_collections["inventory"] = ["product_id", "quantity", "shop_id"]

        # If no specific collection detected, include main ones
        if not relevant_collections:
            relevant_collections = {
                "product": ["id", "name", "price", "shop_id"],
                "order": ["id", "grand_total", "shop_id"],
                "category": ["id", "name", "shop_id"]
            }

        return relevant_collections

    def _build_llm_prompt(self, question: str, shop_id: int, schema_context: Dict[str, List[str]]) -> str:
        """Build strict prompt that ensures only valid JSON output."""
        collections_info = ", ".join(schema_context.keys())

        # Build field info
        field_info = []
        for coll, fields in schema_context.items():
            field_info.append(f"{coll}: [{', '.join(fields)}]")
        fields_str = "\n".join(field_info)

        prompt = f"""You are a MongoDB query generator. Generate ONLY valid JSON.

User question: "{question}"
Shop ID: {shop_id}

Available collections and fields:
{fields_str}

RULES:
1. Return ONLY valid JSON, no explanations or markdown
2. Include $match for shop_id where applicable
3. Use singular collection names (product not products, order not orders)
4. For count queries, use {{"$count": "count"}}
5. For limits, use {{"$limit": n}}
6. Answer template should use placeholders like {{count}}, {{total}}, {{name}}

Respond with ONLY this JSON structure:
{{
  "pipeline": [...],
  "collection": "collection_name",
  "answer_template": "Natural language template with {{placeholders}}"
}}"""

        return prompt

    def _parse_llm_response(self, raw_response: str) -> Dict[str, Any]:
        """Parse LLM response, handling markdown and extra text."""
        # First, try direct JSON parsing
        try:
            return json.loads(raw_response)
        except json.JSONDecodeError:
            pass

        # Remove markdown code fences if present
        cleaned = re.sub(r'```(?:json)?\s*|\s*```', '', raw_response, flags=re.IGNORECASE)
        cleaned = cleaned.strip()

        # Try to extract JSON object
        json_match = re.search(r'\{.*\}', cleaned, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass

        # If all parsing fails, raise error
        raise json.JSONDecodeError(
            f"Could not parse JSON from LLM response: {raw_response[:200]}...",
            raw_response, 0
        )

    def _ensure_shop_filter(self, pipeline: List[Dict], shop_id: int, collection: str) -> List[Dict]:
        """Ensure shop_id filter is in pipeline for multi-tenant safety."""
        if not pipeline:
            return [{"$match": {"shop_id": shop_id}}]

        # Check if first stage has shop_id
        if pipeline and "$match" in pipeline[0]:
            if "shop_id" not in pipeline[0]["$match"]:
                pipeline[0]["$match"]["shop_id"] = shop_id
        elif collection != "category":  # Categories might not have shop_id
            # Insert $match as first stage
            pipeline.insert(0, {"$match": {"shop_id": shop_id}})

        return pipeline

    def _format_answer(self, template: str, results: List[Dict], question: str) -> str:
        """
        Format answer by replacing template placeholders with actual values.

        Examples:
        - "You have {count} categories" -> "You have 141 categories"
        - "Total revenue is ${total}" -> "Total revenue is $5000.00"
        """
        if not results:
            return "No results found for your query."

        # For single result (like count or sum)
        if len(results) == 1 and isinstance(results[0], dict):
            data = results[0]

            # Try to replace all placeholders in template
            try:
                # Use string format with the result dictionary
                answer = template
                for key, value in data.items():
                    placeholder = "{" + key + "}"
                    if placeholder in answer:
                        # Format numbers nicely
                        if isinstance(value, (int, float)) and "price" in key.lower() or "total" in key.lower() or "revenue" in key.lower():
                            answer = answer.replace(placeholder, f"${value:,.2f}")
                        elif isinstance(value, (int, float)):
                            answer = answer.replace(placeholder, f"{value:,}")
                        else:
                            answer = answer.replace(placeholder, str(value))

                # Clean up any remaining placeholders
                answer = re.sub(r'\{[^}]+\}', '(unknown)', answer)
                return answer

            except Exception as e:
                logger.warning(f"Template formatting failed: {e}")
                return f"Found {len(results)} result(s) for your query."

        # For multiple results
        elif len(results) > 1:
            # Check if template has placeholders for lists
            if "{list}" in template or "{results}" in template:
                # Format as a list
                items = []
                for r in results[:10]:  # Limit to 10 items
                    if "name" in r:
                        items.append(r["name"])
                    elif "title" in r:
                        items.append(r["title"])
                    else:
                        items.append(str(r))

                list_str = ", ".join(items)
                answer = template.replace("{list}", list_str).replace("{results}", list_str)
                answer = answer.replace("{count}", str(len(results)))
                return answer
            else:
                # Generic multi-result answer
                return f"{template} (Found {len(results)} results)"

        # Fallback
        return template

    def _error_response(self, question: str, error: str, duration: float) -> Dict[str, Any]:
        """Generate error response."""
        return {
            "success": False,
            "question": question,
            "answer": f"Unable to process query: {error}",
            "results": [],
            "metadata": {
                "error": error,
                "duration": round(duration, 3),
                "method": "ai_error"
            }
        }


# Global instance
ai_query_builder = AIQueryBuilder()