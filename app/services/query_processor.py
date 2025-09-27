"""Main query processing orchestrator."""

import time
from typing import Dict, Any, List, Optional
from app.services.intent_classifier import intent_classifier
from app.services.query_builder import query_builder
from app.services.validator import pipeline_validator
from app.services.response_formatter import response_formatter
from app.services.schema_manager import schema_manager
from app.core.database import mongodb_client
from app.config import settings, COLLECTIONS
from app.utils.logger import logger, query_logger, performance_logger


class QueryProcessor:
    """Orchestrates the entire query processing pipeline."""

    def __init__(self):
        self.intent_classifier = intent_classifier
        self.query_builder = query_builder
        self.validator = pipeline_validator
        self.response_formatter = response_formatter
        self.schema_manager = schema_manager

    async def process_query(
        self,
        question: str,
        shop_id: Optional[int] = None,
        user_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Process a natural language query end-to-end.

        Args:
            question: User's natural language query
            shop_id: Optional shop ID for filtering
            user_context: Optional user context

        Returns:
            Query results with metadata
        """
        start_time = time.time()

        # Sanitize input
        question = self.validator.sanitize_input(question)

        # Log query
        if query_logger:
            query_logger.info(f"Query: {question}, Shop: {shop_id}")

        try:
            # Step 1: Classify intent
            intent_result = await self.intent_classifier.classify(question)
            logger.debug(f"Intent classification: {intent_result}")

            # Step 2: Build pipeline
            pipeline = await self.query_builder.build_pipeline(intent_result)
            logger.debug(f"Generated pipeline: {pipeline}")

            # Step 3: Determine collection (moved before shop filter)
            collection = self._determine_collection(intent_result, pipeline)

            # Step 4: Add shop filter if provided
            # IMPORTANT: For multi-shop system, shop_id should always be provided
            if shop_id:
                pipeline = self._add_shop_filter(pipeline, shop_id, collection)
            else:
                logger.warning("No shop_id provided - query will return data from ALL shops")

            # Step 5: Validate pipeline
            is_valid, error = self.validator.validate_pipeline(pipeline)
            if not is_valid:
                raise ValueError(f"Pipeline validation failed: {error}")

            # Step 6: Execute query
            results = await self._execute_pipeline(collection, pipeline)

            # Step 7: Generate natural language answer using two-step LLM flow
            # This now sends results back to LLM for natural language generation
            nlp_answer = await self.response_formatter.generate_natural_answer(
                question=question,
                results=results,
                intent=intent_result,
                collection=collection,
                pipeline=pipeline,
                shop_id=shop_id
            )

            # Step 8: Format final response
            response = self._format_response(
                question=question,
                intent=intent_result,
                pipeline=pipeline,
                results=results,
                collection=collection,
                duration=time.time() - start_time,
                nlp_answer=nlp_answer
            )

            # Log performance
            if performance_logger:
                performance_logger.info(
                    f"Query processed: duration={response['metadata']['duration']:.2f}s, "
                    f"results={len(results)}, method={intent_result.get('method', 'unknown')}"
                )

            return response

        except Exception as e:
            logger.error(f"Query processing error: {e}")
            return self._error_response(question, str(e), time.time() - start_time)

    def _add_shop_filter(
        self,
        pipeline: List[Dict[str, Any]],
        shop_id: int,
        collection: str
    ) -> List[Dict[str, Any]]:
        """Add shop filter to pipeline based on collection type."""
        # Different collections have different shop relationships
        shop_filter = {}

        if collection in ['products', 'orders', 'order_items']:
            # These collections have direct shop_id field
            shop_filter = {"shop_id": shop_id}
        elif collection == 'customers':
            # Customers might be linked through orders
            # For now, skip filtering customers by shop (they can buy from multiple shops)
            logger.info(f"Customer collection - no shop filter applied")
            return pipeline
        elif collection == 'shops':
            # If querying shops collection, filter by shop id
            shop_filter = {"id": shop_id}

        if shop_filter:
            # Check if first stage is $match
            if pipeline and "$match" in pipeline[0]:
                pipeline[0]["$match"].update(shop_filter)
            else:
                # Insert $match as first stage
                pipeline.insert(0, {"$match": shop_filter})

        return pipeline

    def _determine_collection(
        self,
        intent_result: Dict[str, Any],
        pipeline: List[Dict[str, Any]]
    ) -> str:
        """Determine which collection to query."""
        # Check if collection specified in intent
        entities = intent_result.get("entities", {})
        if "collection" in entities:
            collection = entities["collection"]
            if collection in COLLECTIONS.values():
                return collection

        # Check for $lookup stages that might indicate collection
        for stage in pipeline:
            if "$lookup" in stage:
                from_collection = stage["$lookup"].get("from")
                if from_collection and from_collection in COLLECTIONS.values():
                    return from_collection

        # Infer from intent type
        intent = intent_result.get("intent", "unknown")
        intent_to_collection = {
            "product": "products",
            "customer": "customers",
            "order": "orders",
            "inventory": "inventory",
            "sales": "orders",
            "count": "products",  # Default count queries to products when asking about "what I have"
            "search": "products"  # Default search to products
        }

        # Check the raw question for context clues
        raw_question = intent_result.get("raw_question", "").lower()

        if "product" in raw_question:
            return "products"
        elif "customer" in raw_question:
            return "customers"
        elif "order" in raw_question:
            return "orders"
        elif "inventory" in raw_question or "stock" in raw_question:
            return "inventory"

        # Use intent mapping
        if intent in intent_to_collection:
            return intent_to_collection[intent]

        # Default to orders
        return "orders"

    async def _execute_pipeline(
        self,
        collection: str,
        pipeline: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Execute aggregation pipeline."""
        try:
            results = await mongodb_client.execute_aggregation(
                collection_name=collection,
                pipeline=pipeline,
                max_time_ms=settings.MAX_QUERY_TIMEOUT * 1000
            )
            return results
        except Exception as e:
            logger.error(f"Pipeline execution error: {e}")
            raise

    def _format_response(
        self,
        question: str,
        intent: Dict[str, Any],
        pipeline: List[Dict[str, Any]],
        results: List[Dict[str, Any]],
        collection: str,
        duration: float,
        nlp_answer: str
    ) -> Dict[str, Any]:
        """Format the final response."""
        return {
            "success": True,
            "question": question,
            "answer": nlp_answer,  # Natural language answer
            "summary": self._generate_summary(intent, results, collection),
            "results": results[:settings.DEFAULT_RESULT_LIMIT],  # Limit results in response
            "metadata": {
                "intent": intent.get("intent", "unknown"),
                "method": intent.get("method", "unknown"),
                "collection": collection,
                "total_results": len(results),
                "duration": round(duration, 3),
                "pipeline_stages": len(pipeline)
            },
            "debug": {
                "pipeline": pipeline if settings.LOG_LEVEL == "DEBUG" else None
            }
        }

    def _generate_summary(
        self,
        intent: Dict[str, Any],
        results: List[Dict[str, Any]],
        collection: str
    ) -> str:
        """Generate human-readable summary of results."""
        result_count = len(results)
        intent_type = intent.get("intent", "unknown")

        if result_count == 0:
            return "No results found for your query."

        # Count queries
        if intent_type == "count":
            if results and "count" in results[0]:
                return f"Found {results[0]['count']} records."
            return f"Found {result_count} records."

        # Rank queries
        elif intent_type == "rank":
            return f"Top {min(result_count, 10)} results from {collection}."

        # Search queries
        elif intent_type == "search":
            return f"Found {result_count} matching {collection}."

        # Analytics queries
        elif intent_type in ["analytics", "time_series"]:
            return f"Analysis complete with {result_count} data points."

        # Default
        return f"Query returned {result_count} result(s) from {collection}."

    def _error_response(
        self,
        question: str,
        error: str,
        duration: float
    ) -> Dict[str, Any]:
        """Format error response."""
        return {
            "success": False,
            "question": question,
            "error": error,
            "summary": "An error occurred while processing your query.",
            "results": [],
            "metadata": {
                "duration": round(duration, 3)
            }
        }


# Global query processor instance
query_processor = QueryProcessor()