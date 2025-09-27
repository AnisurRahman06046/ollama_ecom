"""Response formatter for generating natural language answers from query results."""

import json
from typing import Dict, Any, List, Optional
from app.services.ollama_client import ollama_client
from app.services.schema_manager import schema_manager
from app.config import settings
from app.utils.logger import logger


class ResponseFormatter:
    """Formats query results into natural language responses."""

    def __init__(self):
        self.ollama_client = ollama_client
        self.schema_manager = schema_manager

    async def format_response(
        self,
        question: str,
        results: List[Dict[str, Any]],
        intent: Dict[str, Any],
        collection: str
    ) -> str:
        """
        Generate a natural language response from query results.

        Args:
            question: Original user question
            results: Query results from MongoDB
            intent: Intent classification data
            collection: Collection that was queried

        Returns:
            Natural language response
        """
        intent_type = intent.get("intent", "unknown")

        # Try to generate response based on intent type
        if intent_type == "count":
            return self._format_count_response(results, collection)
        elif intent_type == "sales":
            return await self._format_sales_response(results, question)
        elif intent_type == "rank":
            return self._format_ranking_response(results, collection)
        elif intent_type == "search":
            return self._format_search_response(results, collection)
        elif intent_type == "inventory":
            return self._format_inventory_response(results)
        else:
            # Use LLM to generate response for complex queries
            return await self._generate_llm_response(question, results, collection)

    def _format_count_response(self, results: List[Dict[str, Any]], collection: str) -> str:
        """Format count query response."""
        if not results:
            return f"No {collection} found."

        # Check if it's an aggregation count result
        if len(results) == 1:
            result = results[0]
            # Try different field names for count
            for count_field in ["count", "totalProducts", "total", "totalCount", "total_count", "totalOrdersCount", "totalCustomers", "totalItems", "productCount", "orderCount", "customerCount", "product_count", "order_count"]:
                if count_field in result:
                    count = result[count_field]
                    # Singularize collection name if count is 1
                    collection_name = collection.rstrip('s') if count == 1 else collection
                    return f"You have {count:,} {collection_name}."

        # Otherwise, count the results
        count = len(results)
        return f"Found {count:,} {collection}."

    async def _format_sales_response(self, results: List[Dict[str, Any]], question: str) -> str:
        """Format sales/revenue query response."""
        if not results:
            return "No sales data found."

        # Check for aggregation results with total
        if len(results) == 1:
            result = results[0]
            if "total_revenue" in result:
                total = result["total_revenue"]
                return f"Your total revenue is ${total:,.2f}"
            elif "total" in result:
                total = result["total"]
                return f"The total is ${total:,.2f}"
            elif "value" in result:
                value = result["value"]
                return f"The total value is ${value:,.2f}"

        # Calculate total from individual records
        total = 0
        for record in results:
            # Try different field names for the amount
            for field in ["total", "total_amount", "amount", "revenue", "price", "value"]:
                if field in record:
                    try:
                        total += float(record[field])
                        break
                    except:
                        pass

        if total > 0:
            return f"Based on {len(results)} records, your total revenue is ${total:,.2f}"

        # If we can't calculate, use LLM
        return await self._generate_llm_response(question, results, "sales data")

    def _format_ranking_response(self, results: List[Dict[str, Any]], collection: str) -> str:
        """Format ranking/top-N query response."""
        if not results:
            return f"No {collection} found."

        response = f"Top {len(results)} results:\n"
        for i, item in enumerate(results, 1):
            # Try to extract meaningful info
            if "_id" in item and "value" in item:
                response += f"{i}. {item['_id']} - {item['value']}\n"
            elif "name" in item:
                value = item.get("value", item.get("total", item.get("count", "")))
                response += f"{i}. {item['name']} - {value}\n"
            else:
                response += f"{i}. {str(item)[:100]}\n"

        return response.strip()

    def _format_search_response(self, results: List[Dict[str, Any]], collection: str) -> str:
        """Format search query response."""
        if not results:
            return f"No {collection} found matching your criteria."

        response = f"Found {len(results)} {collection}:\n"
        for item in results[:10]:  # Show max 10 items
            if "name" in item:
                price = item.get("price", "")
                if price:
                    response += f"• {item['name']} - ${price}\n"
                else:
                    response += f"• {item['name']}\n"
            else:
                # Show first few fields
                summary = ", ".join([f"{k}: {v}" for k, v in list(item.items())[:3]])
                response += f"• {summary}\n"

        if len(results) > 10:
            response += f"... and {len(results) - 10} more"

        return response.strip()

    def _format_inventory_response(self, results: List[Dict[str, Any]]) -> str:
        """Format inventory query response."""
        if not results:
            return "No inventory issues found. All stock levels are good."

        response = f"Found {len(results)} inventory items:\n"
        for item in results[:10]:
            name = item.get("name", item.get("sku", "Unknown"))
            stock = item.get("stock", item.get("quantity", 0))
            response += f"• {name}: {stock} units\n"

        if len(results) > 10:
            response += f"... and {len(results) - 10} more items"

        return response.strip()

    async def _generate_llm_response(
        self,
        question: str,
        results: List[Dict[str, Any]],
        collection: str
    ) -> str:
        """Use LLM to generate natural language response."""
        try:
            # Prepare context for LLM
            result_summary = self._prepare_result_summary(results)

            prompt = f"""You are an e-commerce assistant. Generate a natural language response to this question based on the data.

Question: {question}
Collection Queried: {collection}
Number of Results: {len(results)}

Data Summary:
{result_summary}

Generate a helpful, concise response that directly answers the question. If the results don't contain the answer, say so clearly.

Response:"""

            response = await self.ollama_client.generate(
                prompt=prompt,
                model=settings.CONVERSATION_MODEL,
                temperature=0.3,
                max_tokens=200
            )

            return response.strip()

        except Exception as e:
            logger.error(f"LLM response generation failed: {e}")
            # Fallback to basic summary
            return self._basic_summary(results, collection)

    def _prepare_result_summary(self, results: List[Dict[str, Any]], max_items: int = 5) -> str:
        """Prepare a summary of results for LLM context."""
        if not results:
            return "No results found."

        summary = f"First {min(len(results), max_items)} results:\n"
        for i, item in enumerate(results[:max_items], 1):
            # Remove internal fields
            clean_item = {k: v for k, v in item.items()
                         if not k.startswith("_") or k == "_id"}
            summary += f"{i}. {clean_item}\n"

        return summary

    def _basic_summary(self, results: List[Dict[str, Any]], collection: str) -> str:
        """Generate basic summary when other methods fail."""
        if not results:
            return f"No results found in {collection}."

        return f"Query returned {len(results)} result(s) from {collection}."

    async def generate_natural_answer(
        self,
        question: str,
        results: List[Dict[str, Any]],
        intent: Dict[str, Any],
        collection: str,
        pipeline: List[Dict[str, Any]],
        shop_id: Optional[int] = None
    ) -> str:
        """
        Generate natural language answer using two-step LLM flow.

        Step 1: Query was already executed
        Step 2: Send results back to LLM for natural language generation

        Args:
            question: Original user question
            results: Query results from MongoDB
            intent: Intent classification data
            collection: Collection that was queried
            pipeline: The executed MongoDB pipeline
            shop_id: Shop ID if applicable

        Returns:
            Natural language answer
        """
        try:
            # Prepare the data summary
            data_summary = self._prepare_detailed_summary(results, limit=10)

            # Build the prompt for natural language generation
            prompt = f"""You are a helpful e-commerce analytics assistant. Based on the database query results,
provide a natural, conversational answer to the shop owner's question.

QUESTION: {question}

QUERY EXECUTED ON COLLECTION: {collection}
{f"SHOP ID: {shop_id}" if shop_id else ""}

QUERY RESULTS:
{data_summary}

INSTRUCTIONS:
1. Provide a direct, natural language answer to the question
2. If the question asks for a specific value (count, total, etc.), state it clearly
3. For lists or rankings, format them clearly with bullet points or numbers
4. If no results were found, explain this clearly and suggest what might be wrong
5. Be concise but complete - don't just repeat the raw data
6. Format numbers nicely (use commas for thousands, $ for currency)
7. If the data seems incomplete or unexpected, mention this

Answer:"""

            # Use conversation model for natural language generation
            response = await self.ollama_client.generate(
                prompt=prompt,
                model=settings.CONVERSATION_MODEL,
                temperature=0.3,
                max_tokens=500
            )

            # Clean and return the response
            answer = response.strip()

            # If LLM response is empty or too short, fall back to template-based response
            if not answer or len(answer) < 10:
                logger.warning("LLM generated short/empty response, using fallback")
                return await self.format_response(question, results, intent, collection)

            return answer

        except Exception as e:
            logger.error(f"Natural answer generation failed: {e}")
            # Fall back to template-based formatting
            return await self.format_response(question, results, intent, collection)

    def _prepare_detailed_summary(self, results: List[Dict[str, Any]], limit: int = 10) -> str:
        """
        Prepare a detailed summary of results for LLM.

        Args:
            results: Query results
            limit: Maximum number of items to include

        Returns:
            Formatted summary string
        """
        if not results:
            return "No results found (empty result set)"

        # Check if it's a single aggregation result
        if len(results) == 1 and isinstance(results[0], dict):
            result = results[0]
            # Check for common aggregation fields
            if any(key in result for key in ["count", "total", "total_revenue", "sum", "avg", "min", "max"]):
                return f"Aggregation Result:\n{json.dumps(result, indent=2, default=str)}"

        # Format multiple results
        summary_lines = [f"Total Results: {len(results)}"]

        if len(results) > limit:
            summary_lines.append(f"Showing first {limit} results:")

        summary_lines.append("")

        for i, item in enumerate(results[:limit], 1):
            # Clean the item (remove MongoDB internal fields except _id)
            clean_item = {}
            for key, value in item.items():
                if not key.startswith("_") or key == "_id":
                    # Truncate long values
                    if isinstance(value, str) and len(value) > 100:
                        clean_item[key] = value[:100] + "..."
                    elif isinstance(value, list) and len(value) > 3:
                        clean_item[key] = value[:3] + ["...more"]
                    else:
                        clean_item[key] = value

            summary_lines.append(f"Result #{i}:")
            summary_lines.append(json.dumps(clean_item, indent=2, default=str))
            summary_lines.append("")

        if len(results) > limit:
            summary_lines.append(f"... and {len(results) - limit} more results")

        return "\n".join(summary_lines)


# Global response formatter instance
response_formatter = ResponseFormatter()