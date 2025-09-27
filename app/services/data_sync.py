"""Dynamic data synchronization service - preserves ALL fields from MySQL."""

import asyncio
import aiomysql
import hashlib
import uuid
from typing import Dict, Any, List, Optional
from datetime import datetime, date, time, timezone
from decimal import Decimal
from app.core.database import mongodb_client
from app.config import settings
from app.utils.logger import logger


class DataSyncService:
    """
    Service to sync ALL data from MySQL to MongoDB WITHOUT schema restrictions.
    Preserves every field from the source database.
    """

    def __init__(self):
        self.mysql_config = {
            'host': settings.MYSQL_HOST,
            'port': settings.MYSQL_PORT,
            'user': settings.MYSQL_USER,
            'password': settings.MYSQL_PASSWORD,
            'db': settings.MYSQL_DATABASE,
            'charset': 'utf8mb4'
        }
        self.batch_size = 1000

        # Only handle data type conversions, not field mappings
        self.type_handlers = {
            datetime: lambda x: x.isoformat() if x else None,
            date: lambda x: x.isoformat() if x else None,
            time: lambda x: x.isoformat() if x else None,
            Decimal: lambda x: float(x) if x else 0.0,
            bytes: lambda x: x.decode('utf-8', errors='ignore') if x else '',
            memoryview: lambda x: x.tobytes().decode('utf-8', errors='ignore') if x else ''
        }

    def _convert_value(self, value: Any) -> Any:
        """
        Convert Python/MySQL types to MongoDB-compatible types.
        Returns original value if no conversion needed.
        """
        if value is None:
            return None

        # Check if value type needs conversion
        value_type = type(value)

        if value_type in self.type_handlers:
            return self.type_handlers[value_type](value)

        # Handle lists and dicts recursively
        if isinstance(value, list):
            return [self._convert_value(item) for item in value]

        if isinstance(value, dict):
            return {k: self._convert_value(v) for k, v in value.items()}

        # Return as-is for basic types (str, int, float, bool)
        return value

    def _transform_row(self, row: Dict[str, Any], table_name: str) -> Dict[str, Any]:
        """
        Transform a single row, preserving ALL fields.
        Only converts data types that MongoDB can't handle.
        """
        document = {}

        for field_name, value in row.items():
            # Keep original field name (no mapping/schema)
            mongo_value = self._convert_value(value)
            document[field_name] = mongo_value

        # Add sync metadata
        document['_sync_metadata'] = {
            'source_table': table_name,
            'synced_at': datetime.now(timezone.utc).isoformat(),
            'sync_version': '2.0'  # Dynamic version
        }

        # Generate MongoDB _id if needed
        document['_id'] = self._get_document_id(row, table_name)

        return document

    def _get_document_id(self, row: Dict[str, Any], table_name: str) -> str:
        """
        Generate a unique _id for MongoDB document.
        Tries common primary key names, falls back to composite key.
        """
        # Common primary key field names
        pk_candidates = ['id', '_id', f'{table_name}_id', 'uuid', 'guid']

        for pk in pk_candidates:
            if pk in row and row[pk] is not None:
                return str(row[pk])

        # Fallback: create composite key from first few non-null values
        key_parts = []
        for k, v in sorted(row.items()):
            if v is not None and not k.startswith('_'):
                key_parts.append(f"{k}:{v}")
                if len(key_parts) >= 5:  # Use first 5 fields
                    break

        if key_parts:
            # Create a hash of the composite key to keep it short
            composite = "|".join(key_parts)
            return hashlib.md5(composite.encode()).hexdigest()

        # Last resort: generate a new UUID
        return str(uuid.uuid4())

    async def _get_all_mysql_tables(self) -> List[str]:
        """
        Get all table names from MySQL database.

        Returns:
            List of table names
        """
        tables = []
        try:
            mysql_conn = await aiomysql.connect(**self.mysql_config)
            async with mysql_conn.cursor() as cursor:
                # Get all tables from the database
                await cursor.execute("SHOW TABLES")
                result = await cursor.fetchall()

                for row in result:
                    table_name = row[0]
                    # Add backticks for reserved words
                    if table_name.lower() in ['order', 'group', 'user', 'table', 'index']:
                        table_name = f'`{table_name}`'
                    tables.append(table_name)

            mysql_conn.close()
        except Exception as e:
            logger.error(f"Failed to get MySQL tables: {e}")

        return tables

    async def sync_all_data(self, sync_all_tables: bool = True) -> Dict[str, Any]:
        """
        Sync ALL data from MySQL to MongoDB without schema restrictions.

        Args:
            sync_all_tables: If True, sync ALL tables from MySQL. If False, use predefined list.

        Returns:
            Sync results with statistics
        """
        logger.info("Starting dynamic data sync from MySQL to MongoDB...")

        results = {
            'success': True,
            'synced_at': datetime.utcnow(),
            'collections': {}
        }

        # Tables to sync
        if sync_all_tables:
            # Get ALL tables from MySQL
            tables_to_sync = await self._get_all_mysql_tables()
            logger.info(f"Found {len(tables_to_sync)} tables in MySQL database")
        else:
            # Use predefined list
            tables_to_sync = [
                'user',
                'shop',
                '`order`',  # Backticks for reserved word
                'order_product',
                'product',
                'customer',
                'sku_stock',
                'warehouse'
            ]

        try:
            # Connect to MySQL
            mysql_conn = await aiomysql.connect(**self.mysql_config)

            # Sync each table
            for table in tables_to_sync:
                # Keep EXACT same table name - just remove backticks if present
                collection_name = table.replace('`', '')  # Remove backticks only

                # NO transformations - keep exact same name
                # This ensures MySQL table 'product' goes to MongoDB collection 'product'
                # and 'order' goes to 'order', etc.

                await self._sync_table(
                    mysql_conn,
                    table,
                    collection_name,
                    results
                )

            mysql_conn.close()

            logger.info(f"Data sync completed: {results}")

        except Exception as e:
            logger.error(f"Data sync failed: {e}")
            results['success'] = False
            results['error'] = str(e)

        return results

    async def _sync_table(
        self,
        mysql_conn,
        table_name: str,
        collection_name: str,
        results: Dict
    ):
        """
        Sync a single table to MongoDB collection WITHOUT schema.
        Preserves ALL fields from MySQL.

        Args:
            mysql_conn: MySQL connection
            table_name: Source table name
            collection_name: Target collection name
            results: Results dictionary to update
        """
        try:
            async with mysql_conn.cursor(aiomysql.DictCursor) as cursor:
                # First, get the total count
                count_query = f"SELECT COUNT(*) as total FROM {table_name}"
                await cursor.execute(count_query)
                count_result = await cursor.fetchone()
                total_records = count_result['total']

                logger.info(f"Syncing {total_records} records from {table_name} to {collection_name}")

                # Get MongoDB collection
                db = mongodb_client.database
                collection = db[collection_name]

                # Clear existing data (optional - comment out for incremental sync)
                await collection.delete_many({})

                # Sync ALL records in batches
                synced_count = 0
                offset = 0

                while offset < total_records:
                    # Fetch batch - NO LIMIT on total records, just batch processing
                    query = f"SELECT * FROM {table_name} LIMIT {self.batch_size} OFFSET {offset}"
                    await cursor.execute(query)
                    rows = await cursor.fetchall()

                    if not rows:
                        break

                    # Transform rows dynamically (preserving ALL fields)
                    documents = []
                    for row in rows:
                        # Clean table name for use in document
                        clean_table_name = table_name.replace('`', '')
                        doc = self._transform_row(row, clean_table_name)
                        documents.append(doc)

                    # Insert batch into MongoDB
                    if documents:
                        try:
                            await collection.insert_many(documents, ordered=False)
                            synced_count += len(documents)
                        except Exception as batch_error:
                            logger.warning(f"Batch insert error for {collection_name}: {batch_error}")
                            # Try inserting one by one for this batch
                            for doc in documents:
                                try:
                                    # Remove _id to let MongoDB generate a new one if duplicate
                                    if '_id' in doc and batch_error.__class__.__name__ == 'BulkWriteError':
                                        doc['_id'] = str(uuid.uuid4())
                                    await collection.insert_one(doc)
                                    synced_count += 1
                                except Exception as e:
                                    logger.debug(f"Skipping document: {e}")

                    offset += self.batch_size

                    # Log progress for large tables
                    if offset % 10000 == 0:
                        logger.info(f"Progress: {offset}/{total_records} records synced for {table_name}")

                results['collections'][collection_name] = {
                    'count': synced_count,
                    'total': total_records,
                    'status': 'success'
                }
                logger.info(f"Successfully synced {synced_count}/{total_records} records for {collection_name}")

        except Exception as e:
            logger.error(f"Error syncing {table_name}: {e}")
            results['collections'][collection_name] = {
                'status': 'failed',
                'error': str(e)
            }

    async def get_sync_stats(self) -> Dict[str, Any]:
        """Get statistics about synced data to verify all fields are preserved."""
        try:
            db = mongodb_client.database
            stats = {}

            # Get all collection names
            collection_names = await db.list_collection_names()

            for collection_name in collection_names:
                collection = db[collection_name]
                count = await collection.count_documents({})

                # Get sample document to show ALL fields that were synced
                sample = await collection.find_one()

                if sample:
                    # Convert ObjectId and other non-serializable types to strings
                    sample_serializable = {}
                    for key, value in sample.items():
                        if hasattr(value, '__str__'):
                            sample_serializable[key] = str(value)
                        else:
                            sample_serializable[key] = value

                    # Remove the _sync_metadata for cleaner display
                    sample_fields = sample_serializable.copy()
                    sample_fields.pop('_sync_metadata', None)
                    fields = list(sample_fields.keys())
                else:
                    fields = []
                    sample_serializable = None

                stats[collection_name] = {
                    'document_count': count,
                    'field_count': len(fields),
                    'fields': fields,
                    'sample_document': sample_serializable if sample_serializable and len(fields) < 50 else None
                }

            return {
                'success': True,
                'collections': stats,
                'timestamp': datetime.utcnow()
            }

        except Exception as e:
            logger.error(f"Error getting sync stats: {e}")
            return {
                'success': False,
                'error': str(e)
            }


# Global sync service instance
data_sync_service = DataSyncService()