"""Core modules for database and application lifecycle."""

from app.core.database import mongodb_client, get_database

__all__ = ["mongodb_client", "get_database"]