"""Specialized handler for sales report queries with optimizations."""

import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from app.core.database import mongodb_client
from app.utils.logger import logger


class SalesReportHandler:
    """Handles sales report queries with optimizations."""

    def __init__(self):
        """Initialize sales report handler."""
        self.cached_aggregations = {}

    async def generate_quick_summary(
        self,
        shop_id: int,
        date_range: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Generate quick sales summary using optimized pipeline.

        Args:
            shop_id: Shop identifier
            date_range: Optional date range filter

        Returns:
            Quick summary statistics
        """
        try:
            # Build optimized pipeline for quick summary
            pipeline = [
                {"$match": {"shop_id": shop_id}},
            ]

            # Add date filter if provided
            if date_range:
                pipeline[0]["$match"]["created_at"] = date_range

            # Quick aggregation - just count and sum
            pipeline.extend([
                {"$group": {
                    "_id": None,
                    "total_orders": {"$sum": 1},
                    "total_revenue": {"$sum": "$grand_total"},
                    "avg_order_value": {"$avg": "$grand_total"},
                    "total_paid": {"$sum": "$paid"},
                    "total_due": {"$sum": "$due"}
                }},
                {"$project": {
                    "_id": 0,
                    "total_orders": 1,
                    "total_revenue": {"$round": ["$total_revenue", 2]},
                    "avg_order_value": {"$round": ["$avg_order_value", 2]},
                    "total_paid": {"$round": ["$total_paid", 2]},
                    "total_due": {"$round": ["$total_due", 2]}
                }}
            ])

            # Execute with short timeout
            results = await mongodb_client.execute_aggregation(
                collection_name="order",
                pipeline=pipeline,
                max_time_ms=3000  # 3 second timeout for quick summary
            )

            if results and len(results) > 0:
                return {
                    "success": True,
                    "summary": results[0],
                    "method": "quick_summary"
                }
            else:
                return {
                    "success": True,
                    "summary": {
                        "total_orders": 0,
                        "total_revenue": 0,
                        "avg_order_value": 0,
                        "total_paid": 0,
                        "total_due": 0
                    },
                    "method": "quick_summary"
                }

        except Exception as e:
            logger.error(f"Quick summary generation failed: {e}")
            return {
                "success": False,
                "error": str(e),
                "method": "quick_summary"
            }

    async def generate_detailed_report(
        self,
        shop_id: int,
        date_range: Optional[Dict[str, Any]] = None,
        group_by: str = "day",
        limit: int = 30
    ) -> Dict[str, Any]:
        """
        Generate detailed sales report with time series data.

        Args:
            shop_id: Shop identifier
            date_range: Optional date range filter
            group_by: Grouping period (day, week, month)
            limit: Maximum number of results

        Returns:
            Detailed sales report
        """
        try:
            # Build pipeline for detailed report
            pipeline = [
                {"$match": {"shop_id": shop_id}},
            ]

            # Add date filter
            if date_range:
                pipeline[0]["$match"]["created_at"] = date_range

            # Determine grouping format
            date_format = {
                "day": "%Y-%m-%d",
                "week": "%Y-W%V",
                "month": "%Y-%m"
            }.get(group_by, "%Y-%m-%d")

            # Add time series grouping
            pipeline.extend([
                {"$group": {
                    "_id": {
                        "$dateToString": {
                            "format": date_format,
                            "date": {"$dateFromString": {"dateString": "$created_at"}}
                        }
                    },
                    "orders": {"$sum": 1},
                    "revenue": {"$sum": "$grand_total"},
                    "paid": {"$sum": "$paid"},
                    "due": {"$sum": "$due"},
                    "avg_value": {"$avg": "$grand_total"}
                }},
                {"$sort": {"_id": -1}},
                {"$limit": limit},
                {"$project": {
                    "period": "$_id",
                    "_id": 0,
                    "orders": 1,
                    "revenue": {"$round": ["$revenue", 2]},
                    "paid": {"$round": ["$paid", 2]},
                    "due": {"$round": ["$due", 2]},
                    "avg_value": {"$round": ["$avg_value", 2]}
                }}
            ])

            # Execute with medium timeout
            results = await mongodb_client.execute_aggregation(
                collection_name="order",
                pipeline=pipeline,
                max_time_ms=8000  # 8 second timeout for detailed report
            )

            return {
                "success": True,
                "report": results,
                "method": "detailed_report",
                "group_by": group_by
            }

        except Exception as e:
            logger.error(f"Detailed report generation failed: {e}")
            return {
                "success": False,
                "error": str(e),
                "method": "detailed_report"
            }

    async def generate_top_products_report(
        self,
        shop_id: int,
        date_range: Optional[Dict[str, Any]] = None,
        limit: int = 10
    ) -> Dict[str, Any]:
        """
        Generate top products report from order items.

        Args:
            shop_id: Shop identifier
            date_range: Optional date range filter
            limit: Number of top products to return

        Returns:
            Top products report
        """
        try:
            # Pipeline for top products
            pipeline = [
                {"$match": {"shop_id": shop_id}},
            ]

            if date_range:
                pipeline[0]["$match"]["created_at"] = date_range

            # Join with order_items and aggregate
            pipeline.extend([
                {"$lookup": {
                    "from": "order_items",
                    "localField": "id",
                    "foreignField": "order_id",
                    "as": "items"
                }},
                {"$unwind": "$items"},
                {"$group": {
                    "_id": "$items.product_id",
                    "product_name": {"$first": "$items.product_name"},
                    "quantity_sold": {"$sum": "$items.quantity"},
                    "revenue": {"$sum": {"$multiply": ["$items.price", "$items.quantity"]}}
                }},
                {"$sort": {"revenue": -1}},
                {"$limit": limit},
                {"$project": {
                    "product_id": "$_id",
                    "_id": 0,
                    "product_name": 1,
                    "quantity_sold": 1,
                    "revenue": {"$round": ["$revenue", 2]}
                }}
            ])

            # Execute with medium timeout
            results = await mongodb_client.execute_aggregation(
                collection_name="order",
                pipeline=pipeline,
                max_time_ms=8000  # 8 second timeout
            )

            return {
                "success": True,
                "top_products": results,
                "method": "top_products"
            }

        except Exception as e:
            logger.error(f"Top products report failed: {e}")
            return {
                "success": False,
                "error": str(e),
                "method": "top_products"
            }

    async def generate_sales_report(
        self,
        shop_id: int,
        question: str,
        report_type: str = "auto"
    ) -> Dict[str, Any]:
        """
        Generate sales report based on question analysis.

        Args:
            shop_id: Shop identifier
            question: User's question
            report_type: Type of report (auto, quick, detailed, products)

        Returns:
            Sales report data
        """
        # Parse date range from question
        date_range = self._parse_date_range(question)

        # Determine report type from question if auto
        if report_type == "auto":
            report_type = self._determine_report_type(question)

        try:
            # Generate appropriate report based on type
            if report_type == "quick":
                summary = await self.generate_quick_summary(shop_id, date_range)
                if summary["success"]:
                    return self._format_quick_response(summary["summary"], question)

            elif report_type == "detailed":
                # Determine grouping from question
                group_by = self._determine_grouping(question)
                report = await self.generate_detailed_report(
                    shop_id, date_range, group_by
                )
                if report["success"]:
                    return self._format_detailed_response(report["report"], question, group_by)

            elif report_type == "products":
                products = await self.generate_top_products_report(shop_id, date_range)
                if products["success"]:
                    return self._format_products_response(products["top_products"], question)

            # Default: try quick summary first, then detailed
            summary = await self.generate_quick_summary(shop_id, date_range)
            if summary["success"]:
                return self._format_quick_response(summary["summary"], question)

        except Exception as e:
            logger.error(f"Sales report generation failed: {e}")

        # Fallback response
        return {
            "success": False,
            "question": question,
            "answer": "Unable to generate sales report. Please try a simpler query or specify a date range.",
            "results": [],
            "metadata": {
                "error": "report_generation_failed"
            }
        }

    def _parse_date_range(self, question: str) -> Optional[Dict[str, Any]]:
        """Parse date range from question text."""
        question_lower = question.lower()
        now = datetime.utcnow()

        # Common date patterns
        if "today" in question_lower:
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            return {"$gte": start.isoformat()}

        elif "yesterday" in question_lower:
            yesterday = now - timedelta(days=1)
            start = yesterday.replace(hour=0, minute=0, second=0, microsecond=0)
            end = now.replace(hour=0, minute=0, second=0, microsecond=0)
            return {"$gte": start.isoformat(), "$lt": end.isoformat()}

        elif "this week" in question_lower or "current week" in question_lower:
            start = now - timedelta(days=now.weekday())
            start = start.replace(hour=0, minute=0, second=0, microsecond=0)
            return {"$gte": start.isoformat()}

        elif "last week" in question_lower:
            end = now - timedelta(days=now.weekday())
            start = end - timedelta(days=7)
            start = start.replace(hour=0, minute=0, second=0, microsecond=0)
            end = end.replace(hour=0, minute=0, second=0, microsecond=0)
            return {"$gte": start.isoformat(), "$lt": end.isoformat()}

        elif "this month" in question_lower or "current month" in question_lower:
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            return {"$gte": start.isoformat()}

        elif "last month" in question_lower:
            end = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            start = (end - timedelta(days=1)).replace(day=1)
            return {"$gte": start.isoformat(), "$lt": end.isoformat()}

        elif "last 7 days" in question_lower:
            start = now - timedelta(days=7)
            return {"$gte": start.isoformat()}

        elif "last 30 days" in question_lower:
            start = now - timedelta(days=30)
            return {"$gte": start.isoformat()}

        # No specific date range found
        return None

    def _determine_report_type(self, question: str) -> str:
        """Determine report type from question."""
        question_lower = question.lower()

        if any(word in question_lower for word in ["summary", "quick", "total", "overall"]):
            return "quick"
        elif any(word in question_lower for word in ["detailed", "breakdown", "daily", "weekly", "monthly"]):
            return "detailed"
        elif any(word in question_lower for word in ["product", "item", "best selling", "top"]):
            return "products"
        else:
            return "quick"  # Default to quick summary

    def _determine_grouping(self, question: str) -> str:
        """Determine time grouping from question."""
        question_lower = question.lower()

        if "daily" in question_lower or "by day" in question_lower:
            return "day"
        elif "weekly" in question_lower or "by week" in question_lower:
            return "week"
        elif "monthly" in question_lower or "by month" in question_lower:
            return "month"
        else:
            return "day"  # Default to daily

    def _format_quick_response(self, summary: Dict[str, Any], question: str) -> Dict[str, Any]:
        """Format quick summary response."""
        answer = (
            f"Sales Summary:\n"
            f"- Total Orders: {summary['total_orders']}\n"
            f"- Total Revenue: ${summary['total_revenue']:,.2f}\n"
            f"- Average Order Value: ${summary['avg_order_value']:,.2f}\n"
            f"- Total Paid: ${summary['total_paid']:,.2f}\n"
            f"- Total Due: ${summary['total_due']:,.2f}"
        )

        return {
            "success": True,
            "question": question,
            "answer": answer,
            "results": [summary],
            "metadata": {
                "method": "quick_summary",
                "optimized": True
            }
        }

    def _format_detailed_response(
        self,
        report: List[Dict[str, Any]],
        question: str,
        group_by: str
    ) -> Dict[str, Any]:
        """Format detailed report response."""
        if not report:
            answer = "No sales data found for the specified period."
        else:
            # Create summary from detailed data
            total_orders = sum(r["orders"] for r in report)
            total_revenue = sum(r["revenue"] for r in report)

            answer = (
                f"Sales Report ({group_by.capitalize()}ly):\n"
                f"Total: {total_orders} orders, ${total_revenue:,.2f} revenue\n\n"
                f"Recent {group_by}s:\n"
            )

            for item in report[:5]:  # Show top 5 periods
                answer += f"- {item['period']}: {item['orders']} orders, ${item['revenue']:,.2f}\n"

        return {
            "success": True,
            "question": question,
            "answer": answer,
            "results": report,
            "metadata": {
                "method": "detailed_report",
                "group_by": group_by,
                "optimized": True
            }
        }

    def _format_products_response(self, products: List[Dict[str, Any]], question: str) -> Dict[str, Any]:
        """Format top products response."""
        if not products:
            answer = "No product sales data found for the specified period."
        else:
            answer = "Top Selling Products:\n"
            for i, product in enumerate(products[:10], 1):
                answer += (
                    f"{i}. {product.get('product_name', f'Product {product['product_id']}')} - "
                    f"{product['quantity_sold']} sold, ${product['revenue']:,.2f} revenue\n"
                )

        return {
            "success": True,
            "question": question,
            "answer": answer,
            "results": products,
            "metadata": {
                "method": "top_products",
                "optimized": True
            }
        }


# Global sales report handler instance
sales_report_handler = SalesReportHandler()