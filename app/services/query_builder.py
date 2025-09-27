"""Query builder that generates MongoDB pipelines from intents."""

import json
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from app.services.templates import templates
from app.services.ollama_client import ollama_client
from app.services.validator import pipeline_validator, safe_parse_json
from app.services.schema_manager import schema_manager
from app.services.intent_classifier import QueryIntent
from app.config import settings, COLLECTIONS
from app.utils.logger import logger


class QueryBuilder:
    """Build MongoDB aggregation pipelines from classified intents."""

    def __init__(self):
        self.templates = templates
        self.validator = pipeline_validator

    async def build_pipeline(
        self,
        intent_data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Build aggregation pipeline from intent data.

        Args:
            intent_data: Classified intent with entities

        Returns:
            MongoDB aggregation pipeline
        """
        intent = intent_data.get("intent", "unknown")
        entities = intent_data.get("entities", {})
        raw_question = intent_data.get("raw_question", "")
        method = intent_data.get("method", "unknown")

        # Try template-based approach first if enabled
        if settings.USE_TEMPLATES_FIRST and method == "rules":
            template_pipeline = self._build_from_template(intent, entities)
            if template_pipeline:
                logger.info(f"Using template for intent: {intent}")
                return template_pipeline

        # Fall back to primary LLM generation
        llm_pipeline = await self._build_from_llm(raw_question, intent_data, settings.PIPELINE_MODEL)
        if llm_pipeline:
            logger.info(f"Using primary LLM-generated pipeline for intent: {intent}")
            return llm_pipeline

        # Fall back to code-focused model
        logger.info(f"Primary LLM failed, trying code model for: {raw_question}")
        code_pipeline = await self._build_from_llm(raw_question, intent_data, settings.CODE_MODEL)
        if code_pipeline:
            logger.info(f"Using code model-generated pipeline for intent: {intent}")
            return code_pipeline

        # Final fallback: basic count query
        logger.warning(f"All models failed to build pipeline, using fallback for: {raw_question}")
        return self._fallback_pipeline()

    def _build_from_template(
        self,
        intent: str,
        entities: Dict[str, Any]
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Build pipeline using pre-defined templates.

        Args:
            intent: Query intent
            entities: Extracted entities

        Returns:
            Pipeline or None if no template matches
        """
        collection = entities.get("collection", "orders")
        raw_question = entities.get("raw_question", "")

        try:
            # Count queries
            if intent == QueryIntent.COUNT.value or "how many" in raw_question.lower() or "total" in raw_question.lower():
                # Build match filter for active products
                match_filter = {}

                # Check for "active" in the question
                if "active" in raw_question.lower():
                    match_filter["status"] = "active"

                # For product count queries
                if "product" in raw_question.lower():
                    if match_filter:
                        return [
                            {"$match": match_filter},
                            {"$count": "count"}
                        ]
                    return [
                        {"$count": "count"}
                    ]
                # For order/customer counts
                if "order" in raw_question.lower() or collection == "orders":
                    return [
                        {"$count": "count"}
                    ]
                match = self._build_match_filter(entities)
                return self.templates.count_template(collection, match)

            # Ranking queries
            elif intent == QueryIntent.RANK.value:
                limit = entities.get("limit", 10)
                if "customer" in str(entities):
                    return self.templates.rank_template(
                        "orders",
                        "customer_id",
                        "total",
                        limit
                    )
                elif "product" in str(entities):
                    return self.templates.rank_template(
                        "orders",
                        "items.product_id",
                        "items.quantity",
                        limit
                    )

            # Time series queries
            elif intent == QueryIntent.TIME_SERIES.value:
                return self.templates.time_series_template(
                    collection,
                    "date",
                    "total",
                    entities.get("granularity", "day")
                )

            # Product search
            elif intent == QueryIntent.SEARCH.value and collection == "products":
                return self.templates.product_search_template(
                    entities.get("search_term", ""),
                    entities.get("category"),
                    entities.get("min_price"),
                    entities.get("max_price")
                )

            # Customer analytics
            elif intent == QueryIntent.CUSTOMER.value:
                return self.templates.customer_analytics_template(
                    entities.get("metric", "total_spent"),
                    entities.get("limit", 10)
                )

            # Order status
            elif intent == QueryIntent.ORDER.value:
                return self.templates.order_status_template(
                    entities.get("status"),
                    entities.get("date_range_days")
                )

            # Inventory alerts
            elif intent == QueryIntent.INVENTORY.value:
                return self.templates.inventory_alert_template(
                    entities.get("threshold", 10)
                )

            # Sales analytics
            elif intent == QueryIntent.SALES.value:
                # For revenue queries, return aggregation that sums total
                if "revenue" in raw_question.lower() or "total" in raw_question.lower():
                    return [
                        {"$group": {
                            "_id": None,
                            "total_revenue": {"$sum": "$total"}
                        }}
                    ]
                elif "category" in str(entities):
                    return self.templates.sales_by_category_template(
                        entities.get("date_range_days", 30)
                    )
                else:
                    return self.templates.average_order_value_template(
                        entities.get("group_by", "month")
                    )

        except Exception as e:
            logger.error(f"Template building failed: {e}")

        return None

    async def _build_from_llm(
        self,
        question: str,
        intent_data: Dict[str, Any],
        model: str = None
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Generate pipeline using LLM.

        Args:
            question: Original user question
            intent_data: Intent classification data
            model: Model name to use (defaults to PIPELINE_MODEL)

        Returns:
            Pipeline or None if generation fails
        """
        try:
            # Use provided model or default
            if model is None:
                model = settings.PIPELINE_MODEL

            # Build context-aware prompt
            prompt = self._create_llm_prompt(question, intent_data, model)

            # Generate pipeline with shorter timeout for faster models
            response = await ollama_client.generate(
                prompt=prompt,
                model=model,
                temperature=0.1,
                max_tokens=800  # Reduced for faster generation
            )

            # Parse and validate pipeline
            pipeline = safe_parse_json(response)
            if pipeline and isinstance(pipeline, list):
                # Validate pipeline
                is_valid, error = self.validator.validate_pipeline(pipeline)
                if is_valid:
                    return pipeline
                else:
                    logger.warning(f"Pipeline validation failed: {error}")

        except Exception as e:
            logger.error(f"LLM pipeline generation failed: {e}")

        return None

    def _create_llm_prompt(self, question: str, intent_data: Dict[str, Any], model: str = None) -> str:
        """Create prompt for LLM pipeline generation."""
        # Get dynamic schema from schema manager
        schema_context = schema_manager.build_llm_context(include_examples=True)

        # If schema not loaded, fall back to basic schema
        if not schema_manager.get_schema():
            logger.warning("Schema not loaded, using fallback schema")
            collections_schema = """
Collections:
- products: _id, name, category, price, description, sku, brand, stock
- customers: _id, customer_id, name, email, city, country, total_orders, total_spent, loyalty_tier
- orders: _id, order_number, customer_id, date, total, status, items[], shop_id
- inventory: _id, product_id, quantity, warehouse, last_updated
"""
        else:
            collections_schema = schema_context

        examples = """
STEP-BY-STEP REASONING EXAMPLES:

Q: "How many orders were placed last month?"
THINKING: User wants COUNT of orders with date filter
PIPELINE: [
  {"$match": {"date": {"$gte": "2024-08-01", "$lt": "2024-09-01"}}},
  {"$count": "count"}
]

Q: "List 5 products"
THINKING: User wants to LIST products with a limit, no special filtering
PIPELINE: [
  {"$match": {"shop_id": SHOP_ID}},
  {"$limit": 5},
  {"$project": {"name": 1, "price": 1, "category": 1}}
]

Q: "Top 5 customers by total spent"
THINKING: User wants RANKING of customers, need to sort and limit
PIPELINE: [
  {"$sort": {"total_spent": -1}},
  {"$limit": 5},
  {"$project": {"name": 1, "email": 1, "total_spent": 1}}
]

Q: "Count my products"
THINKING: User wants COUNT of products, simple aggregation
PIPELINE: [
  {"$match": {"shop_id": SHOP_ID}},
  {"$count": "count"}
]

Q: "Show me my orders"
THINKING: User wants to LIST orders, simple query with limit
PIPELINE: [
  {"$match": {"shop_id": SHOP_ID}},
  {"$limit": 10},
  {"$project": {"order_number": 1, "date": 1, "total": 1, "status": 1}}
]
"""

        # Enhanced prompt for code models
        if model and "code" in model.lower():
            model_instruction = """You are an expert MongoDB aggregation pipeline code generator.
Focus on creating syntactically perfect, efficient MongoDB pipelines."""
        else:
            model_instruction = """You are a MongoDB aggregation pipeline generator for an e-commerce database."""

        # Simplified prompt for faster generation
        return f"""{model_instruction}

SCHEMA: {collections_schema if len(collections_schema) < 2000 else collections_schema[:2000] + "..."}

Query: "{question}"
Intent: {intent_data.get('intent', 'unknown')}
Collection: {intent_data.get('collection', 'unknown')}

Generate a MongoDB aggregation pipeline for this query.

RULES:
- Return ONLY valid JSON array
- Include shop_id filter in $match
- For counts: use $count stage
- For lists: add $limit (max 100)
- NO explanations, just JSON

Examples:
Count: [{{"$match": {{"shop_id": 1}}}}, {{"$count": "total"}}]
List: [{{"$match": {{"shop_id": 1}}}}, {{"$limit": 10}}]

JSON:"""

    def _build_match_filter(self, entities: Dict[str, Any]) -> Dict[str, Any]:
        """Build match filter from entities."""
        match = {}

        # Status filter
        if "status" in entities:
            match["status"] = entities["status"]

        # Category filter
        if "category" in entities:
            match["category"] = entities["category"]

        # Date range filter
        if "time_period" in entities:
            date_filter = self._parse_time_period(entities["time_period"])
            if date_filter:
                match["date"] = date_filter

        # Price range
        if "min_price" in entities or "max_price" in entities:
            price_filter = {}
            if "min_price" in entities:
                price_filter["$gte"] = entities["min_price"]
            if "max_price" in entities:
                price_filter["$lte"] = entities["max_price"]
            match["price"] = price_filter

        return match if match else None

    def _parse_time_period(self, time_period: str) -> Optional[Dict[str, str]]:
        """Parse time period string into date filter."""
        now = datetime.now()

        if "last week" in time_period:
            start_date = now - timedelta(weeks=1)
        elif "last month" in time_period:
            start_date = now - timedelta(days=30)
        elif "last year" in time_period:
            start_date = now - timedelta(days=365)
        elif "this week" in time_period:
            start_date = now - timedelta(days=now.weekday())
        elif "this month" in time_period:
            start_date = now.replace(day=1)
        elif "this year" in time_period:
            start_date = now.replace(month=1, day=1)
        else:
            return None

        return {
            "$gte": start_date.isoformat(),
            "$lt": now.isoformat()
        }

    def _fallback_pipeline(self) -> List[Dict[str, Any]]:
        """Return a basic fallback pipeline."""
        return [
            {"$limit": 10},
            {"$project": {"_id": 1}}
        ]


# Global query builder instance
query_builder = QueryBuilder()