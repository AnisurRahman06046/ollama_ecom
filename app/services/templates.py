"""Pre-defined query templates for common e-commerce queries."""

from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from app.config import COLLECTIONS


class QueryTemplates:
    """Collection of optimized query templates for common operations."""

    @staticmethod
    def count_template(
        collection: str,
        match: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Template for counting documents.

        Args:
            collection: Collection name
            match: Optional match criteria

        Returns:
            Aggregation pipeline
        """
        pipeline = []
        if match:
            pipeline.append({"$match": match})
        pipeline.append({"$count": "count"})
        return pipeline

    @staticmethod
    def rank_template(
        collection: str,
        group_by: str,
        sum_field: str,
        limit: int = 10,
        match: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Template for ranking/top-N queries.

        Args:
            collection: Collection name
            group_by: Field to group by
            sum_field: Field to sum
            limit: Number of results
            match: Optional match criteria

        Returns:
            Aggregation pipeline
        """
        pipeline = []
        if match:
            pipeline.append({"$match": match})

        pipeline.extend([
            {"$group": {
                "_id": f"${group_by}",
                "value": {"$sum": f"${sum_field}"},
                "count": {"$sum": 1}
            }},
            {"$sort": {"value": -1}},
            {"$limit": limit}
        ])
        return pipeline

    @staticmethod
    def time_series_template(
        collection: str,
        date_field: str,
        value_field: str,
        granularity: str = "day",
        match: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Template for time series aggregation.

        Args:
            collection: Collection name
            date_field: Date field name
            value_field: Value field to aggregate
            granularity: Time granularity (day, week, month)
            match: Optional match criteria

        Returns:
            Aggregation pipeline
        """
        # Date format based on granularity
        date_formats = {
            "day": "%Y-%m-%d",
            "week": "%Y-%U",
            "month": "%Y-%m",
            "year": "%Y"
        }
        date_format = date_formats.get(granularity, "%Y-%m-%d")

        pipeline = []
        if match:
            pipeline.append({"$match": match})

        pipeline.extend([
            {"$group": {
                "_id": {
                    "$dateToString": {
                        "format": date_format,
                        "date": f"${date_field}"
                    }
                },
                "value": {"$sum": f"${value_field}"},
                "count": {"$sum": 1}
            }},
            {"$sort": {"_id": 1}}
        ])
        return pipeline

    @staticmethod
    def product_search_template(
        search_term: str,
        category: Optional[str] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Template for product search queries.

        Args:
            search_term: Search term
            category: Optional category filter
            min_price: Minimum price
            max_price: Maximum price
            limit: Number of results

        Returns:
            Aggregation pipeline
        """
        match_conditions = []

        # Text search
        if search_term:
            match_conditions.append({
                "$or": [
                    {"name": {"$regex": search_term, "$options": "i"}},
                    {"description": {"$regex": search_term, "$options": "i"}},
                    {"brand": {"$regex": search_term, "$options": "i"}}
                ]
            })

        # Category filter
        if category:
            match_conditions.append({"category": category})

        # Price range
        price_condition = {}
        if min_price is not None:
            price_condition["$gte"] = min_price
        if max_price is not None:
            price_condition["$lte"] = max_price
        if price_condition:
            match_conditions.append({"price": price_condition})

        pipeline = []
        if match_conditions:
            if len(match_conditions) == 1:
                pipeline.append({"$match": match_conditions[0]})
            else:
                pipeline.append({"$match": {"$and": match_conditions}})

        pipeline.extend([
            {"$sort": {"name": 1}},
            {"$limit": limit}
        ])

        return pipeline

    @staticmethod
    def customer_analytics_template(
        metric: str = "total_spent",
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Template for customer analytics queries.

        Args:
            metric: Metric to analyze
            limit: Number of results

        Returns:
            Aggregation pipeline
        """
        return [
            {"$sort": {metric: -1}},
            {"$limit": limit},
            {"$project": {
                "_id": 1,
                "name": 1,
                "email": 1,
                metric: 1,
                "total_orders": 1,
                "loyalty_tier": 1
            }}
        ]

    @staticmethod
    def order_status_template(
        status: Optional[str] = None,
        date_range_days: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Template for order status queries.

        Args:
            status: Order status filter
            date_range_days: Number of days to look back

        Returns:
            Aggregation pipeline
        """
        match_conditions = {}

        if status:
            match_conditions["status"] = status

        if date_range_days:
            cutoff_date = datetime.now() - timedelta(days=date_range_days)
            match_conditions["date"] = {"$gte": cutoff_date.isoformat()}

        pipeline = []
        if match_conditions:
            pipeline.append({"$match": match_conditions})

        pipeline.extend([
            {"$group": {
                "_id": "$status",
                "count": {"$sum": 1},
                "total_value": {"$sum": "$total"}
            }},
            {"$sort": {"count": -1}}
        ])

        return pipeline

    @staticmethod
    def inventory_alert_template(
        threshold: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Template for low inventory alerts.

        Args:
            threshold: Stock threshold

        Returns:
            Aggregation pipeline
        """
        return [
            {"$match": {"stock": {"$lte": threshold}}},
            {"$sort": {"stock": 1}},
            {"$project": {
                "_id": 1,
                "name": 1,
                "sku": 1,
                "stock": 1,
                "category": 1,
                "alert": {"$literal": "Low Stock"}
            }}
        ]

    @staticmethod
    def sales_by_category_template(
        date_range_days: Optional[int] = 30
    ) -> List[Dict[str, Any]]:
        """
        Template for sales by category analysis.

        Args:
            date_range_days: Number of days to analyze

        Returns:
            Aggregation pipeline
        """
        pipeline = []

        if date_range_days:
            cutoff_date = datetime.now() - timedelta(days=date_range_days)
            pipeline.append({
                "$match": {
                    "date": {"$gte": cutoff_date.isoformat()},
                    "status": "completed"
                }
            })

        pipeline.extend([
            {"$unwind": "$items"},
            {"$lookup": {
                "from": "products",
                "localField": "items.product_id",
                "foreignField": "_id",
                "as": "product"
            }},
            {"$unwind": "$product"},
            {"$group": {
                "_id": "$product.category",
                "total_sales": {"$sum": {"$multiply": ["$items.quantity", "$items.price"]}},
                "items_sold": {"$sum": "$items.quantity"}
            }},
            {"$sort": {"total_sales": -1}}
        ])

        return pipeline

    @staticmethod
    def average_order_value_template(
        group_by: str = "month"
    ) -> List[Dict[str, Any]]:
        """
        Template for average order value analysis.

        Args:
            group_by: Grouping period (day, week, month)

        Returns:
            Aggregation pipeline
        """
        date_formats = {
            "day": "%Y-%m-%d",
            "week": "%Y-%U",
            "month": "%Y-%m"
        }
        date_format = date_formats.get(group_by, "%Y-%m")

        return [
            {"$match": {"status": "completed"}},
            {"$group": {
                "_id": {
                    "$dateToString": {
                        "format": date_format,
                        "date": "$date"
                    }
                },
                "avg_order_value": {"$avg": "$total"},
                "total_orders": {"$sum": 1},
                "total_revenue": {"$sum": "$total"}
            }},
            {"$sort": {"_id": 1}}
        ]


# Export template functions
templates = QueryTemplates()