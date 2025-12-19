"""
FATDOG Trading System - Clean Logging Configuration
Reduces verbosity while maintaining visibility of critical errors
"""

import logging
import sys
from datetime import datetime
from typing import Optional


class CleanFormatter(logging.Formatter):
    """Clean, concise log formatter without excessive debug information"""

    LEVEL_ICONS = {
        "DEBUG": "🔍",
        "INFO": "ℹ️",
        "WARNING": "⚠️",
        "ERROR": "❌",
        "CRITICAL": "🚨",
    }

    # Skip these repetitive debug messages
    SKIP_PATTERNS = [
        "ENTER _",
        "EXIT _",
        "memory_mb:",
        "parameters:",
        "Function entry",
        "Function exit",
        "DEBUG MODE ENABLED",
        "Tracing system initialized",
        "Loaded",
        "Imported",
    ]

    def format(self, record: logging.LogRecord) -> str:
        # Get the message
        msg = record.getMessage()

        # Skip verbose debug patterns
        if record.levelname == "DEBUG":
            for pattern in self.SKIP_PATTERNS:
                if pattern in msg:
                    return ""  # Return empty string to skip

        # Clean up duplicate icons
        icon = self.LEVEL_ICONS.get(record.levelname, "•")
        for existing_icon in self.LEVEL_ICONS.values():
            if msg.startswith(existing_icon):
                msg = msg[len(existing_icon) :].strip()
                break

        # Format timestamp
        timestamp = datetime.now().strftime("%H:%M:%S")

        # Truncate very long messages
        if len(msg) > 200:
            msg = msg[:197] + "..."

        return f"{timestamp} │ {icon} {msg}"


def setup_clean_logging(level: str = "INFO", show_debug: bool = False):
    """
    Setup clean logging with minimal verbosity

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR)
        show_debug: If False, suppresses all DEBUG messages regardless of level
    """

    # Convert string level to logging constant
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    # If debug is disabled, set minimum to INFO
    if not show_debug and numeric_level < logging.INFO:
        numeric_level = logging.INFO

    # Create handler
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(CleanFormatter())

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.handlers.clear()  # Remove existing handlers
    root_logger.addHandler(handler)
    root_logger.setLevel(numeric_level)

    # Suppress overly verbose third-party loggers
    verbose_loggers = [
        "ccxt",
        "ccxtpro",
        "websockets",
        "aiohttp",
        "urllib3",
        "asyncio",
    ]

    for logger_name in verbose_loggers:
        logging.getLogger(logger_name).setLevel(logging.WARNING)

    # Keep our own loggers at configured level
    fatdog_loggers = [
        "ultra",
        "src.ultra",
        "FATDOG",
    ]

    for logger_name in fatdog_loggers:
        logging.getLogger(logger_name).setLevel(numeric_level)


def get_logger(name: str) -> logging.Logger:
    """Get a logger with clean formatting"""
    return logging.getLogger(name)


# Context manager for temporary debug mode
class DebugContext:
    """Context manager to temporarily enable debug logging"""

    def __init__(self, logger_name: str = None):
        self.logger_name = logger_name or "ultra"
        self.original_level = None

    def __enter__(self):
        logger = logging.getLogger(self.logger_name)
        self.original_level = logger.level
        logger.setLevel(logging.DEBUG)
        return logger

    def __exit__(self, exc_type, exc_val, exc_tb):
        logger = logging.getLogger(self.logger_name)
        logger.setLevel(self.original_level)


# Convenience function for debug sections
def debug_section(name: str):
    """Decorator to log debug info for a specific function section"""

    def decorator(func):
        def wrapper(*args, **kwargs):
            with DebugContext():
                logger = get_logger(func.__module__)
                logger.debug(f"=== DEBUG SECTION: {name} ===")
                result = func(*args, **kwargs)
                logger.debug(f"=== END SECTION: {name} ===")
            return result

        return wrapper

    return decorator


# Export main functions
__all__ = [
    "setup_clean_logging",
    "get_logger",
    "DebugContext",
    "debug_section",
    "CleanFormatter",
]
