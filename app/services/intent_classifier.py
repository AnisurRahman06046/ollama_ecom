"""Intent classification for natural language queries."""

import re
import json
from typing import Dict, Any, Optional, List
from enum import Enum
from app.services.ollama_client import ollama_client
from app.config import settings
from app.utils.logger import logger


class QueryIntent(Enum):
    """Query intent categories."""
    COUNT = "count"
    RANK = "rank"
    SEARCH = "search"
    ANALYTICS = "analytics"
    TIME_SERIES = "time_series"
    STATUS = "status"
    INVENTORY = "inventory"
    CUSTOMER = "customer"
    PRODUCT = "product"
    ORDER = "order"
    SALES = "sales"
    UNKNOWN = "unknown"


class IntentClassifier:
    """Classify user queries using pattern matching and LLM."""

    def __init__(self):
        self.intent_patterns = {
            QueryIntent.COUNT: [
                r"\bhow many\b",
                r"\bcount\b",
                r"\btotal number\b",
                r"\bnumber of\b"
            ],
            QueryIntent.RANK: [
                r"\btop\s+\d+\b",
                r"\bbest\b",
                r"\bworst\b",
                r"\bhighest\b",
                r"\blowest\b",
                r"\bmost\b",
                r"\bleast\b"
            ],
            QueryIntent.SEARCH: [
                r"\bfind\b",
                r"\bsearch\b",
                r"\blook for\b",
                r"\bshow me\b",
                r"\blist\b",
                r"\bget\b"
            ],
            QueryIntent.TIME_SERIES: [
                r"\bover time\b",
                r"\btrend\b",
                r"\bby (day|week|month|year)\b",
                r"\blast (week|month|year)\b",
                r"\bthis (week|month|year)\b"
            ],
            QueryIntent.ANALYTICS: [
                r"\banalyze\b",
                r"\banalysis\b",
                r"\bcompare\b",
                r"\bcomparison\b",
                r"\baverage\b",
                r"\bmetrics\b"
            ],
            QueryIntent.INVENTORY: [
                r"\binventory\b",
                r"\bstock\b",
                r"\bout of stock\b",
                r"\blow stock\b"
            ],
            QueryIntent.CUSTOMER: [
                r"\bcustomer\b",
                r"\bclient\b",
                r"\bbuyer\b",
                r"\buser\b",
                r"\bloyalty\b"
            ],
            QueryIntent.PRODUCT: [
                r"\bproducts?\b",
                r"\bitem\b",
                r"\bsku\b",
                r"\bcatalog\b",
                r"\bprice\b",
                r"\bhave\b.*\bproducts?\b",
                r"\bmy products?\b"
            ],
            QueryIntent.ORDER: [
                r"\border\b",
                r"\bpurchase\b",
                r"\btransaction\b",
                r"\bpending\b",
                r"\bshipped\b",
                r"\bdelivered\b"
            ],
            QueryIntent.SALES: [
                r"\bsales\b",
                r"\brevenue\b",
                r"\bearnings\b",
                r"\bincome\b",
                r"\bprofit\b"
            ]
        }

    async def classify(self, question: str) -> Dict[str, Any]:
        """
        Classify query intent using hybrid approach.

        Args:
            question: User's natural language query

        Returns:
            Classification result with intent and extracted parameters
        """
        question_lower = question.lower()

        # Try rule-based classification first
        intent_result = self._classify_by_rules(question_lower)

        if intent_result["confidence"] > 0.8:
            logger.debug(f"Rule-based classification: {intent_result}")
            intent_result["method"] = "rules"
            intent_result["raw_question"] = question
            return intent_result

        # Fall back to LLM for complex queries
        if settings.USE_HYBRID_INTENT:
            llm_result = await self._classify_by_llm(question)
            llm_result["method"] = "llm"
            llm_result["raw_question"] = question
            return llm_result

        # Default unknown intent
        return {
            "intent": QueryIntent.UNKNOWN.value,
            "entities": {},
            "confidence": 0.0,
            "method": "default",
            "raw_question": question
        }

    def _classify_by_rules(self, question: str) -> Dict[str, Any]:
        """
        Rule-based intent classification.

        Args:
            question: Lowercase query text

        Returns:
            Classification result
        """
        scores = {}

        # Calculate pattern match scores
        for intent, patterns in self.intent_patterns.items():
            score = 0
            for pattern in patterns:
                if re.search(pattern, question):
                    score += 1
            if score > 0:
                scores[intent] = score

        if not scores:
            return {
                "intent": QueryIntent.UNKNOWN.value,
                "entities": {},
                "confidence": 0.0
            }

        # Get highest scoring intent
        best_intent = max(scores, key=scores.get)
        confidence = min(scores[best_intent] / len(self.intent_patterns[best_intent]), 1.0)

        # Extract entities based on intent
        entities = self._extract_entities(question, best_intent)

        return {
            "intent": best_intent.value,
            "entities": entities,
            "confidence": confidence
        }

    def _extract_entities(self, question: str, intent: QueryIntent) -> Dict[str, Any]:
        """
        Extract entities from query based on intent.

        Args:
            question: Query text
            intent: Classified intent

        Returns:
            Extracted entities
        """
        entities = {}

        # Extract numbers
        numbers = re.findall(r'\b\d+\b', question)
        if numbers:
            if intent == QueryIntent.RANK:
                entities["limit"] = int(numbers[0])
            elif intent == QueryIntent.INVENTORY:
                entities["threshold"] = int(numbers[0])

        # Extract time periods
        time_match = re.search(r'\b(last|this|next)\s+(day|week|month|year)\b', question)
        if time_match:
            entities["time_period"] = time_match.group(0)

        # Extract product categories
        categories = ["electronics", "clothing", "food", "books", "toys", "furniture"]
        for category in categories:
            if category in question:
                entities["category"] = category
                break

        # Extract status
        statuses = ["pending", "shipped", "delivered", "cancelled", "completed"]
        for status in statuses:
            if status in question:
                entities["status"] = status
                break

        # Extract price range
        price_match = re.search(r'\$?(\d+(?:\.\d+)?)\s*(?:to|-)\s*\$?(\d+(?:\.\d+)?)', question)
        if price_match:
            entities["min_price"] = float(price_match.group(1))
            entities["max_price"] = float(price_match.group(2))

        return entities

    async def _classify_by_llm(self, question: str) -> Dict[str, Any]:
        """
        LLM-based intent classification.

        Args:
            question: User query

        Returns:
            Classification result
        """
        try:
            prompt = f"""You are an expert e-commerce query intent classifier. Use chain of thought reasoning and learn from these examples.

STEP-BY-STEP PROCESS:
1. Read the question carefully
2. Identify the main action (count, list, search, rank, etc.)
3. Identify what data they want (products, orders, customers)
4. Extract specific requirements (numbers, filters)
5. Choose intent and collection

FEW-SHOT EXAMPLES:

Q: "How many products do I have?"
THINKING: User wants to COUNT products
{{"intent": "count", "entities": {{}}, "collection": "products"}}

Q: "List 5 products"
THINKING: User wants to LIST/SHOW products with limit of 5
{{"intent": "search", "entities": {{"limit": 5, "action": "list"}}, "collection": "products"}}

Q: "Show me my orders"
THINKING: User wants to LIST their orders
{{"intent": "search", "entities": {{"action": "list"}}, "collection": "orders"}}

Q: "Count my orders"
THINKING: User wants to COUNT their orders
{{"intent": "count", "entities": {{}}, "collection": "orders"}}

Q: "Top 10 customers by sales"
THINKING: User wants RANKING of customers
{{"intent": "rank", "entities": {{"limit": 10, "metric": "sales"}}, "collection": "customers"}}

Q: "Products with low stock"
THINKING: User wants to SEARCH for products filtered by inventory
{{"intent": "search", "entities": {{"filter": "low_stock"}}, "collection": "products"}}

Q: "Total revenue this month"
THINKING: User wants SALES calculation for a time period
{{"intent": "sales", "entities": {{"metric": "revenue", "time_period": "this month"}}, "collection": "orders"}}

NOW ANALYZE:
Query: "{question}"

THINKING: [Explain your reasoning step by step]
JSON Response:"""

            response = await ollama_client.generate(
                prompt=prompt,
                model=settings.INTENT_MODEL,
                temperature=0.1,
                max_tokens=500
            )

            # Parse JSON from response
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group(0))
                result["confidence"] = 0.9  # High confidence for LLM
                return result

        except Exception as e:
            logger.error(f"LLM classification failed: {e}")

        # Fallback
        return {
            "intent": QueryIntent.UNKNOWN.value,
            "entities": {},
            "confidence": 0.0
        }


# Global intent classifier instance
intent_classifier = IntentClassifier()