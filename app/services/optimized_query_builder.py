"""Optimized query builder with system prompt and single LLM call."""

import json
import time
import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from app.services.ollama_client import ollama_client
from app.services.schema_manager import schema_manager
from app.services.validator import pipeline_validator, safe_parse_json
from app.config import settings
from app.utils.logger import logger


class OptimizedQueryBuilder:
    """Optimized query builder with production-ready features."""

    def __init__(self):
        self.validator = pipeline_validator
        self.schema_manager = schema_manager
        self._system_prompt: Optional[str] = None
        self._template_registry = self._initialize_templates()

    def _initialize_templates(self) -> Dict[str, Dict[str, Any]]:
        """Initialize template registry for common queries."""
        return {
            "count_products": {
                "patterns": ["how many products", "total products", "count products"],
                "pipeline": [
                    {"$match": {"shop_id": "{shop_id}"}},
                    {"$count": "count"}
                ],
                "collection": "product",
                "answer_template": "You have {count} products in your shop."
            },
            "count_active_products": {
                "patterns": ["active products", "total active products"],
                "pipeline": [
                    {"$match": {"shop_id": "{shop_id}", "status": "active"}},
                    {"$count": "count"}
                ],
                "collection": "product",
                "answer_template": "You have {count} active products."
            },
            "total_sales": {
                "patterns": ["total sales", "total revenue", "revenue"],
                "pipeline": [
                    {"$match": {"shop_id": "{shop_id}"}},
                    {"$group": {"_id": None, "total": {"$sum": "$total"}}}
                ],
                "collection": "order",
                "answer_template": "Your total sales are ${total:,.2f}"
            },
            "sales_yesterday": {
                "patterns": ["sales yesterday", "yesterday's revenue", "yesterday sales"],
                "pipeline": [
                    {"$match": {
                        "shop_id": "{shop_id}",
                        "created_at": {
                            "$gte": "{yesterday_start}",
                            "$lt": "{today_start}"
                        }
                    }},
                    {"$group": {"_id": None, "total": {"$sum": "$total"}}}
                ],
                "collection": "order",
                "answer_template": "Your sales yesterday were ${total:,.2f}"
            },
            "count_orders": {
                "patterns": ["how many orders", "total orders", "count orders"],
                "pipeline": [
                    {"$match": {"shop_id": "{shop_id}"}},
                    {"$count": "count"}
                ],
                "collection": "order",
                "answer_template": "You have {count} orders."
            },
            "orders_today": {
                "patterns": ["orders today", "today's orders", "how many orders today"],
                "pipeline": [
                    {"$match": {
                        "shop_id": "{shop_id}",
                        "created_at": {"$gte": "{today_start}"}
                    }},
                    {"$count": "count"}
                ],
                "collection": "order",
                "answer_template": "You have {count} orders today."
            },
            "top_products": {
                "patterns": ["top products", "best selling", "most popular products"],
                "pipeline": [
                    {"$match": {"shop_id": "{shop_id}"}},
                    {"$group": {
                        "_id": "$product_id",
                        "count": {"$sum": 1},
                        "name": {"$first": "$product_name"}
                    }},
                    {"$sort": {"count": -1}},
                    {"$limit": 5}
                ],
                "collection": "order_product",
                "answer_template": "Your top products are listed above."
            },
            "low_stock": {
                "patterns": ["low stock", "out of stock", "inventory low"],
                "pipeline": [
                    {"$match": {"shop_id": "{shop_id}", "quantity": {"$lt": 10}}},
                    {"$project": {"name": 1, "quantity": 1, "sku": 1}},
                    {"$limit": 10}
                ],
                "collection": "inventory",
                "answer_template": "Products with low stock are shown above."
            },
            "recent_orders": {
                "patterns": ["recent orders", "latest orders", "new orders"],
                "pipeline": [
                    {"$match": {"shop_id": "{shop_id}"}},
                    {"$sort": {"created_at": -1}},
                    {"$limit": 10},
                    {"$project": {"order_id": 1, "total": 1, "status": 1, "created_at": 1}}
                ],
                "collection": "order",
                "answer_template": "Your recent orders are shown above."
            },
            "customer_count": {
                "patterns": ["how many customers", "total customers", "customer count"],
                "pipeline": [
                    {"$match": {"shop_id": "{shop_id}"}},
                    {"$count": "count"}
                ],
                "collection": "customer",
                "answer_template": "You have {count} customers."
            },
            "category_count": {
                "patterns": ["how many categories", "total categories", "count categories", "categories do i have"],
                "pipeline": [
                    {"$match": {"shop_id": "{shop_id}"}},
                    {"$count": "count"}
                ],
                "collection": "category",
                "answer_template": "You have {count} categories in your shop."
            },
            "list_categories": {
                "patterns": ["list categories", "show categories", "all categories", "my categories"],
                "pipeline": [
                    {"$match": {"shop_id": "{shop_id}"}},
                    {"$limit": 20}
                ],
                "collection": "category",
                "answer_template": "Here are your categories."
            },
            "compare_sales_june_july": {
                "patterns": ["compare sales between june and july", "june vs july", "sales june july"],
                "pipeline": [
                    {"$match": {"shop_id": "{shop_id}"}},
                    {"$facet": {
                        "june": [
                            {"$match": {
                                "created_at": {
                                    "$gte": "2024-06-01T00:00:00",
                                    "$lt": "2024-07-01T00:00:00"
                                }
                            }},
                            {"$group": {"_id": None, "total": {"$sum": "$grand_total"}, "count": {"$sum": 1}}}
                        ],
                        "july": [
                            {"$match": {
                                "created_at": {
                                    "$gte": "2024-07-01T00:00:00",
                                    "$lt": "2024-08-01T00:00:00"
                                }
                            }},
                            {"$group": {"_id": None, "total": {"$sum": "$grand_total"}, "count": {"$sum": 1}}}
                        ]
                    }}
                ],
                "collection": "order",
                "answer_template": "Sales Comparison:\nJune: {june} orders, Total: ${june_total:,.2f}\nJuly: {july} orders, Total: ${july_total:,.2f}"
            }
        }

    def get_smart_schema_context(self, intent: str, question: str) -> Dict[str, Any]:
        """
        Get only relevant schema based on intent and question.

        Args:
            intent: Detected intent (product, order, customer, etc.)
            question: User's question for additional context

        Returns:
            Filtered schema with only relevant collections
        """
        # Intent to collection mapping
        intent_to_collections = {
            "product": ["product", "category", "sku", "inventory", "specification"],
            "order": ["order", "order_product", "payment", "delivery_charge"],
            "customer": ["customer", "order", "address", "review"],
            "inventory": ["inventory", "product", "sku", "warehouse"],
            "sales": ["order", "order_product", "payment", "invoice"],
            "category": ["category", "product"],
            "general": ["product", "order", "customer"]  # Fallback
        }

        # Get relevant collection names
        relevant_collections = intent_to_collections.get(intent, intent_to_collections["general"])

        # Build minimal schema with only relevant collections
        schema_context = {
            "collections": {},
            "key_relationships": []
        }

        full_schema = self.schema_manager.get_schema()
        if not full_schema:
            return schema_context

        # Extract only relevant collections
        for collection_name in relevant_collections:
            if collection_name in full_schema.get("collections", {}):
                collection_info = full_schema["collections"][collection_name]
                # Include only essential field info
                schema_context["collections"][collection_name] = {
                    "document_count": collection_info.get("document_count", 0),
                    "key_fields": self._extract_key_fields(collection_info.get("fields", {})),
                    "has_shop_id": "shop_id" in collection_info.get("fields", {})
                }

        # Add relevant relationships
        for rel in full_schema.get("relationships", []):
            if (rel.get("from_collection") in relevant_collections or
                rel.get("to_collection") in relevant_collections):
                schema_context["key_relationships"].append({
                    "from": rel.get("from_collection"),
                    "to": rel.get("to_collection"),
                    "field": rel.get("from_field")
                })

        return schema_context

    def _extract_key_fields(self, fields: Dict[str, Any]) -> List[str]:
        """Extract only the most important fields for LLM context."""
        # Priority fields to always include if present
        priority_fields = [
            "shop_id", "_id", "name", "title", "total", "amount", "price",
            "status", "created_at", "updated_at", "quantity", "count",
            "customer_id", "product_id", "order_id", "sku", "email"
        ]

        key_fields = []
        for field_name in priority_fields:
            if field_name in fields:
                key_fields.append(field_name)

        # Add other fields up to a limit
        for field_name in fields:
            if field_name not in key_fields and len(key_fields) < 15:
                key_fields.append(field_name)

        return key_fields

    def build_system_prompt(self, force_refresh: bool = False, intent: str = "general", question: str = "") -> str:
        """Build optimized system prompt with smart schema context."""
        # Get smart schema context based on intent
        schema_context = self.get_smart_schema_context(intent, question)

        # Format schema context compactly
        collections_str = ""
        for coll_name, coll_info in schema_context["collections"].items():
            fields = ", ".join(coll_info["key_fields"][:10])  # Limit fields
            collections_str += f"- {coll_name}: [{fields}]\n"

        # Build compact system prompt
        system_prompt = f"""You are a MongoDB expert. Generate aggregation pipelines for an e-commerce database.

AVAILABLE COLLECTIONS:
{collections_str}

RULES:
1. Return ONLY valid JSON: {{"pipeline": [...], "answer_template": "...", "collection": "..."}}
2. ALWAYS use shop_id in $match for multi-tenant safety
3. Use SINGULAR collection names (product, order, customer)
4. Keep pipelines simple and efficient
5. Include placeholders in answer_template matching result fields"""

        return system_prompt

    def check_template_match(self, question: str) -> Optional[Tuple[str, Dict[str, Any]]]:
        """Check if question matches a template."""
        question_lower = question.lower()

        for template_id, template in self._template_registry.items():
            for pattern in template["patterns"]:
                if pattern in question_lower:
                    logger.info(f"Template match found: {template_id}")
                    return template_id, template

        return None

    def _generate_fallback_query(
        self,
        question: str,
        shop_id: int
    ) -> tuple:
        """
        Generate intelligent fallback query when LLM times out.
        This uses pattern matching and heuristics instead of LLM.
        """
        question_lower = question.lower()

        # Extract numbers from question
        import re
        numbers = re.findall(r'\b(\d+)\b', question_lower)
        limit = int(numbers[0]) if numbers else 10

        # Determine collection based on keywords
        if any(word in question_lower for word in ["product", "item", "sku", "catalog"]):
            collection = "product"
            if "list" in question_lower or "show" in question_lower or "provide" in question_lower:
                # Simple listing query
                pipeline = [
                    {"$match": {"shop_id": shop_id}},
                    {"$limit": limit}
                ]
                answer_template = f"Here are {limit} products from your shop."
            elif "count" in question_lower or "how many" in question_lower:
                # Count query
                pipeline = [
                    {"$match": {"shop_id": shop_id}},
                    {"$count": "count"}
                ]
                answer_template = "You have {count} products."
            else:
                # Default product query
                pipeline = [
                    {"$match": {"shop_id": shop_id}},
                    {"$limit": limit}
                ]
                answer_template = "Here are the requested products."

        elif any(word in question_lower for word in ["order", "sale", "transaction", "purchase"]):
            collection = "order"
            if "list" in question_lower or "show" in question_lower:
                pipeline = [
                    {"$match": {"shop_id": shop_id}},
                    {"$sort": {"created_at": -1}},
                    {"$limit": limit}
                ]
                answer_template = f"Here are your {limit} most recent orders."
            elif "count" in question_lower or "how many" in question_lower:
                pipeline = [
                    {"$match": {"shop_id": shop_id}},
                    {"$count": "count"}
                ]
                answer_template = "You have {count} orders."
            elif "revenue" in question_lower or "sales" in question_lower:
                pipeline = [
                    {"$match": {"shop_id": shop_id}},
                    {"$group": {"_id": None, "total": {"$sum": "$grand_total"}}}
                ]
                answer_template = "Your total revenue is ${total:,.2f}."
            else:
                pipeline = [
                    {"$match": {"shop_id": shop_id}},
                    {"$limit": limit}
                ]
                answer_template = "Here are the requested orders."

        elif any(word in question_lower for word in ["customer", "client", "buyer", "user"]):
            collection = "customer"
            pipeline = [
                {"$match": {}},
                {"$limit": limit}
            ]
            answer_template = f"Here are {limit} customers."
        else:
            # Default to products for unknown queries
            collection = "product"
            pipeline = [
                {"$match": {"shop_id": shop_id}},
                {"$limit": 10}
            ]
            answer_template = "Here are the results for your query."

        logger.info(f"Fallback query generated: collection={collection}, limit={limit}")
        return pipeline, collection, answer_template

    def fill_template_variables(
        self,
        template: Dict[str, Any],
        shop_id: int
    ) -> Tuple[List[Dict[str, Any]], str]:
        """Fill template variables with actual values."""
        import copy

        # Deep copy to avoid modifying original
        pipeline = copy.deepcopy(template["pipeline"])
        answer_template = template["answer_template"]

        # Calculate date variables
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        yesterday = today - timedelta(days=1)

        # Variables to replace
        variables = {
            "{shop_id}": shop_id,
            "{today_start}": today.isoformat(),
            "{yesterday_start}": yesterday.isoformat(),
            "{today_end}": (today + timedelta(days=1)).isoformat()
        }

        # Replace in pipeline - need special handling for shop_id to keep it as integer
        pipeline_str = json.dumps(pipeline)
        for var, value in variables.items():
            if var == "{shop_id}":
                # Replace shop_id placeholder with actual integer value (not string)
                pipeline_str = pipeline_str.replace(f'"{var}"', str(value))
            else:
                pipeline_str = pipeline_str.replace(var, str(value))
        pipeline = json.loads(pipeline_str)

        return pipeline, answer_template

    async def build_optimized(
        self,
        question: str,
        shop_id: int,
        intent: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Build query with optimizations:
        1. Check template registry first
        2. Use system prompt for LLM calls
        3. Single LLM call returns both pipeline and answer template
        """
        # Step 1: Check template registry
        template_match = self.check_template_match(question)
        if template_match:
            template_id, template = template_match
            pipeline, answer_template = self.fill_template_variables(template, shop_id)

            return {
                "pipeline": pipeline,
                "answer_template": answer_template,
                "collection": template["collection"],
                "method": "template",
                "template_id": template_id,
                "execution_time": 0.01  # Templates are instant
            }

        # Step 2: Use LLM with optimized prompt
        start_time = time.time()

        try:
            # Use generate API for better performance
            # Build a single optimized prompt
            schema_context = self.get_smart_schema_context(intent, question)
            collections_info = ", ".join(schema_context["collections"].keys())

            # Clear, explicit prompt for clean JSON response
            # Determine the correct collection based on question context
            question_lower = question.lower()

            # Better collection inference
            if "categor" in question_lower:
                example_collection = "category"
            elif "product" in question_lower or "item" in question_lower:
                example_collection = "product"
            elif "order" in question_lower or "sale" in question_lower or "revenue" in question_lower:
                example_collection = "order"
            elif "customer" in question_lower:
                example_collection = "customer"
            else:
                example_collection = "product"

            # Build collections with field info for better context
            collections_detail = []
            for coll_name, coll_info in schema_context["collections"].items():
                fields_list = coll_info.get("key_fields", [])
                collections_detail.append(f"{coll_name} (fields: {', '.join(fields_list[:8])})")

            collections_info_detailed = ", ".join(collections_detail) if collections_detail else collections_info

            # Import datetime for date handling
            import datetime
            current_year = datetime.datetime.now().year

            optimized_prompt = f"""Generate MongoDB aggregation pipeline for: {question}
Shop ID: {shop_id}
Available collections: {collections_info_detailed}

IMPORTANT: Choose the correct collection based on the question context:
- Use 'category' collection for category-related queries
- Use 'product' collection for product-related queries
- Use 'order' collection for order/sales/revenue queries (has created_at field for dates)
- Use 'customer' collection for customer queries

For date queries (june, july, months, etc.):
- Use ISO date format: "2024-06-01T00:00:00" for dates
- For comparing months, use $facet with separate pipelines for each month
- Current year is {current_year}
- Month ranges: June = 06-01 to 07-01, July = 07-01 to 08-01

For counting queries, use {{"$count": "count"}} stage.
For sum/revenue queries, use {{"$group": {{"_id": null, "total": {{"$sum": "$grand_total"}}}}}}

Respond with ONLY valid JSON in this exact format, no other text:
{{
  "pipeline": [
    {{"$match": {{"shop_id": {shop_id}}}}},
    {{"$count": "count"}}
  ],
  "collection": "{example_collection}",
  "answer_template": "Results shown above."
}}"""

            logger.debug(f"LLM Prompt: {optimized_prompt[:200]}...")
            logger.debug(f"Collections available: {collections_info}")

            # No timeout - let LLM take as long as it needs
            logger.info(f"Calling LLM for query: {question[:50]}...")
            response = await ollama_client.generate(
                prompt=optimized_prompt,
                model=settings.PIPELINE_MODEL,
                temperature=0.1,
                max_tokens=200,  # Keep response concise
                stream=False  # Disable streaming for faster response
            )
            logger.info(f"LLM responded in {time.time() - start_time:.2f} seconds")

            # Parse response
            logger.debug(f"Raw LLM response: {response[:500]}...")
            result = safe_parse_json(response)

            if result is None:
                logger.warning(f"Failed to parse JSON from LLM response: {response[:200]}...")
            elif not isinstance(result, dict):
                logger.warning(f"LLM response is not a dictionary: {type(result)}")
            else:
                # Validate pipeline
                pipeline = result.get("pipeline", [])
                is_valid, error = self.validator.validate_pipeline(pipeline)

                if is_valid:
                    return {
                        "pipeline": pipeline,
                        "answer_template": result.get("answer_template", "Query completed successfully."),
                        "collection": result.get("collection", "order"),  # Fixed: default to "order" not "orders"
                        "method": "llm_optimized",
                        "execution_time": time.time() - start_time
                    }
                else:
                    logger.warning(f"Invalid pipeline from LLM: {error}")
                    logger.warning(f"Pipeline was: {pipeline}")

        except Exception as e:
            logger.error(f"Optimized query building failed: {e}")
            logger.error(f"Exception type: {type(e).__name__}")

        # Fallback to basic response - intelligently choose collection
        question_lower = question.lower()

        # Smart fallback collection selection
        if "categor" in question_lower:
            fallback_collection = "category"
            if "count" in question_lower or "how many" in question_lower:
                fallback_pipeline = [{"$match": {"shop_id": shop_id}}, {"$count": "count"}]
                fallback_answer = "You have {count} categories."
            else:
                fallback_pipeline = [{"$match": {"shop_id": shop_id}}, {"$limit": 10}]
                fallback_answer = "Here are your categories."
        elif "product" in question_lower:
            fallback_collection = "product"
            if "count" in question_lower or "how many" in question_lower:
                fallback_pipeline = [{"$match": {"shop_id": shop_id}}, {"$count": "count"}]
                fallback_answer = "You have {count} products."
            else:
                fallback_pipeline = [{"$match": {"shop_id": shop_id}}, {"$limit": 10}]
                fallback_answer = "Here are your products."
        elif "order" in question_lower or "revenue" in question_lower or "sale" in question_lower:
            fallback_collection = "order"
            if "count" in question_lower or "how many" in question_lower:
                fallback_pipeline = [{"$match": {"shop_id": shop_id}}, {"$count": "count"}]
                fallback_answer = "You have {count} orders."
            elif "revenue" in question_lower or "total" in question_lower:
                fallback_pipeline = [
                    {"$match": {"shop_id": shop_id}},
                    {"$group": {"_id": None, "total": {"$sum": "$grand_total"}}}
                ]
                fallback_answer = "Your total revenue is ${total:,.2f}."
            else:
                fallback_pipeline = [{"$match": {"shop_id": shop_id}}, {"$limit": 10}]
                fallback_answer = "Here are your orders."
        elif "customer" in question_lower:
            fallback_collection = "customer"
            if "count" in question_lower or "how many" in question_lower:
                fallback_pipeline = [{"$match": {}}, {"$count": "count"}]
                fallback_answer = "You have {count} customers."
            else:
                fallback_pipeline = [{"$match": {}}, {"$limit": 10}]
                fallback_answer = "Here are your customers."
        else:
            # Default fallback
            fallback_collection = "product"
            fallback_pipeline = [{"$match": {"shop_id": shop_id}}, {"$limit": 10}]
            fallback_answer = "Here are the results for your query."

        logger.info(f"Using intelligent fallback: collection={fallback_collection}")

        return {
            "pipeline": fallback_pipeline,
            "answer_template": fallback_answer,
            "collection": fallback_collection,
            "method": "fallback",
            "execution_time": time.time() - start_time
        }



# Global instance
optimized_query_builder = OptimizedQueryBuilder()