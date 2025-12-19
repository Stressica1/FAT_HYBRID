#!/usr/bin/env python3
"""
Global Error Handler Initialization

Initializes error handling for the entire FATDOG trading system.
Must be imported early in the application startup.

Author: FATDOG Institutional Trading System
"""

import sys
import asyncio
import logging
from pathlib import Path

from .error_handler import error_handler, setup_global_exception_handlers, ErrorSeverity


def setup_asyncio_handler():
    """Setup asyncio exception handler when loop is available"""
    try:
        loop = asyncio.get_running_loop()

        def handle_asyncio_exception(loop, context):
            msg = context.get("message", "Unhandled asyncio exception")
            exception = context.get("exception")

            if exception:
                error_handler.log_error(
                    exception,
                    ErrorSeverity.CRITICAL,
                    {"asyncio_context": msg, "loop": str(loop)},
                )
            else:
                error_handler.logger.critical(f"Asyncio error: {msg}")

        loop.set_exception_handler(handle_asyncio_exception)
        return True
    except RuntimeError:
        # No loop running yet, will be set later
        return False


def initialize_error_handling():
    """Initialize comprehensive error handling for the trading system"""

    # Setup global exception handlers
    setup_global_exception_handlers()

    # Try to setup asyncio handler
    if not setup_asyncio_handler():
        # Schedule for later when loop starts
        asyncio.get_event_loop().call_soon(setup_asyncio_handler)

    # Configure root logger to capture all unhandled logs
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        # Prevent duplicate handlers
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s - %(message)s", datefmt="%H:%M:%S"
            )
        )
        root_logger.addHandler(handler)
        root_logger.setLevel(logging.INFO)

    # Log initialization
    error_handler.logger.info(" Global error handling initialized")
    error_handler.logger.info(
        f" Error log file: {Path('trading_errors.log').absolute()}"
    )
    error_handler.logger.info(
        f" Crash log file: {Path('trading_crashes.log').absolute()}"
    )

    return True


# Auto-initialize when imported
initialize_error_handling()

# Export for explicit initialization if needed
__all__ = ["initialize_error_handling", "error_handler"]
