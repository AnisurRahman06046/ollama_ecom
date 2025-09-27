"""Main FastAPI application for Ollama E-commerce Assistant."""

import time
import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any

from app.config import settings
from app.core.database import mongodb_client
from app.services.ollama_client import ollama_client
from app.services.query_processor import query_processor
from app.services.data_sync import data_sync_service
from app.services.schema_manager import schema_manager
from app.services.optimized_processor import optimized_processor
from app.services.ai_query_builder import ai_query_builder
from app.services.query_cache import query_cache
from app.services.enhanced_processor import enhanced_processor
from app.utils.logger import logger


# Request/Response models
class QueryRequest(BaseModel):
    """Query request model."""
    question: str
    shop_id: Optional[int] = None
    context: Optional[Dict[str, Any]] = None


class HealthResponse(BaseModel):
    """Health check response model."""
    status: str
    database: Dict[str, Any]
    ollama: Dict[str, Any]
    version: str


# Lifespan manager for startup/shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle."""
    # Startup
    logger.info("Starting Ollama E-commerce Assistant...")

    # Connect to MongoDB
    connected = await mongodb_client.connect()
    if not connected:
        logger.error("Failed to connect to MongoDB")
        raise Exception("Database connection failed")

    # Initialize Ollama client
    await ollama_client.initialize()

    # Load database schema at startup
    logger.info("Loading database schema...")
    try:
        await schema_manager.initialize()
        schema_summary = schema_manager.get_schema_summary()
        logger.info(f"Schema loaded: {schema_summary['statistics']['collections']} collections with {schema_summary['statistics']['total_documents']} documents")
    except Exception as e:
        logger.warning(f"Failed to load schema at startup: {e}. Will retry on first query.")

    logger.info("Application started successfully")

    yield

    # Shutdown
    logger.info("Shutting down application...")
    await mongodb_client.disconnect()
    await ollama_client.close()
    logger.info("Application shutdown complete")


# Create FastAPI app
app = FastAPI(
    title="Ollama E-commerce Assistant",
    description="Natural language query interface for e-commerce data using Ollama",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Middleware for request timing
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    """Add processing time to response headers."""
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(round(process_time, 3))
    return response


# Exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle uncaught exceptions."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": "Internal server error",
            "message": str(exc) if settings.LOG_LEVEL == "DEBUG" else "An error occurred"
        }
    )


# Routes
@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "Ollama E-commerce Assistant",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
        "endpoints": {
            "query": "/api/ask",
            "health": "/api/health",
            "models": "/api/models",
            "schema": "/api/schema",
            "schema_refresh": "/api/schema/refresh"
        }
    }


@app.get("/api/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    # Check database
    db_health = await mongodb_client.health_check()

    # Check Ollama
    ollama_health = {
        "status": "healthy" if ollama_client.available_models else "unhealthy",
        "available_models": ollama_client.available_models
    }

    overall_status = "healthy"
    if db_health["status"] != "healthy" or ollama_health["status"] != "healthy":
        overall_status = "degraded"

    return HealthResponse(
        status=overall_status,
        database=db_health,
        ollama=ollama_health,
        version="1.0.0"
    )


@app.post("/api/ask")
async def process_query(request: QueryRequest):
    """
    Process a natural language query.

    Args:
        request: Query request with question and optional context

    Returns:
        Query results with summary and metadata
    """
    try:
        # Process the query
        result = await query_processor.process_query(
            question=request.question,
            shop_id=request.shop_id,
            user_context=request.context
        )

        return result

    except Exception as e:
        logger.error(f"Query processing error: {e}")
        raise HTTPException(
            status_code=500,
            detail=str(e) if settings.LOG_LEVEL == "DEBUG" else "Query processing failed"
        )


@app.get("/api/models")
async def list_models():
    """List available Ollama models."""
    try:
        models = await ollama_client.check_available_models()
        return {
            "success": True,
            "models": models,
            "configured": {
                "intent": settings.INTENT_MODEL,
                "pipeline": settings.PIPELINE_MODEL,
                "conversation": settings.CONVERSATION_MODEL
            }
        }
    except Exception as e:
        logger.error(f"Error listing models: {e}")
        raise HTTPException(status_code=500, detail="Failed to list models")


@app.post("/api/models/pull")
async def pull_model(model_name: str):
    """Pull a new Ollama model."""
    try:
        success = await ollama_client.pull_model(model_name)
        if success:
            return {
                "success": True,
                "message": f"Successfully pulled model: {model_name}"
            }
        else:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to pull model: {model_name}"
            )
    except Exception as e:
        logger.error(f"Error pulling model: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Advanced query endpoint with more options
@app.post("/api/sync")
async def sync_data(full_sync: bool = True):
    """
    Sync data from MySQL source database to MongoDB.
    This preserves ALL fields from MySQL without any schema restrictions.

    Args:
        full_sync: Whether to perform full sync (True) or incremental (False)

    Returns:
        Sync results with statistics
    """
    try:
        logger.info("Starting data sync from MySQL to MongoDB...")
        results = await data_sync_service.sync_all_data()
        return results
    except Exception as e:
        logger.error(f"Data sync error: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Data sync failed: {str(e)}"
        )


@app.get("/api/debug/shop-orders")
async def debug_shop_orders():
    """
    Debug endpoint to check which shops have orders.

    Returns:
        List of shops with order counts
    """
    try:
        db = mongodb_client.database
        orders_collection = db['orders']

        # Aggregate to count orders per shop
        pipeline = [
            {"$group": {
                "_id": "$shop_id",
                "order_count": {"$sum": 1},
                "total_revenue": {"$sum": "$total"}
            }},
            {"$sort": {"order_count": -1}},
            {"$limit": 20}
        ]

        results = await orders_collection.aggregate(pipeline).to_list(length=20)

        return {
            "success": True,
            "message": "Shop order statistics",
            "shops_with_orders": results,
            "note": "Use one of these shop_ids in your queries"
        }
    except Exception as e:
        logger.error(f"Debug error: {e}")
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


@app.get("/api/shops")
async def list_shops():
    """
    List all available shops with their IDs.
    Use these shop_ids when making queries.

    Returns:
        List of shops with id, name, and owner information
    """
    try:
        db = mongodb_client.database
        shops_collection = db['shops']

        # Get first 50 shops
        shops = await shops_collection.find(
            {},
            {"id": 1, "name": 1, "owner_id": 1, "status": 1, "_id": 0}
        ).limit(50).to_list(length=50)

        return {
            "success": True,
            "total": len(shops),
            "shops": shops,
            "message": "Use the 'id' field as shop_id in your queries"
        }
    except Exception as e:
        logger.error(f"Error listing shops: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to list shops: {str(e)}"
        )


@app.get("/api/sync/stats")
async def get_sync_stats():
    """
    Get statistics about synced data including all field names.
    Useful to verify that ALL fields from MySQL are preserved.

    Returns:
        Statistics about each collection including field counts and names
    """
    try:
        stats = await data_sync_service.get_sync_stats()
        return stats
    except Exception as e:
        logger.error(f"Error getting sync stats: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get sync stats: {str(e)}"
        )


@app.get("/api/schema")
async def get_schema():
    """
    Get the current database schema.

    Returns:
        Database schema information
    """
    try:
        schema = schema_manager.get_schema()
        if not schema:
            # Try to load it if not already loaded
            await schema_manager.load_schema()
            schema = schema_manager.get_schema()

        if schema:
            return {
                "success": True,
                "schema": schema_manager.get_schema_summary(),
                "formatted": schema_manager.get_formatted_schema()
            }
        else:
            raise HTTPException(status_code=503, detail="Schema not available")
    except Exception as e:
        logger.error(f"Error getting schema: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/schema/refresh")
async def refresh_schema():
    """
    Manually refresh the database schema.

    Returns:
        Updated schema information
    """
    try:
        logger.info("Manually refreshing schema...")
        await schema_manager.refresh_schema()
        summary = schema_manager.get_schema_summary()

        return {
            "success": True,
            "message": "Schema refreshed successfully",
            "summary": summary
        }
    except Exception as e:
        logger.error(f"Schema refresh error: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to refresh schema: {str(e)}"
        )


@app.get("/api/schema/export")
async def export_schema():
    """
    Export the database schema as JSON.

    Returns:
        Complete schema in JSON format
    """
    try:
        schema = schema_manager.get_schema()
        if not schema:
            await schema_manager.load_schema()

        export = schema_manager.export_schema()
        return JSONResponse(
            content=json.loads(export),
            media_type="application/json"
        )
    except Exception as e:
        logger.error(f"Schema export error: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to export schema: {str(e)}"
        )


@app.post("/api/cache/clear")
async def clear_cache(shop_id: Optional[int] = None):
    """
    Clear the query cache.

    Args:
        shop_id: Optional shop ID to clear cache for specific shop only

    Returns:
        Cache clear status
    """
    from app.services.query_cache import query_cache

    try:
        if shop_id:
            count = query_cache.invalidate(shop_id)
            message = f"Cleared {count} cache entries for shop {shop_id}"
        else:
            count = query_cache.invalidate()
            message = f"Cleared all {count} cache entries"

        logger.info(message)
        return {
            "success": True,
            "message": message,
            "cleared": count
        }
    except Exception as e:
        logger.error(f"Cache clear error: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to clear cache: {str(e)}"
        )


@app.get("/api/cache/stats")
async def get_cache_stats():
    """Get cache statistics."""
    from app.services.query_cache import query_cache

    try:
        stats = query_cache.get_stats()
        return {
            "success": True,
            "stats": stats
        }
    except Exception as e:
        logger.error(f"Cache stats error: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get cache stats: {str(e)}"
        )


@app.post("/api/ask/optimized")
async def process_query_optimized(request: QueryRequest):
    """
    Process query with production optimizations:
    - Template matching for common queries
    - System prompt with cached schema
    - Single LLM call for pipeline + answer
    - Result caching
    - Smart schema context

    Args:
        request: Query request with question and shop_id

    Returns:
        Optimized query results with natural language answer
    """
    try:
        result = await optimized_processor.process(
            question=request.question,
            shop_id=request.shop_id or 1,
            use_cache=True
        )

        return result

    except Exception as e:
        logger.error(f"Optimized query processing error: {e}")
        raise HTTPException(
            status_code=500,
            detail=str(e) if settings.LOG_LEVEL == "DEBUG" else "Query processing failed"
        )


@app.post("/api/ask/ai")
async def process_query_ai(request: QueryRequest):
    """
    Process query with clean AI-driven approach:
    - No hardcoded templates
    - Strict JSON enforcement
    - Proper answer formatting with value replacement
    - No timeouts - LLM can take as long as needed

    Args:
        request: Query request with question and shop_id

    Returns:
        AI-generated query results with properly formatted answer
    """
    try:
        if not request.shop_id:
            raise HTTPException(
                status_code=400,
                detail="shop_id is required"
            )

        result = await ai_query_builder.build_and_execute(
            question=request.question,
            shop_id=request.shop_id
        )

        return result

    except Exception as e:
        logger.error(f"AI query processing error: {e}")
        raise HTTPException(
            status_code=500,
            detail=str(e) if settings.LOG_LEVEL == "DEBUG" else "Query processing failed"
        )


@app.get("/api/performance/stats")
async def get_performance_stats():
    """
    Get overall performance statistics.

    Returns:
        System performance metrics
    """
    return {
        "success": True,
        "stats": optimized_processor.get_performance_stats()
    }


@app.post("/api/ask/enhanced")
async def process_query_enhanced(request: QueryRequest):
    """
    Process query with enhanced dual-path architecture:
    - Preprocessing and intent detection
    - Deterministic KPI functions for common queries
    - LLM generation for open-ended queries
    - Schema with sample rows for better context
    - Enhanced safety validation
    - Improved NLP response formatting

    Args:
        request: Query request with question and shop_id

    Returns:
        Enhanced query results with optimized performance
    """
    try:
        result = await enhanced_processor.process(
            question=request.question,
            shop_id=request.shop_id,
            context=request.context
        )

        return result

    except Exception as e:
        logger.error(f"Enhanced query processing error: {e}")
        raise HTTPException(
            status_code=500,
            detail=str(e) if settings.LOG_LEVEL == "DEBUG" else "Query processing failed"
        )


@app.post("/api/query/advanced")
async def advanced_query(
    question: str,
    collection: Optional[str] = None,
    pipeline: Optional[str] = None,
    validate_only: bool = False
):
    """
    Advanced query endpoint for power users.

    Args:
        question: Natural language query or description
        collection: Optional collection to query
        pipeline: Optional raw MongoDB pipeline (JSON string)
        validate_only: Only validate without executing

    Returns:
        Query results or validation result
    """
    try:
        if pipeline:
            # Parse and validate custom pipeline
            import json
            from app.services.validator import pipeline_validator

            try:
                parsed_pipeline = json.loads(pipeline)
            except json.JSONDecodeError as e:
                raise HTTPException(status_code=400, detail=f"Invalid JSON: {e}")

            is_valid, error = pipeline_validator.validate_pipeline(parsed_pipeline)

            if not is_valid:
                raise HTTPException(status_code=400, detail=f"Invalid pipeline: {error}")

            if validate_only:
                return {
                    "success": True,
                    "valid": True,
                    "message": "Pipeline is valid"
                }

            # Execute custom pipeline
            collection = collection or "orders"
            results = await mongodb_client.execute_aggregation(
                collection_name=collection,
                pipeline=parsed_pipeline
            )

            return {
                "success": True,
                "question": question,
                "results": results,
                "collection": collection,
                "custom_pipeline": True
            }

        else:
            # Process as natural language query
            result = await query_processor.process_query(question)
            return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Advanced query error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=settings.API_RELOAD,
        log_level=settings.LOG_LEVEL.lower()
    )