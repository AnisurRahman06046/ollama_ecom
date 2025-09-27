"""Enhanced query processor with dual-path architecture and improved safety."""

import time
import re
import json
from typing import Dict, Any, List, Optional, Tuple
from enum import Enum
from app.core.database import mongodb_client
from app.services.ollama_client import ollama_client
from app.services.schema_manager import schema_manager
from app.config import settings
from app.utils.logger import logger


class QueryType(Enum):
    """Query type classification."""
    KPI_DETERMINISTIC = "kpi_deterministic"  # Known KPIs with deterministic functions
    OPEN_ENDED = "open_ended"  # Requires LLM generation
    ANALYTICAL = "analytical"  # Complex analytics
    EXPLORATORY = "exploratory"  # Data exploration


class EnhancedProcessor:
    """Enhanced processor with dual-path architecture."""

    def __init__(self):
        self.schema_manager = schema_manager
        self.kpi_handlers = self._init_kpi_handlers()

    def _init_kpi_handlers(self) -> Dict[str, callable]:
        """Initialize deterministic KPI handlers."""
        return {
            "total_sales": self._handle_total_sales,
            "product_count": self._handle_product_count,
            "order_count": self._handle_order_count,
            "customer_count": self._handle_customer_count,
            "average_order_value": self._handle_avg_order_value,
            "top_products": self._handle_top_products,
            "revenue_by_period": self._handle_revenue_by_period,
            "category_count": self._handle_category_count,
            "inventory_status": self._handle_inventory_status,
            "compare_months": self._handle_compare_months
        }

    async def process(
        self,
        question: str,
        shop_id: Optional[int] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Main processing pipeline with dual-path architecture.

        Args:
            question: User's natural language query
            shop_id: Shop identifier for multi-tenant filtering
            context: Additional context

        Returns:
            Processed query results
        """
        start_time = time.time()

        try:
            # Step 1: Preprocessing
            cleaned_question = self._preprocess_question(question)

            # Step 2: Intent Detection & Classification
            query_type, intent_data = await self._detect_intent(cleaned_question)

            # Step 3: Schema & Metadata Preparation
            schema_context = await self._prepare_schema_context(
                cleaned_question,
                intent_data,
                include_samples=True
            )

            # Step 4: Dual-path execution
            if query_type == QueryType.KPI_DETERMINISTIC:
                # Path A: Deterministic KPI execution
                result = await self._execute_deterministic_kpi(
                    intent_data["kpi_type"],
                    shop_id,
                    intent_data.get("parameters", {})
                )
            else:
                # Path B: LLM-generated query
                result = await self._execute_llm_query(
                    cleaned_question,
                    shop_id,
                    schema_context,
                    intent_data
                )

            # Step 5: Validation & Safety Check
            self._validate_results(result)

            # Step 6: NLP Formatting
            formatted_answer = await self._format_nlp_response(
                question=cleaned_question,
                results=result.get("results", []),
                metadata=result.get("metadata", {})
            )

            # Step 7: Final Response
            return {
                "success": True,
                "question": question,
                "answer": formatted_answer,
                "results": result.get("results", [])[:100],  # Limit results
                "metadata": {
                    **result.get("metadata", {}),
                    "query_type": query_type.value,
                    "duration": round(time.time() - start_time, 3)
                }
            }

        except Exception as e:
            logger.error(f"Enhanced processing error: {e}", exc_info=True)
            return {
                "success": False,
                "question": question,
                "answer": f"Unable to process your query: {str(e)}",
                "error": str(e),
                "metadata": {
                    "duration": round(time.time() - start_time, 3)
                }
            }

    def _preprocess_question(self, question: str) -> str:
        """
        Clean and normalize the question.

        Args:
            question: Raw user question

        Returns:
            Cleaned question
        """
        # Remove extra whitespace
        cleaned = " ".join(question.split())

        # Fix common typos/variations
        replacements = {
            "whats": "what is",
            "dont": "don't",
            "cant": "can't",
            "wont": "won't",
            "isnt": "isn't",
            "arent": "aren't"
        }

        for old, new in replacements.items():
            cleaned = re.sub(r'\b' + old + r'\b', new, cleaned, flags=re.IGNORECASE)

        return cleaned

    async def _detect_intent(self, question: str) -> Tuple[QueryType, Dict[str, Any]]:
        """
        Detect intent and classify query type.

        Args:
            question: Cleaned question

        Returns:
            Query type and intent data
        """
        question_lower = question.lower()

        # Check for deterministic KPIs first
        kpi_patterns = {
            "total_sales": [r"total sales", r"revenue", r"total revenue"],
            "product_count": [r"how many products", r"count.*products", r"number of products"],
            "order_count": [r"how many orders", r"count.*orders", r"number of orders"],
            "customer_count": [r"how many customers", r"count.*customers", r"number of customers"],
            "average_order_value": [r"average order", r"avg order", r"mean order value"],
            "top_products": [r"top \d+ products", r"best selling", r"most popular products"],
            "revenue_by_period": [r"revenue by", r"sales by month", r"sales by week"],
            "category_count": [r"how many categories", r"count.*categories", r"number of categories"],
            "inventory_status": [r"low stock", r"out of stock", r"inventory status"],
            "compare_months": [r"compare.*month", r"comparison.*month", r"june.*july", r"month.*vs", r"month.*comparison"]
        }

        for kpi_type, patterns in kpi_patterns.items():
            for pattern in patterns:
                if re.search(pattern, question_lower):
                    # Extract parameters
                    parameters = {"question": question}  # Always include the original question

                    # Extract numbers
                    numbers = re.findall(r'\d+', question)
                    if numbers and "top" in question_lower:
                        parameters["limit"] = int(numbers[0])

                    # Extract time periods
                    time_match = re.search(r'(last|this) (day|week|month|year)', question_lower)
                    if time_match:
                        parameters["time_period"] = time_match.group(0)

                    return QueryType.KPI_DETERMINISTIC, {
                        "kpi_type": kpi_type,
                        "parameters": parameters
                    }

        # Check for analytical queries
        if any(word in question_lower for word in ["analyze", "compare", "trend", "correlation"]):
            return QueryType.ANALYTICAL, {"intent": "analytical"}

        # Check for exploratory queries
        if any(word in question_lower for word in ["explore", "what if", "show me", "list"]):
            return QueryType.EXPLORATORY, {"intent": "exploratory"}

        # Default to open-ended
        return QueryType.OPEN_ENDED, {"intent": "open_ended"}

    async def _prepare_schema_context(
        self,
        question: str,
        intent_data: Dict[str, Any],
        include_samples: bool = True
    ) -> Dict[str, Any]:
        """
        Prepare schema context with sample data.

        Args:
            question: User question
            intent_data: Intent classification data
            include_samples: Whether to include sample rows

        Returns:
            Schema context with samples
        """
        # Get base schema
        full_schema = self.schema_manager.get_schema()
        if not full_schema:
            await self.schema_manager.load_schema()
            full_schema = self.schema_manager.get_schema()

        # Determine relevant collections
        question_lower = question.lower()
        relevant_collections = {}

        # Map keywords to collections
        collection_keywords = {
            "product": ["product", "item", "sku", "merchandise"],
            "order": ["order", "sale", "purchase", "transaction", "revenue"],
            "customer": ["customer", "user", "buyer", "client"],
            "category": ["category", "categories", "type"],
            "inventory": ["inventory", "stock", "quantity"]
        }

        for collection, keywords in collection_keywords.items():
            if any(kw in question_lower for kw in keywords):
                relevant_collections[collection] = True

        # Default to main collections if none detected
        if not relevant_collections:
            relevant_collections = {"product": True, "order": True}

        # Build context with samples
        context = {}
        db = mongodb_client.database

        for collection_name in relevant_collections:
            if collection_name in full_schema:
                # Get collection info
                collection_info = {
                    "fields": list(full_schema[collection_name].get("fields", {}).keys())[:15],
                    "count": full_schema[collection_name].get("count", 0)
                }

                # Get sample rows if requested
                if include_samples:
                    try:
                        samples = await db[collection_name].find().limit(2).to_list(2)
                        # Remove MongoDB _id for cleaner samples
                        for sample in samples:
                            sample.pop("_id", None)
                        collection_info["samples"] = samples
                    except Exception as e:
                        logger.warning(f"Could not fetch samples for {collection_name}: {e}")
                        collection_info["samples"] = []

                context[collection_name] = collection_info

        return context

    async def _execute_deterministic_kpi(
        self,
        kpi_type: str,
        shop_id: Optional[int],
        parameters: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Execute deterministic KPI function.

        Args:
            kpi_type: Type of KPI to calculate
            shop_id: Shop filter
            parameters: KPI parameters

        Returns:
            KPI results
        """
        if kpi_type not in self.kpi_handlers:
            raise ValueError(f"Unknown KPI type: {kpi_type}")

        handler = self.kpi_handlers[kpi_type]
        return await handler(shop_id, parameters)

    async def _execute_llm_query(
        self,
        question: str,
        shop_id: Optional[int],
        schema_context: Dict[str, Any],
        intent_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Execute LLM-generated query.

        Args:
            question: User question
            shop_id: Shop filter
            schema_context: Schema with samples
            intent_data: Intent classification

        Returns:
            Query results
        """
        # Build enhanced prompt with samples
        prompt = self._build_enhanced_prompt(question, shop_id, schema_context)

        # Call LLM with timeout handling
        try:
            # Add timeout for LLM call (30 seconds max)
            import asyncio
            raw_response = await asyncio.wait_for(
                ollama_client.generate(
                    prompt=prompt,
                    model=settings.PIPELINE_MODEL,
                    temperature=0.1,
                    stream=False,
                    max_tokens=500  # Limit response size
                ),
                timeout=30.0
            )
        except asyncio.TimeoutError:
            logger.warning(f"LLM timeout for query: {question}")
            # Fallback to simple query
            return self._generate_simple_fallback(question, shop_id, schema_context)

        # Parse response
        parsed = self._parse_llm_json(raw_response)

        # Add safety filters
        pipeline = parsed.get("pipeline", [])
        collection = parsed.get("collection", "product")

        # Ensure shop filter
        if shop_id and collection != "category":
            pipeline = self._ensure_shop_filter(pipeline, shop_id)

        # Execute query with timeout
        results = await mongodb_client.execute_aggregation(
            collection_name=collection,
            pipeline=pipeline,
            max_time_ms=30000  # 30 second timeout
        )

        return {
            "results": results,
            "metadata": {
                "collection": collection,
                "pipeline_stages": len(pipeline),
                "method": "llm_generated"
            }
        }

    def _build_enhanced_prompt(
        self,
        question: str,
        shop_id: Optional[int],
        schema_context: Dict[str, Any]
    ) -> str:
        """Build enhanced LLM prompt with samples."""
        # Format schema with samples
        schema_info = []
        for collection, info in schema_context.items():
            fields = info.get("fields", [])
            samples = info.get("samples", [])

            schema_info.append(f"\nCollection: {collection}")
            schema_info.append(f"Fields: {', '.join(fields)}")

            if samples:
                schema_info.append("Sample documents:")
                for i, sample in enumerate(samples[:2], 1):
                    # Show compact sample
                    sample_str = json.dumps(sample, separators=(',', ':'))[:200]
                    schema_info.append(f"  {i}. {sample_str}")

        schema_str = "\n".join(schema_info)

        # Handle date/month comparisons specially
        current_year = 2024  # You may want to get this dynamically

        # Simplified, clearer prompt for better results
        prompt = f"""Generate MongoDB aggregation pipeline as JSON.

Question: "{question}"
Shop ID: {shop_id if shop_id else "all shops"}

Collections and main fields:
{schema_str}

IMPORTANT:
- Dates are stored as strings, use: {{"$toDate": "$created_at"}} to convert
- Always include shop_id filter as first stage
- Use correct collection: product, order, category (singular)

Common patterns:
- List items: {{"$match": {{"shop_id": {shop_id}}}}, {{"$limit": 5}}
- Count: {{"$match": {{"shop_id": {shop_id}}}}, {{"$count": "count"}}
- Filter by price: {{"$match": {{"shop_id": {shop_id}, "price": {{"$gte": 50, "$lte": 100}}}}}}
- Sort: {{"$sort": {{"created_at": -1}}}}

For "{question}", generate this JSON (no explanations):
{{
  "pipeline": [
    {{"$match": {{"shop_id": {shop_id}}}}},
    // ... other stages
  ],
  "collection": "collection_name"
}}

Return ONLY valid JSON:"""

        return prompt

    def _parse_llm_json(self, raw_response: str) -> Dict[str, Any]:
        """Parse JSON from LLM response with improved error handling."""
        # Log raw response for debugging
        logger.debug(f"Raw LLM response: {raw_response[:500]}")

        # First, try direct JSON parsing
        try:
            return json.loads(raw_response)
        except json.JSONDecodeError as e:
            logger.debug(f"Direct JSON parsing failed: {e}")

        # Remove markdown code blocks if present
        cleaned = re.sub(r'```(?:json)?\s*|\s*```', '', raw_response, flags=re.IGNORECASE)
        cleaned = cleaned.strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass

        # Try to extract JSON object
        json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', cleaned, re.DOTALL)
        if json_match:
            try:
                extracted = json_match.group()
                # Fix common JSON issues
                extracted = re.sub(r',\s*}', '}', extracted)  # Remove trailing commas
                extracted = re.sub(r',\s*]', ']', extracted)  # Remove trailing commas in arrays
                return json.loads(extracted)
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse extracted JSON: {e}")
                logger.debug(f"Extracted string: {extracted[:500]}")

        # If all parsing fails, log the response and raise error
        logger.error(f"Could not parse LLM response: {raw_response[:500]}")
        raise ValueError(f"Could not parse LLM response as JSON. Response started with: {raw_response[:100]}")

    def _ensure_shop_filter(self, pipeline: List[Dict], shop_id: int) -> List[Dict]:
        """Ensure shop_id filter for safety."""
        if not pipeline:
            return [{"$match": {"shop_id": shop_id}}]

        # Check first stage
        if "$match" in pipeline[0]:
            if "shop_id" not in pipeline[0]["$match"]:
                pipeline[0]["$match"]["shop_id"] = shop_id
        else:
            pipeline.insert(0, {"$match": {"shop_id": shop_id}})

        return pipeline

    def _generate_simple_fallback(
        self,
        question: str,
        shop_id: Optional[int],
        schema_context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Generate simple fallback query when LLM times out."""
        question_lower = question.lower()

        # Determine collection from question
        if any(word in question_lower for word in ["product", "item"]):
            collection = "product"
            pipeline = [
                {"$match": {"shop_id": shop_id}} if shop_id else {"$match": {}},
                {"$limit": 10}
            ]
        elif any(word in question_lower for word in ["order", "sale"]):
            collection = "order"
            pipeline = [
                {"$match": {"shop_id": shop_id}} if shop_id else {"$match": {}},
                {"$sort": {"created_at": -1}},
                {"$limit": 10}
            ]
        else:
            # Default fallback
            collection = "product"
            pipeline = [
                {"$match": {"shop_id": shop_id}} if shop_id else {"$match": {}},
                {"$limit": 5}
            ]

        # Filter empty stages
        pipeline = [stage for stage in pipeline if stage]

        return {
            "results": [],
            "metadata": {
                "collection": collection,
                "pipeline_stages": len(pipeline),
                "method": "fallback_timeout"
            }
        }

    def _validate_results(self, result: Dict[str, Any]) -> None:
        """
        Validate query results for safety.

        Args:
            result: Query execution result

        Raises:
            ValueError: If validation fails
        """
        # Check for destructive operations
        if "pipeline" in result.get("metadata", {}):
            pipeline = result["metadata"].get("pipeline", [])

            # Forbidden operations
            forbidden_ops = ["$out", "$merge", "$delete", "$remove", "$drop"]
            for stage in pipeline:
                for op in forbidden_ops:
                    if op in stage:
                        raise ValueError(f"Forbidden operation detected: {op}")

        # Check result size
        results = result.get("results", [])
        if len(results) > 10000:
            logger.warning(f"Large result set: {len(results)} documents")

    async def _format_nlp_response(
        self,
        question: str,
        results: List[Dict[str, Any]],
        metadata: Dict[str, Any]
    ) -> str:
        """
        Format natural language response.

        Args:
            question: Original question
            results: Query results
            metadata: Query metadata

        Returns:
            Natural language answer
        """
        if not results:
            return "No results found for your query."

        # Check for specific KPI types
        kpi_type = metadata.get("kpi", "")

        # Handle month comparison specially
        if kpi_type == "compare_months":
            months_compared = metadata.get("months_compared", ["June", "July"])

            # Check if we have a message about missing data
            if "message" in metadata and not results:
                return metadata["message"]

            if len(results) >= 2:
                month1_data = results[0]
                month2_data = results[1]

                # Calculate difference
                sales_diff = month2_data.get("total_sales", 0) - month1_data.get("total_sales", 0)
                diff_pct = (sales_diff / month1_data.get("total_sales", 1)) * 100 if month1_data.get("total_sales") else 0

                response = f"Sales Comparison - {months_compared[0]} vs {months_compared[1]}:\n\n"
                response += f"{month1_data.get('month', months_compared[0])}: ${month1_data.get('total_sales', 0):,.2f} "
                response += f"({month1_data.get('order_count', 0)} orders, avg: ${month1_data.get('avg_order', 0):,.2f})\n"
                response += f"{month2_data.get('month', months_compared[1])}: ${month2_data.get('total_sales', 0):,.2f} "
                response += f"({month2_data.get('order_count', 0)} orders, avg: ${month2_data.get('avg_order', 0):,.2f})\n\n"

                if sales_diff > 0:
                    response += f"📈 {months_compared[1]} had ${abs(sales_diff):,.2f} ({abs(diff_pct):.1f}%) more in sales"
                else:
                    response += f"📉 {months_compared[1]} had ${abs(sales_diff):,.2f} ({abs(diff_pct):.1f}%) less in sales"

                return response
            elif len(results) == 1:
                month_data = results[0]
                return f"Only found data for {month_data.get('month', 'one month')}: ${month_data.get('total_sales', 0):,.2f} in sales"

        # For simple counts
        if len(results) == 1 and "count" in results[0]:
            count = results[0]["count"]
            collection = metadata.get("collection", "items")
            return f"You have {count:,} {collection}."

        # For aggregations
        if len(results) == 1 and any(k in results[0] for k in ["total", "sum", "average"]):
            result = results[0]
            if "total" in result:
                return f"The total is ${result['total']:,.2f}" if "revenue" in question.lower() else f"The total is {result['total']:,}"
            if "average" in result:
                return f"The average is {result['average']:,.2f}"

        # For lists
        if len(results) > 1 and kpi_type != "compare_months":
            collection = metadata.get("collection", "results")
            return f"Found {len(results)} {collection}. Here are the top items."

        # Default
        return f"Query completed with {len(results)} result(s)."

    # Deterministic KPI Handlers

    async def _handle_total_sales(self, shop_id: Optional[int], params: Dict) -> Dict[str, Any]:
        """Calculate total sales."""
        pipeline = []

        if shop_id:
            pipeline.append({"$match": {"shop_id": shop_id}})

        # Handle time period
        if "time_period" in params:
            # Add date filter based on time period
            pass  # Implement date filtering

        pipeline.extend([
            {"$group": {"_id": None, "total": {"$sum": "$grand_total"}}},
            {"$project": {"_id": 0, "total": 1}}
        ])

        results = await mongodb_client.execute_aggregation("order", pipeline)

        return {
            "results": results,
            "metadata": {
                "kpi": "total_sales",
                "method": "deterministic"
            }
        }

    async def _handle_product_count(self, shop_id: Optional[int], params: Dict) -> Dict[str, Any]:
        """Count products."""
        pipeline = []

        if shop_id:
            pipeline.append({"$match": {"shop_id": shop_id}})

        pipeline.append({"$count": "count"})

        results = await mongodb_client.execute_aggregation("product", pipeline)

        return {
            "results": results,
            "metadata": {
                "kpi": "product_count",
                "method": "deterministic"
            }
        }

    async def _handle_order_count(self, shop_id: Optional[int], params: Dict) -> Dict[str, Any]:
        """Count orders."""
        pipeline = []

        if shop_id:
            pipeline.append({"$match": {"shop_id": shop_id}})

        pipeline.append({"$count": "count"})

        results = await mongodb_client.execute_aggregation("order", pipeline)

        return {
            "results": results,
            "metadata": {
                "kpi": "order_count",
                "method": "deterministic"
            }
        }

    async def _handle_customer_count(self, shop_id: Optional[int], params: Dict) -> Dict[str, Any]:
        """Count unique customers."""
        pipeline = []

        if shop_id:
            pipeline.append({"$match": {"shop_id": shop_id}})

        pipeline.extend([
            {"$group": {"_id": "$user_id"}},
            {"$count": "count"}
        ])

        results = await mongodb_client.execute_aggregation("order", pipeline)

        return {
            "results": results,
            "metadata": {
                "kpi": "customer_count",
                "method": "deterministic"
            }
        }

    async def _handle_avg_order_value(self, shop_id: Optional[int], params: Dict) -> Dict[str, Any]:
        """Calculate average order value."""
        pipeline = []

        if shop_id:
            pipeline.append({"$match": {"shop_id": shop_id}})

        pipeline.append({
            "$group": {
                "_id": None,
                "average": {"$avg": "$grand_total"}
            }
        })

        results = await mongodb_client.execute_aggregation("order", pipeline)

        return {
            "results": results,
            "metadata": {
                "kpi": "average_order_value",
                "method": "deterministic"
            }
        }

    async def _handle_top_products(self, shop_id: Optional[int], params: Dict) -> Dict[str, Any]:
        """Get top products by sales."""
        limit = params.get("limit", 10)

        pipeline = []

        if shop_id:
            pipeline.append({"$match": {"shop_id": shop_id}})

        pipeline.extend([
            {
                "$lookup": {
                    "from": "order_item",
                    "localField": "id",
                    "foreignField": "product_id",
                    "as": "sales"
                }
            },
            {
                "$project": {
                    "name": 1,
                    "total_sales": {"$sum": "$sales.quantity"}
                }
            },
            {"$sort": {"total_sales": -1}},
            {"$limit": limit}
        ])

        results = await mongodb_client.execute_aggregation("product", pipeline)

        return {
            "results": results,
            "metadata": {
                "kpi": "top_products",
                "method": "deterministic",
                "limit": limit
            }
        }

    async def _handle_revenue_by_period(self, shop_id: Optional[int], params: Dict) -> Dict[str, Any]:
        """Get revenue by time period."""
        pipeline = []

        if shop_id:
            pipeline.append({"$match": {"shop_id": shop_id}})

        # Group by month by default
        pipeline.extend([
            {
                "$group": {
                    "_id": {
                        "year": {"$year": "$created_at"},
                        "month": {"$month": "$created_at"}
                    },
                    "revenue": {"$sum": "$grand_total"}
                }
            },
            {"$sort": {"_id": 1}}
        ])

        results = await mongodb_client.execute_aggregation("order", pipeline)

        return {
            "results": results,
            "metadata": {
                "kpi": "revenue_by_period",
                "method": "deterministic"
            }
        }

    async def _handle_category_count(self, shop_id: Optional[int], params: Dict) -> Dict[str, Any]:
        """Count categories."""
        pipeline = []

        if shop_id:
            pipeline.append({"$match": {"shop_id": shop_id}})

        pipeline.append({"$count": "count"})

        results = await mongodb_client.execute_aggregation("category", pipeline)

        return {
            "results": results,
            "metadata": {
                "kpi": "category_count",
                "method": "deterministic"
            }
        }

    async def _handle_inventory_status(self, shop_id: Optional[int], params: Dict) -> Dict[str, Any]:
        """Check inventory status."""
        pipeline = []

        if shop_id:
            pipeline.append({"$match": {"shop_id": shop_id}})

        # Find low stock items (quantity < 10)
        pipeline.extend([
            {"$match": {"quantity": {"$lt": 10}}},
            {
                "$lookup": {
                    "from": "product",
                    "localField": "product_id",
                    "foreignField": "id",
                    "as": "product_info"
                }
            },
            {
                "$project": {
                    "product_id": 1,
                    "quantity": 1,
                    "product_name": {"$arrayElemAt": ["$product_info.name", 0]}
                }
            },
            {"$sort": {"quantity": 1}},
            {"$limit": 20}
        ])

        results = await mongodb_client.execute_aggregation("inventory", pipeline)

        return {
            "results": results,
            "metadata": {
                "kpi": "inventory_status",
                "method": "deterministic"
            }
        }

    async def _handle_compare_months(self, shop_id: Optional[int], params: Dict) -> Dict[str, Any]:
        """Compare sales between months (e.g., June vs July)."""
        import datetime
        from datetime import datetime as dt

        # Extract month names from parameters or default to June/July
        question = params.get("question", "").lower()

        # Month mapping
        month_map = {
            "january": 1, "february": 2, "march": 3, "april": 4,
            "may": 5, "june": 6, "july": 7, "august": 8,
            "september": 9, "october": 10, "november": 11, "december": 12
        }

        # Extract months from question
        months_found = []
        for month_name, month_num in month_map.items():
            if month_name in question:
                months_found.append((month_name, month_num))

        # Default to June and July if not found
        if len(months_found) < 2:
            months_found = [("june", 6), ("july", 7)]

        # First, let's check what date range we have in the database
        db = mongodb_client.database

        # Get sample of dates to understand the data
        sample_pipeline = []
        if shop_id:
            sample_pipeline.append({"$match": {"shop_id": shop_id}})
        sample_pipeline.extend([
            {"$sort": {"created_at": -1}},
            {"$limit": 10},
            {"$project": {"created_at": 1}}
        ])

        sample_dates = await db["order"].aggregate(sample_pipeline).to_list(10)

        # Determine year from actual data
        if sample_dates and sample_dates[0].get("created_at"):
            # Use the year from actual data
            created_at = sample_dates[0]["created_at"]

            # Handle both datetime and string formats
            if isinstance(created_at, str):
                # Parse ISO string (format: 2025-09-18T12:56:35.251336)
                try:
                    created_at = dt.fromisoformat(created_at.replace('Z', '+00:00'))
                    data_year = created_at.year
                except:
                    # Fallback to extracting year from string
                    data_year = int(created_at[:4]) if len(created_at) >= 4 else datetime.datetime.now().year
            elif hasattr(created_at, 'year'):
                data_year = created_at.year
            else:
                data_year = datetime.datetime.now().year

            logger.debug(f"Using year from data: {data_year}")
        else:
            # Fallback to current year
            data_year = datetime.datetime.now().year
            logger.debug(f"No date data found, using current year: {data_year}")

        pipeline = []

        if shop_id:
            pipeline.append({"$match": {"shop_id": shop_id}})

        # Create date ranges for the months
        month_nums = [m[1] for m in months_found[:2]]

        # Build date filter - using simple date strings without timezone
        start_month = min(month_nums)
        end_month = max(month_nums)

        # Calculate last day of end month
        if end_month == 12:
            last_day = 31
        elif end_month in [4, 6, 9, 11]:
            last_day = 30
        elif end_month == 2:
            last_day = 29 if data_year % 4 == 0 else 28
        else:
            last_day = 31

        # Create datetime objects
        start_date = dt(data_year, start_month, 1)
        end_date = dt(data_year, end_month, last_day, 23, 59, 59)

        # Convert string dates for comparison
        pipeline.extend([
            {
                "$addFields": {
                    "created_date": {"$toDate": "$created_at"}
                }
            },
            {
                "$match": {
                    "created_date": {
                        "$gte": start_date,
                        "$lte": end_date
                    }
                }
            },
            {
                "$group": {
                    "_id": {"$month": "$created_date"},
                    "total_sales": {"$sum": "$grand_total"},
                    "order_count": {"$sum": 1},
                    "avg_order": {"$avg": "$grand_total"}
                }
            },
            {"$sort": {"_id": 1}}
        ])

        logger.debug(f"Month comparison pipeline: {pipeline}")
        results = await mongodb_client.execute_aggregation("order", pipeline)

        # If no results, try without date filter to see if there's any data
        if not results:
            logger.info("No results for month comparison, checking if any orders exist...")

            check_pipeline = []
            if shop_id:
                check_pipeline.append({"$match": {"shop_id": shop_id}})
            check_pipeline.append({"$count": "total"})

            count_result = await mongodb_client.execute_aggregation("order", check_pipeline)
            total_orders = count_result[0]["total"] if count_result else 0

            logger.info(f"Total orders in database for shop {shop_id}: {total_orders}")

            # Try getting data by actual months in database
            if total_orders > 0:
                actual_months_pipeline = []
                if shop_id:
                    actual_months_pipeline.append({"$match": {"shop_id": shop_id}})
                actual_months_pipeline.extend([
                    {
                        "$addFields": {
                            "created_date": {"$toDate": "$created_at"}
                        }
                    },
                    {
                        "$group": {
                            "_id": {
                                "year": {"$year": "$created_date"},
                                "month": {"$month": "$created_date"}
                            },
                            "total_sales": {"$sum": "$grand_total"},
                            "order_count": {"$sum": 1},
                            "avg_order": {"$avg": "$grand_total"}
                        }
                    },
                    {"$sort": {"_id": -1}},
                    {"$limit": 12}
                ])

                available_months = await mongodb_client.execute_aggregation("order", actual_months_pipeline)

                if available_months:
                    logger.info(f"Available months in data: {[f'{m['_id']['year']}-{m['_id']['month']:02d}' for m in available_months[:5]]}")

                    # Return info about available data
                    return {
                        "results": [],
                        "metadata": {
                            "kpi": "compare_months",
                            "method": "deterministic",
                            "months_compared": [m[0].capitalize() for m in months_found[:2]],
                            "message": f"No data found for {months_found[0][0].capitalize()} and {months_found[1][0].capitalize()} {data_year}. Available months: {', '.join([f'{m['_id']['month']}/{m['_id']['year']}' for m in available_months[:5]])}"
                        }
                    }

        # Format results with month names
        for result in results:
            month_num = result["_id"]
            month_name = [name for name, num in month_map.items() if num == month_num][0]
            result["month"] = month_name.capitalize()

        return {
            "results": results,
            "metadata": {
                "kpi": "compare_months",
                "method": "deterministic",
                "months_compared": [m[0].capitalize() for m in months_found[:2]],
                "year": data_year
            }
        }


# Global instance
enhanced_processor = EnhancedProcessor()