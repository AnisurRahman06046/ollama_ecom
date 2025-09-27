"""MongoDB database connection and management."""

import asyncio
from typing import Optional, Dict, Any, List
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
from app.config import settings, COLLECTIONS
from app.utils.logger import logger


class MongoDBClient:
    """Singleton MongoDB client manager."""

    _instance: Optional['MongoDBClient'] = None
    _client: Optional[AsyncIOMotorClient] = None
    _database: Optional[AsyncIOMotorDatabase] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    async def connect(self) -> bool:
        """
        Connect to MongoDB server.

        Returns:
            True if connection successful, False otherwise
        """
        try:
            if self._client is None:
                logger.info(f"Connecting to MongoDB at {settings.MONGO_URI}")
                self._client = AsyncIOMotorClient(
                    settings.MONGO_URI,
                    serverSelectionTimeoutMS=5000,
                    maxPoolSize=50,
                    minPoolSize=10
                )

                # Test connection
                await self._client.admin.command('ping')

                # Get database
                self._database = self._client[settings.DB_NAME]

                logger.info(f"Successfully connected to MongoDB database: {settings.DB_NAME}")

                # Initialize collections if they don't exist
                await self._initialize_collections()

                return True

        except (ConnectionFailure, ServerSelectionTimeoutError) as e:
            logger.error(f"Failed to connect to MongoDB: {e}")
            self._client = None
            self._database = None
            return False
        except Exception as e:
            logger.error(f"Unexpected error connecting to MongoDB: {e}")
            self._client = None
            self._database = None
            return False

    async def disconnect(self):
        """Close MongoDB connection."""
        if self._client:
            self._client.close()
            self._client = None
            self._database = None
            logger.info("Disconnected from MongoDB")

    async def _initialize_collections(self):
        """Create collections and indexes if they don't exist."""
        try:
            existing_collections = await self._database.list_collection_names()

            for collection_name in COLLECTIONS.values():
                if collection_name not in existing_collections:
                    await self._database.create_collection(collection_name)
                    logger.info(f"Created collection: {collection_name}")

            # Create indexes for better query performance
            await self._create_indexes()

        except Exception as e:
            logger.error(f"Error initializing collections: {e}")

    async def _create_indexes(self):
        """Create indexes for optimal query performance."""
        try:
            # Products indexes
            products = self._database[COLLECTIONS["products"]]
            await products.create_index("name")
            await products.create_index("category")
            await products.create_index("price")
            await products.create_index("sku")

            # Customers indexes
            customers = self._database[COLLECTIONS["customers"]]
            await customers.create_index("email")
            await customers.create_index("customer_id")
            await customers.create_index("total_spent")

            # Orders indexes
            orders = self._database[COLLECTIONS["orders"]]
            await orders.create_index("customer_id")
            await orders.create_index("date")
            await orders.create_index("status")
            await orders.create_index("total")
            await orders.create_index("shop_id")

            logger.info("Created database indexes")

        except Exception as e:
            logger.warning(f"Error creating indexes: {e}")

    @property
    def database(self) -> Optional[AsyncIOMotorDatabase]:
        """Get database instance."""
        return self._database

    @property
    def is_connected(self) -> bool:
        """Check if connected to database."""
        return self._client is not None and self._database is not None

    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on database connection.

        Returns:
            Dictionary with health status and details
        """
        if not self.is_connected:
            return {
                "status": "unhealthy",
                "message": "Not connected to database"
            }

        try:
            # Ping database
            await self._client.admin.command('ping')

            # Get database stats
            stats = await self._database.command("dbStats")

            # Count documents in main collections
            collections_count = {}
            for name, collection_name in COLLECTIONS.items():
                count = await self._database[collection_name].count_documents({})
                collections_count[name] = count

            return {
                "status": "healthy",
                "database": settings.DB_NAME,
                "collections": collections_count,
                "stats": {
                    "dataSize": stats.get("dataSize", 0),
                    "storageSize": stats.get("storageSize", 0),
                    "collections": stats.get("collections", 0),
                    "objects": stats.get("objects", 0)
                }
            }

        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return {
                "status": "unhealthy",
                "message": str(e)
            }

    async def execute_aggregation(
        self,
        collection_name: str,
        pipeline: List[Dict[str, Any]],
        max_time_ms: int = 30000
    ) -> List[Dict[str, Any]]:
        """
        Execute aggregation pipeline on a collection.

        Args:
            collection_name: Name of the collection
            pipeline: Aggregation pipeline
            max_time_ms: Maximum execution time in milliseconds

        Returns:
            List of documents from aggregation result
        """
        if not self.is_connected:
            raise ConnectionError("Not connected to database")

        try:
            collection = self._database[collection_name]
            cursor = collection.aggregate(
                pipeline,
                allowDiskUse=True,
                maxTimeMS=max_time_ms
            )

            results = await cursor.to_list(length=settings.MAX_RESULT_LIMIT)
            return results

        except Exception as e:
            logger.error(f"Aggregation error on {collection_name}: {e}")
            raise


# Global MongoDB client instance
mongodb_client = MongoDBClient()


async def get_database() -> AsyncIOMotorDatabase:
    """
    Dependency to get database instance.

    Returns:
        Database instance

    Raises:
        ConnectionError if not connected
    """
    if not mongodb_client.is_connected:
        if not await mongodb_client.connect():
            raise ConnectionError("Failed to connect to MongoDB")

    return mongodb_client.database