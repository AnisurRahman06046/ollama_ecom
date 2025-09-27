"""Timeout handling with graceful fallback for long queries."""

import asyncio
import time
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from app.utils.logger import logger


class TimeoutHandler:
    """Handles query timeouts with graceful fallback strategies."""

    def __init__(self, quick_timeout: float = 3.0, medium_timeout: float = 8.0, max_timeout: float = 30.0):
        """
        Initialize timeout handler with progressive timeout strategy.

        Args:
            quick_timeout: Timeout for cached/template queries (3 seconds)
            medium_timeout: Timeout for regular queries (8 seconds)
            max_timeout: Maximum timeout for complex queries (30 seconds)
        """
        self.quick_timeout = quick_timeout
        self.medium_timeout = medium_timeout
        self.max_timeout = max_timeout

    async def execute_with_timeout(
        self,
        func,
        timeout: float,
        fallback_func=None,
        *args,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Execute function with timeout and optional fallback.

        Args:
            func: Async function to execute
            timeout: Timeout in seconds
            fallback_func: Optional fallback function if timeout occurs
            *args, **kwargs: Arguments to pass to the function

        Returns:
            Result from func or fallback_func
        """
        try:
            result = await asyncio.wait_for(
                func(*args, **kwargs),
                timeout=timeout
            )
            return result
        except asyncio.TimeoutError:
            logger.warning(f"Function {func.__name__} timed out after {timeout}s")
            if fallback_func:
                logger.info("Executing fallback function")
                return await fallback_func(*args, **kwargs)
            raise

    async def execute_with_progressive_timeout(
        self,
        quick_func,
        medium_func,
        full_func,
        *args,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Try progressively more complex queries with increasing timeouts.

        Args:
            quick_func: Fast query function (e.g., cached/template)
            medium_func: Medium complexity query
            full_func: Full query with all features

        Returns:
            First successful result
        """
        # Try quick query first
        try:
            result = await self.execute_with_timeout(
                quick_func,
                self.quick_timeout,
                *args,
                **kwargs
            )
            if result and result.get("success"):
                return result
        except (asyncio.TimeoutError, Exception) as e:
            logger.debug(f"Quick query failed: {e}")

        # Try medium complexity query
        try:
            result = await self.execute_with_timeout(
                medium_func,
                self.medium_timeout,
                *args,
                **kwargs
            )
            if result and result.get("success"):
                return result
        except (asyncio.TimeoutError, Exception) as e:
            logger.debug(f"Medium query failed: {e}")

        # Finally, try full query with max timeout
        try:
            result = await self.execute_with_timeout(
                full_func,
                self.max_timeout,
                *args,
                **kwargs
            )
            return result
        except asyncio.TimeoutError:
            logger.error(f"All query attempts timed out")
            return self._timeout_response(*args, **kwargs)

    def _timeout_response(self, *args, **kwargs) -> Dict[str, Any]:
        """Generate timeout response with helpful message."""
        question = kwargs.get("question", "")

        # Provide specific guidance based on query type
        if "sales report" in question.lower() or "revenue" in question.lower():
            message = (
                "Query processing took too long. For sales reports, try:\n"
                "1. Specifying a shorter date range (e.g., 'last 7 days' instead of 'this month')\n"
                "2. Asking for specific metrics (e.g., 'total revenue' instead of 'full sales report')\n"
                "3. Using pre-aggregated data by asking 'quick sales summary'"
            )
        elif "product" in question.lower():
            message = (
                "Query processing took too long. For product queries, try:\n"
                "1. Searching for specific product names or categories\n"
                "2. Limiting results (e.g., 'top 10 products')\n"
                "3. Using simpler filters"
            )
        else:
            message = "Query processing took too long. Please try a simpler question."

        return {
            "success": False,
            "question": question,
            "answer": message,
            "results": [],
            "metadata": {
                "timeout": True,
                "duration": self.max_timeout,
                "method": "timeout_fallback"
            }
        }


# Global timeout handler instance
timeout_handler = TimeoutHandler()