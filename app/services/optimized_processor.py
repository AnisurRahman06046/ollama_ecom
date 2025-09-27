"""Optimized query processor with all production optimizations."""

import asyncio
import time
from typing import Dict, Any, Optional, List
from app.services.optimized_query_builder import optimized_query_builder
from app.services.query_cache import query_cache
from app.services.validator import pipeline_validator
from app.services.schema_manager import schema_manager
from app.services.sales_report_handler import sales_report_handler
from app.services.timeout_handler import timeout_handler
from app.core.database import mongodb_client
from app.config import settings
from app.utils.logger import logger, performance_logger


class OptimizedQueryProcessor:
    """Production-optimized query processor."""

    def __init__(self):
        self.query_builder = optimized_query_builder
        self.cache = query_cache
        self.validator = pipeline_validator
        self.schema_manager = schema_manager

    async def process(
        self,
        question: str,
        shop_id: int,
        use_cache: bool = True,
        force_template: bool = False
    ) -> Dict[str, Any]:
        """
        Process query with all optimizations.

        Args:
            question: User's natural language query
            shop_id: Shop identifier
            use_cache: Whether to use cache (default: True)
            force_template: Force template usage if available

        Returns:
            Query result with natural language answer
        """
        start_time = time.time()
        metadata = {
            "shop_id": shop_id,
            "cache_used": False,
            "template_used": False,
            "llm_calls": 0
        }

        # Step 1: Check cache
        if use_cache:
            cached_result = self.cache.get(shop_id, question)
            if cached_result:
                elapsed = time.time() - start_time
                logger.info(f"Cache hit! Query answered in {elapsed:.3f}s")

                # Add cache metadata
                cached_result["metadata"] = {
                    **cached_result.get("metadata", {}),
                    "cached": True,
                    "duration": elapsed,
                    "method": "cache"
                }

                return cached_result

        # Step 2: Check if this is a sales report query
        question_lower = question.lower()
        is_sales_report = any(term in question_lower for term in [
            "sales report", "revenue", "sales summary", "order report",
            "total sales", "sales data", "earnings", "income"
        ])

        if is_sales_report:
            logger.info("Detected sales report query - using optimized handler")
            try:
                # Use specialized sales report handler with timeout protection
                result = await timeout_handler.execute_with_timeout(
                    sales_report_handler.generate_sales_report,
                    timeout=8.0,  # 8 second timeout for sales reports
                    fallback_func=self._sales_report_fallback,
                    shop_id=shop_id,
                    question=question
                )

                # Cache successful sales report
                if result.get("success") and use_cache:
                    ttl = 300  # Cache sales reports for 5 minutes
                    self.cache.set(shop_id, question, result, ttl)

                elapsed = time.time() - start_time
                result["metadata"]["duration"] = round(elapsed, 3)
                return result

            except Exception as e:
                logger.error(f"Sales report handler failed: {e}")
                # Fall through to normal processing

        # Step 3: Build query (with template check and single LLM call)
        query_result = await self.query_builder.build_optimized(
            question=question,
            shop_id=shop_id,
            intent=self._quick_intent_classify(question)
        )

        metadata["template_used"] = query_result.get("method") == "template"
        metadata["template_id"] = query_result.get("template_id")
        metadata["llm_calls"] = 0 if metadata["template_used"] else 1

        # Step 4: Execute MongoDB query with timeout protection
        try:
            pipeline = query_result["pipeline"]
            collection = query_result.get("collection", "orders")

            # Add shop_id to pipeline if not present (safety check)
            pipeline = self._ensure_shop_filter(pipeline, shop_id)

            # Log the pipeline for debugging
            logger.debug(f"Executing pipeline on {collection}: {pipeline}")

            # Execute query (timeout handled by MongoDB)
            results = await mongodb_client.execute_aggregation(
                collection_name=collection,
                pipeline=pipeline,
                max_time_ms=10000  # 10 second timeout
            )

            # Step 5: Format answer using template
            answer = self._format_answer(
                results=results,
                template=query_result.get("answer_template", "Query completed."),
                question=question
            )

            # Step 5: Build response
            elapsed = time.time() - start_time
            response = {
                "success": True,
                "question": question,
                "answer": answer,
                "results": results[:10],  # Limit results
                "metadata": {
                    **metadata,
                    "duration": round(elapsed, 3),
                    "method": query_result.get("method", "unknown"),
                    "collection": collection,
                    "total_results": len(results),
                    "pipeline_stages": len(pipeline)
                }
            }

            # Step 6: Cache successful result
            if use_cache and response["success"]:
                # Determine TTL based on query type
                ttl = self._determine_cache_ttl(question)
                self.cache.set(shop_id, question, response, ttl)

            # Log performance
            if performance_logger:
                performance_logger.info(
                    f"Optimized query processed: "
                    f"duration={elapsed:.2f}s, "
                    f"template={metadata['template_used']}, "
                    f"cached=False, "
                    f"results={len(results)}"
                )

            return response

        except Exception as e:
            logger.error(f"Query processing error: {e}")
            elapsed = time.time() - start_time

            return {
                "success": False,
                "question": question,
                "answer": "I encountered an error processing your query. Please try rephrasing or contact support.",
                "error": str(e) if settings.LOG_LEVEL == "DEBUG" else "Query processing failed",
                "metadata": {
                    **metadata,
                    "duration": round(elapsed, 3),
                    "error": True
                }
            }

    def _quick_intent_classify(self, question: str) -> str:
        """Quick intent classification without LLM."""
        question_lower = question.lower()

        # Pattern-based classification
        if any(word in question_lower for word in ["categor"]):
            return "category"
        elif any(word in question_lower for word in ["product", "item", "sku"]):
            return "product"
        elif any(word in question_lower for word in ["order", "sale", "revenue", "transaction"]):
            return "order"
        elif any(word in question_lower for word in ["customer", "buyer", "client"]):
            return "customer"
        elif any(word in question_lower for word in ["inventory", "stock"]):
            return "inventory"
        else:
            return "general"

    def _ensure_shop_filter(
        self,
        pipeline: List[Dict[str, Any]],
        shop_id: int
    ) -> List[Dict[str, Any]]:
        """Ensure shop_id filter is present (multi-tenant safety)."""
        if not pipeline:
            return [{"$match": {"shop_id": shop_id}}]

        # Check if first stage has shop_id
        if "$match" in pipeline[0]:
            if "shop_id" not in pipeline[0]["$match"]:
                pipeline[0]["$match"]["shop_id"] = shop_id
        else:
            # Insert $match as first stage
            pipeline.insert(0, {"$match": {"shop_id": shop_id}})

        return pipeline

    def _format_answer(
        self,
        results: List[Dict[str, Any]],
        template: str,
        question: str
    ) -> str:
        """
        Format answer using template and results.

        Args:
            results: Query results
            template: Answer template with placeholders
            question: Original question for context

        Returns:
            Natural language answer
        """
        try:
            # Handle empty results
            if not results:
                return self._handle_empty_results(question)

            # Extract data for template
            if len(results) == 1 and isinstance(results[0], dict):
                # Single result (aggregation)
                data = results[0]

                # Handle facet results (for comparisons)
                if "june" in data or "july" in data:
                    # Sales comparison result
                    june_data = data.get("june", [{}])[0] if data.get("june") else {}
                    july_data = data.get("july", [{}])[0] if data.get("july") else {}

                    formatted_data = {
                        "june_count": june_data.get("count", 0),
                        "june_total": june_data.get("total", 0),
                        "july_count": july_data.get("count", 0),
                        "july_total": july_data.get("total", 0)
                    }

                    answer = f"Sales Comparison:\n"
                    answer += f"June: {formatted_data['june_count']} orders, Total: ${formatted_data['june_total']:,.2f}\n"
                    answer += f"July: {formatted_data['july_count']} orders, Total: ${formatted_data['july_total']:,.2f}"
                    return answer

                # Handle count results
                elif "count" in data:
                    data = {"count": data["count"]}
                # Handle total/sum results
                elif "total" in data:
                    data = {"total": data["total"]}
                # Use all fields
                else:
                    data = data

                # Format answer
                try:
                    answer = template.format(**data)
                except KeyError as e:
                    # Handle missing placeholders
                    logger.warning(f"Template placeholder missing: {e}")
                    answer = f"Found result: {data}"

            else:
                # Multiple results (list)
                answer = template.format(
                    count=len(results),
                    results=results,
                    data=results
                )

            return answer

        except Exception as e:
            logger.error(f"Answer formatting error: {e}")
            return f"Found {len(results)} results for your query."

    def _handle_empty_results(self, question: str) -> str:
        """Generate appropriate response for empty results."""
        question_lower = question.lower()

        if "product" in question_lower:
            return "You don't have any products matching your criteria. Try adding products to your inventory."
        elif "order" in question_lower:
            return "No orders found for the specified criteria. This could mean no orders exist for this period."
        elif "customer" in question_lower:
            return "No customers found matching your query."
        else:
            return "No results found for your query. Try modifying your search criteria."

    async def _sales_report_fallback(self, shop_id: int, question: str) -> Dict[str, Any]:
        """
        Fallback for sales report queries when main handler times out.

        Args:
            shop_id: Shop identifier
            question: User's question

        Returns:
            Simplified sales report response
        """
        try:
            # Try to get just a quick count of orders
            pipeline = [
                {"$match": {"shop_id": shop_id}},
                {"$count": "total_orders"}
            ]

            results = await mongodb_client.execute_aggregation(
                collection_name="order",
                pipeline=pipeline,
                max_time_ms=2000  # 2 second timeout for fallback
            )

            if results and len(results) > 0:
                count = results[0].get("total_orders", 0)
                answer = (
                    f"Your shop has {count} total orders. "
                    "For a detailed sales report, please try:\n"
                    "1. Asking for a specific date range (e.g., 'last 7 days')\n"
                    "2. Requesting a specific metric (e.g., 'total revenue')\n"
                    "3. Using 'quick sales summary' for faster results"
                )
            else:
                answer = (
                    "Unable to generate full sales report due to query complexity. "
                    "Please try a more specific query or smaller date range."
                )

            return {
                "success": True,
                "question": question,
                "answer": answer,
                "results": results,
                "metadata": {
                    "shop_id": shop_id,
                    "method": "sales_fallback",
                    "timeout_occurred": True
                }
            }

        except Exception as e:
            logger.error(f"Sales report fallback failed: {e}")
            return {
                "success": False,
                "question": question,
                "answer": "Query processing took too long. Please try a simpler question.",
                "results": [],
                "metadata": {
                    "shop_id": shop_id,
                    "method": "fallback_error",
                    "error": str(e)
                }
            }

    def _determine_cache_ttl(self, question: str) -> int:
        """
        Determine appropriate cache TTL based on query type.

        Args:
            question: User question

        Returns:
            TTL in seconds
        """
        question_lower = question.lower()

        # Real-time data - short cache
        if any(term in question_lower for term in ["now", "current", "real-time", "latest"]):
            return 60  # 1 minute

        # Today's data - medium cache
        elif "today" in question_lower:
            return 300  # 5 minutes

        # Yesterday or specific dates - long cache
        elif any(term in question_lower for term in ["yesterday", "last week", "last month"]):
            return 3600  # 1 hour

        # Historical data - very long cache
        elif any(term in question_lower for term in ["2023", "2024", "historical", "all-time"]):
            return 86400  # 24 hours

        # Default
        return 1800  # 30 minutes

    async def warmup_cache(self, shop_ids: List[int]) -> None:
        """
        Pre-populate cache with common queries.

        Args:
            shop_ids: List of shop IDs to warmup
        """
        common_queries = [
            "How many products do I have?",
            "How many active products do I have?",
            "How many orders do I have?",
            "What is my total revenue?",
            "How many customers do I have?"
        ]

        warmup_count = 0
        for shop_id in shop_ids[:5]:  # Limit to 5 shops for warmup
            for query in common_queries:
                try:
                    # Process query (will cache automatically)
                    await self.process(query, shop_id, use_cache=False)
                    warmup_count += 1
                except Exception as e:
                    logger.warning(f"Warmup failed for shop {shop_id}, query: {query}: {e}")

        logger.info(f"Cache warmup complete: {warmup_count} queries cached")

    def get_performance_stats(self) -> Dict[str, Any]:
        """Get performance statistics."""
        cache_stats = self.cache.get_stats()

        return {
            "cache": cache_stats,
            "optimizations": {
                "templates_available": len(self.query_builder._template_registry),
                "system_prompt_loaded": self.query_builder._system_prompt is not None,
                "schema_loaded": self.schema_manager.get_schema() is not None
            }
        }


# Global optimized processor instance
optimized_processor = OptimizedQueryProcessor()