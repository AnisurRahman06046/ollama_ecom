"""Configuration module for Ollama E-commerce Assistant."""

import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Load environment variables
env_path = Path(__file__).parent.parent / ".env"
load_dotenv(env_path)


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # MongoDB Settings
    MONGO_URI: str = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    DB_NAME: str = os.getenv("DB_NAME", "ecommerce_db")

    # MySQL Source Database Settings (for data sync)
    MYSQL_HOST: str = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_PORT: int = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER: str = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD: str = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DATABASE: str = os.getenv("MYSQL_DATABASE", "ecommerce")

    # Ollama Settings
    OLLAMA_HTTP_URL: str = os.getenv("OLLAMA_HTTP_URL", "http://localhost:11434/api/generate")
    OLLAMA_CHAT_URL: str = os.getenv("OLLAMA_CHAT_URL", "http://localhost:11434/api/chat")
    INTENT_MODEL: str = os.getenv("INTENT_MODEL", "mistral:7b-instruct")
    PIPELINE_MODEL: str = os.getenv("PIPELINE_MODEL", "mistral:7b-instruct")
    CODE_MODEL: str = os.getenv("CODE_MODEL", "mistral:7b-instruct")
    CONVERSATION_MODEL: str = os.getenv("CONVERSATION_MODEL", "mistral:7b-instruct")

    # API Settings
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", "8000"))
    API_RELOAD: bool = os.getenv("API_RELOAD", "true").lower() == "true"
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # Security Settings
    SECRET_KEY: str = os.getenv("SECRET_KEY", "change-this-in-production")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Query Processing Settings
    MAX_QUERY_TIMEOUT: int = int(os.getenv("MAX_QUERY_TIMEOUT", "30"))
    MAX_PIPELINE_STAGES: int = int(os.getenv("MAX_PIPELINE_STAGES", "20"))
    MAX_RESULT_LIMIT: int = int(os.getenv("MAX_RESULT_LIMIT", "1000"))
    DEFAULT_RESULT_LIMIT: int = int(os.getenv("DEFAULT_RESULT_LIMIT", "100"))

    # Cache Settings (Redis)
    REDIS_URL: Optional[str] = os.getenv("REDIS_URL", None)
    CACHE_TTL: int = int(os.getenv("CACHE_TTL", "3600"))  # 1 hour default

    # Feature Flags
    USE_CACHE: bool = os.getenv("USE_CACHE", "false").lower() == "true"
    USE_HYBRID_INTENT: bool = os.getenv("USE_HYBRID_INTENT", "false").lower() == "true"  # Disable for now
    USE_TEMPLATES_FIRST: bool = os.getenv("USE_TEMPLATES_FIRST", "true").lower() == "true"
    ENABLE_QUERY_LOGGING: bool = os.getenv("ENABLE_QUERY_LOGGING", "true").lower() == "true"

    class Config:
        case_sensitive = True
        env_file = ".env"


# Create global settings instance
settings = Settings()


# Collection names mapping (from your existing project)
COLLECTIONS = {
    "products": "product",      # Changed to match actual MongoDB collection name
    "customers": "customer",    # Changed to match actual MongoDB collection name
    "orders": "order",          # Changed to match actual MongoDB collection name
    "inventory": "inventory",
    "categories": "category",    # Changed to match actual MongoDB collection name
    "subscriptions": "subscriptions",
    "shops": "shop"             # Changed to match actual MongoDB collection name
}


# Forbidden MongoDB operations for security
FORBIDDEN_OPS = [
    "$out", "$merge", "drop", "delete", "update",
    "remove", "mapReduce", "$function", "createCollection",
    "renameCollection", "dropDatabase", "$currentOp", "killOp"
]