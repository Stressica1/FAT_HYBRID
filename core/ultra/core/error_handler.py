#!/usr/bin/env python3
"""
Centralized Error Handler for FATDOG Trading System

Provides comprehensive error handling with:
- Full traceback logging with context
- Error severity classification
- Correlation IDs for async flow tracking
- Global exception handlers
- Structured error reporting

Author: FATDOG Institutional Trading System
"""

import asyncio
import logging
import sys
import traceback
import uuid
from datetime import datetime
from logging.handlers import TimedRotatingFileHandler
from enum import Enum
from functools import wraps
from typing import Any, Callable, Dict, Optional, Union, TypeVar
from pathlib import Path

# Import alerting system for critical errors (optional to avoid circular imports)
ALERTING_AVAILABLE = False
error_alerter = None

try:
    from .error_alerting import error_alerter as _error_alerter

    error_alerter = _error_alerter
    ALERTING_AVAILABLE = True
except ImportError:
    ALERTING_AVAILABLE = False

# Type variables for decorator typing
F = TypeVar("F", bound=Callable[..., Any])
AsyncF = TypeVar("AsyncF", bound=Callable[..., Any])


class ErrorSeverity(Enum):
    """Error severity levels"""

    CRITICAL = "CRITICAL"  # System halting errors
    ERROR = "ERROR"  # Alert + continue
    WARNING = "WARNING"  # Log only
    INFO = "INFO"  # Informational


class TradingError(Exception):
    """Base trading error with context"""

    def __init__(
        self,
        message: str,
        severity: ErrorSeverity = ErrorSeverity.ERROR,
        context: Optional[Dict[str, Any]] = None,
        correlation_id: Optional[str] = None,
    ):
        super().__init__(message)
        self.severity = severity
        self.context = context or {}
        self.correlation_id = correlation_id or str(uuid.uuid4())
        self.timestamp = datetime.utcnow()
        self.traceback_str = traceback.format_exc()


class ErrorHandler:
    """Centralized error handler with structured logging"""

    def __init__(self, log_file: str = "trading_errors.log"):
        self.log_file = Path(log_file)
        self.error_counts = {}
        self.critical_errors = []

        # Setup dedicated error logger
        self.logger = logging.getLogger("trading_error_handler")
        self.logger.setLevel(logging.DEBUG)

        # Avoid duplicate handlers
        if not self.logger.handlers:
            # File handler with detailed formatting
            file_handler = TimedRotatingFileHandler(
                self.log_file,
                when="H",
                interval=2,
                backupCount=36,
                encoding="utf-8",
                utc=True,
            )
            file_handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s.%(msecs)03d [%(levelname)s] %(name)s - %(funcName)s:%(lineno)d - %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S",
                )
            )
            self.logger.addHandler(file_handler)

            # Console handler for critical errors
            console_handler = logging.StreamHandler(sys.stderr)
            console_handler.setLevel(logging.ERROR)
            console_handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S"
                )
            )
            self.logger.addHandler(console_handler)

    def log_error(
        self,
        error: Exception,
        severity: ErrorSeverity = ErrorSeverity.ERROR,
        context: Optional[Dict[str, Any]] = None,
        correlation_id: Optional[str] = None,
    ):
        """Log error with full context and traceback"""

        # Generate correlation ID if not provided
        if not correlation_id:
            correlation_id = str(uuid.uuid4())

        # Format error details
        error_type = type(error).__name__
        error_msg = str(error)

        # Get full traceback
        if isinstance(error, TradingError):
            tb_str = error.traceback_str
        else:
            tb_str = traceback.format_exc()

        # Build context string
        context_str = ""
        if context:
            context_str = " | Context: " + ", ".join(
                [f"{k}={v}" for k, v in context.items()]
            )

        # Log based on severity
        log_msg = (
            f"[{correlation_id}] {error_type}: {error_msg}{context_str}\n"
            f"FULL TRACEBACK:\n{tb_str}"
        )

        if severity == ErrorSeverity.CRITICAL:
            self.logger.critical(log_msg)
            self.critical_errors.append(
                {
                    "timestamp": datetime.utcnow(),
                    "error": error_msg,
                    "traceback": tb_str,
                    "correlation_id": correlation_id,
                }
            )

            # Send real-time alerts for critical errors
            if ALERTING_AVAILABLE:
                try:
                    # Use asyncio to send alerts without blocking
                    loop = None
                    try:
                        loop = asyncio.get_running_loop()
                    except RuntimeError:
                        loop = asyncio.get_event_loop()

                    if loop:
                        loop.create_task(
                            error_alerter.send_critical_alert(
                                error, context or {}, correlation_id
                            )
                        )
                except Exception as alert_error:
                    self.logger.error(f"Failed to send critical alert: {alert_error}")

        elif severity == ErrorSeverity.ERROR:
            self.logger.error(log_msg)
        elif severity == ErrorSeverity.WARNING:
            self.logger.warning(log_msg)
        else:
            self.logger.info(log_msg)

        # Track error counts
        error_key = f"{error_type}:{error_msg}"
        self.error_counts[error_key] = self.error_counts.get(error_key, 0) + 1

        return correlation_id

    def handle_exception(self, exc_type, exc_value, exc_traceback):
        """Global exception handler for unhandled exceptions"""
        if issubclass(exc_type, KeyboardInterrupt):
            # Allow keyboard interrupts to propagate
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return

        # Log the unhandled exception
        error_msg = "".join(
            traceback.format_exception(exc_type, exc_value, exc_traceback)
        )
        self.logger.critical(f"UNHANDLED EXCEPTION:\n{error_msg}")

        # Also write to separate crash log
        crash_log = Path("trading_crashes.log")
        with open(crash_log, "a") as f:
            f.write(f"\n{'='*80}\n")
            f.write(f"CRASH AT: {datetime.utcnow()}\n")
            f.write(f"{'='*80}\n")
            f.write(error_msg)
            f.write("\n")


# Global error handler instance
error_handler = ErrorHandler()


def handle_errors(
    severity: ErrorSeverity = ErrorSeverity.ERROR,
    continue_on_error: bool = True,
    return_on_error: Any = None,
    log_args: bool = True,
):
    """Decorator for comprehensive error handling on functions"""

    def decorator(func: F) -> F:
        if asyncio.iscoroutinefunction(func):

            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                correlation_id = str(uuid.uuid4())
                start_time = datetime.utcnow()

                try:
                    # Log function entry with correlation ID
                    if log_args:
                        safe_args = [str(a)[:100] for a in args]  # Truncate long args
                        safe_kwargs = {k: str(v)[:100] for k, v in kwargs.items()}
                        error_handler.logger.debug(
                            f"[{correlation_id}] ENTER {func.__name__}({safe_args}, {safe_kwargs})"
                        )

                    # Execute function
                    result = await func(*args, **kwargs)

                    # Log successful completion
                    duration = (datetime.utcnow() - start_time).total_seconds()
                    error_handler.logger.debug(
                        f"[{correlation_id}] EXIT {func.__name__} SUCCESS ({duration:.3f}s)"
                    )
                    return result

                except Exception as e:
                    # Build error context
                    context = {
                        "function": func.__name__,
                        "module": func.__module__,
                        "duration": f"{(datetime.utcnow() - start_time).total_seconds():.3f}s",
                        "args_count": len(args),
                        "kwargs_count": len(kwargs),
                    }

                    if log_args and args:
                        context["first_arg"] = str(args[0])[:100] if args else "None"

                    # Log the error with full details
                    error_handler.log_error(e, severity, context, correlation_id)

                    # Handle based on severity and settings
                    if severity == ErrorSeverity.CRITICAL:
                        # Re-raise critical errors
                        raise
                    elif continue_on_error:
                        # Log and continue with default return
                        error_handler.logger.warning(
                            f"[{correlation_id}] {func.__name__} continuing after error"
                        )
                        return return_on_error
                    else:
                        # Re-raise non-critical errors if not continuing
                        raise

            return async_wrapper  # type: ignore
        else:

            @wraps(func)
            def sync_wrapper(*args, **kwargs):
                correlation_id = str(uuid.uuid4())
                start_time = datetime.utcnow()

                try:
                    if log_args:
                        safe_args = [str(a)[:100] for a in args]
                        safe_kwargs = {k: str(v)[:100] for k, v in kwargs.items()}
                        error_handler.logger.debug(
                            f"[{correlation_id}] ENTER {func.__name__}({safe_args}, {safe_kwargs})"
                        )

                    result = func(*args, **kwargs)

                    duration = (datetime.utcnow() - start_time).total_seconds()
                    error_handler.logger.debug(
                        f"[{correlation_id}] EXIT {func.__name__} SUCCESS ({duration:.3f}s)"
                    )
                    return result

                except Exception as e:
                    context = {
                        "function": func.__name__,
                        "module": func.__module__,
                        "duration": f"{(datetime.utcnow() - start_time).total_seconds():.3f}s",
                        "args_count": len(args),
                        "kwargs_count": len(kwargs),
                    }

                    if log_args and args:
                        context["first_arg"] = str(args[0])[:100] if args else "None"

                    error_handler.log_error(e, severity, context, correlation_id)

                    if severity == ErrorSeverity.CRITICAL:
                        raise
                    elif continue_on_error:
                        error_handler.logger.warning(
                            f"[{correlation_id}] {func.__name__} continuing after error"
                        )
                        return return_on_error
                    else:
                        raise

            return sync_wrapper  # type: ignore

    return decorator


def setup_global_exception_handlers():
    """Setup global handlers for unhandled exceptions"""
    sys.excepthook = error_handler.handle_exception

    # Handle asyncio exceptions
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

    asyncio.get_event_loop().set_exception_handler(handle_asyncio_exception)


# Convenience decorators
@handle_errors(severity=ErrorSeverity.ERROR, continue_on_error=True)
def safe_execute(func: Callable, *args, **kwargs):
    """Safely execute a function with error handling"""
    return func(*args, **kwargs)


@handle_errors(severity=ErrorSeverity.CRITICAL, continue_on_error=False)
def critical_execute(func: Callable, *args, **kwargs):
    """Execute function with critical error handling (halts on error)"""
    return func(*args, **kwargs)


# Export main components
__all__ = [
    "ErrorSeverity",
    "TradingError",
    "ErrorHandler",
    "error_handler",
    "handle_errors",
    "setup_global_exception_handlers",
    "safe_execute",
    "critical_execute",
]
