"""Centralized logging configuration."""

import logging
import sys
from pathlib import Path
from typing import Optional
from app.config import settings

# Create logs directory if it doesn't exist
log_dir = Path(__file__).parent.parent.parent / "logs"
log_dir.mkdir(exist_ok=True)


def setup_logger(
    name: str = "ollama_ecom",
    level: Optional[str] = None,
    log_file: Optional[str] = None
) -> logging.Logger:
    """
    Set up a logger with both file and console handlers.

    Args:
        name: Logger name
        level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Optional custom log file name

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)

    # Use provided level or fall back to settings
    log_level = getattr(logging, level or settings.LOG_LEVEL.upper())
    logger.setLevel(log_level)

    # Remove existing handlers to avoid duplicates
    logger.handlers.clear()

    # Create formatter
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # File handler
    if log_file:
        file_path = log_dir / log_file
    else:
        file_path = log_dir / "app.log"

    file_handler = logging.FileHandler(file_path)
    file_handler.setLevel(log_level)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


# Create default logger instance
logger = setup_logger()

# Specialized loggers
query_logger = setup_logger("ollama_ecom.queries", log_file="queries.log") if settings.ENABLE_QUERY_LOGGING else None
security_logger = setup_logger("ollama_ecom.security", log_file="security.log")
performance_logger = setup_logger("ollama_ecom.performance", log_file="performance.log")