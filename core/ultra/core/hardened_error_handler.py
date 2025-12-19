#!/usr/bin/env python3
"""
FATDOG TRADING SYSTEM - HARDENED ERROR HANDLER
===============================================
Implements frustration prevention rules with maximum verbosity.
Prevents silent failures and provides comprehensive error context.
"""

import logging
import traceback
import asyncio
import functools
import time
import json
from datetime import datetime
from typing import Any, Callable, Optional, Dict, List
from dataclasses import dataclass, asdict
from pathlib import Path

logger = logging.getLogger(__name__)

@dataclass
class ErrorContext:
    """Comprehensive error context for debugging"""
    timestamp: str
    function_name: str
    module_name: str
    line_number: int
    error_type: str
    error_message: str
    full_traceback: str
    arguments: Dict[str, Any]
    environment_vars: Dict[str, str]
    system_state: Dict[str, Any]

class HardenedErrorHandler:
    """
    Hardened error handler that prevents silent failures.
    Implements all frustration prevention rules.
    """

    def __init__(self, log_errors: bool = True, max_retries: int = 3):
        self.log_errors = log_errors
        self.max_retries = max_retries
        self.error_history: List[ErrorContext] = []
        self.max_history = 100

    def validate_result(self, result: Any, operation: str = "operation") -> Any:
        """
        RULE 1.1: NEVER SILENTLY ACCEPT EMPTY/NULL RESULTS
        """
        if result is None:
            error_msg = f"SILENT_FAILURE: {operation} returned None"
            self._log_critical_error(error_msg, {
                "operation": operation,
                "result_type": type(result).__name__,
                "result_value": str(result)
            })
            raise ValueError(f"{operation} returned None - check logs for details")

        if isinstance(result, (list, dict, str)) and len(result) == 0:
            error_msg = f"SILENT_FAILURE: {operation} returned empty {type(result).__name__}"
            self._log_critical_error(error_msg, {
                "operation": operation,
                "result_type": type(result).__name__,
                "result_length": len(result)
            })
            raise ValueError(f"{operation} returned empty {type(result).__name__} - check logs for details")

        # Log successful validation
        logger.debug(f"✅ Result validation passed for {operation}: {type(result).__name__}")
        return result

    async def with_retry(self, func: Callable, *args, operation: str = "operation",
                        base_delay: float = 0.5, max_delay: float = 60.0, **kwargs) -> Any:
        """
        RULE 2.1: RETRY WITH EXPONENTIAL BACKOFF (MANDATORY)
        """
        last_error = None

        for attempt in range(self.max_retries):
            try:
                logger.debug(f"Attempting {operation} (attempt {attempt + 1}/{self.max_retries})")
                result = await func(*args, **kwargs) if asyncio.iscoroutinefunction(func) else func(*args, **kwargs)

                # Validate the result
                validated_result = self.validate_result(result, operation)

                if attempt > 0:
                    logger.info(f"✅ {operation} succeeded on attempt {attempt + 1}")

                return validated_result

            except Exception as e:
                last_error = e
                error_context = self._capture_error_context(e, operation, attempt + 1)
                self.error_history.append(error_context)

                if attempt < self.max_retries - 1:
                    # Calculate exponential backoff delay
                    delay = min(base_delay * (2 ** attempt), max_delay)

                    logger.warning(f"⚠️ {operation} failed (attempt {attempt + 1}/{self.max_retries}): {e}")
                    logger.warning(f"   Retrying in {delay:.2f} seconds...")
                    logger.warning(f"   Error context: {error_context.error_type}:{error_context.error_message}")

                    await asyncio.sleep(delay)
                else:
                    logger.error(f"❌ {operation} failed after {self.max_retries} attempts")

        # All retries exhausted
        self._log_critical_error(f"RETRY_EXHAUSTED: {operation} failed after {self.max_retries} attempts", {
            "last_error": str(last_error),
            "total_attempts": self.max_retries,
            "operation": operation
        })

        raise last_error

    async def with_timeout(self, coro, timeout_s: int = 30, operation: str = "operation") -> Any:
        """
        RULE 2.4: TIMEOUT EVERYTHING
        """
        try:
            logger.debug(f"Starting {operation} with {timeout_s}s timeout")
            result = await asyncio.wait_for(coro, timeout=timeout_s)

            # Validate the result
            validated_result = self.validate_result(result, operation)

            logger.debug(f"✅ {operation} completed successfully within timeout")
            return validated_result

        except asyncio.TimeoutError:
            error_msg = f"TIMEOUT: {operation} exceeded {timeout_s}s timeout"
            self._log_critical_error(error_msg, {
                "operation": operation,
                "timeout_seconds": timeout_s,
                "error_type": "TimeoutError"
            })
            raise TimeoutError(f"{operation} timed out after {timeout_s} seconds")

    def validate_environment(self, required_vars: List[str]) -> None:
        """
        RULE: Check ALL required env vars BEFORE any operation
        """
        import os
        from ..utils.env_loader import EnvLoader

        missing_vars = []
        invalid_vars = []

        for var in required_vars:
            value = EnvLoader.get(var)
            if not value:
                missing_vars.append(var)
            elif var in ["BITGET_API_KEY", "BITGET_SECRET"] and len(value.strip()) < 20:
                invalid_vars.append(var)

        if missing_vars or invalid_vars:
            error_msg = "MISSING_CONFIG: Environment variables validation failed"
            error_details = {
                "missing_variables": missing_vars,
                "invalid_variables": invalid_vars,
                "required_variables": required_vars
            }

            self._log_critical_error(error_msg, error_details)

            raise ValueError(f"Missing environment variables: {missing_vars + invalid_vars}")

        logger.info(f"✅ Environment validation passed for {len(required_vars)} variables")

    def _capture_error_context(self, error: Exception, operation: str, attempt: int) -> ErrorContext:
        """Capture comprehensive error context"""
        import os
        import sys

        # Get traceback info
        tb = traceback.extract_tb(error.__traceback__)
        last_frame = tb[-1] if tb else None

        # Get system state
        try:
            import psutil
            system_state = {
                "cpu_percent": psutil.cpu_percent(),
                "memory_percent": psutil.virtual_memory().percent,
                "disk_usage": psutil.disk_usage('/').percent
            }
        except ImportError:
            system_state = {"psutil_not_available": True}

        # Get relevant environment variables (hide secrets)
        env_vars = {}
        sensitive_vars = ["API_KEY", "SECRET", "PASSWORD", "TOKEN"]
        for key, value in os.environ.items():
            if not any(sensitive in key.upper() for sensitive in sensitive_vars):
                env_vars[key] = value

        return ErrorContext(
            timestamp=datetime.now().isoformat(),
            function_name=last_frame.name if last_frame else "unknown",
            module_name=last_frame.filename if last_frame else "unknown",
            line_number=last_frame.lineno if last_frame else 0,
            error_type=type(error).__name__,
            error_message=str(error),
            full_traceback=traceback.format_exc(),
            arguments={"operation": operation, "attempt": attempt},
            environment_vars=env_vars,
            system_state=system_state
        )

    def _log_critical_error(self, message: str, details: Dict[str, Any]) -> None:
        """Log error with maximum verbosity"""
        logger.error("=" * 80)
        logger.error(f"🚨 CRITICAL ERROR: {message}")
        logger.error("=" * 80)

        # Log all details
        for key, value in details.items():
            if isinstance(value, dict):
                logger.error(f"   {key}:")
                for sub_key, sub_value in value.items():
                    logger.error(f"     {sub_key}: {sub_value}")
            else:
                logger.error(f"   {key}: {value}")

        logger.error("=" * 80)
        logger.error("Full traceback and context saved to error history")
        logger.error("=" * 80)

    def get_error_summary(self) -> Dict[str, Any]:
        """Get summary of recent errors"""
        recent_errors = self.error_history[-10:]  # Last 10 errors

        error_counts = {}
        for error in recent_errors:
            error_type = error.error_type
            error_counts[error_type] = error_counts.get(error_type, 0) + 1

        return {
            "total_errors": len(self.error_history),
            "recent_errors": len(recent_errors),
            "error_types": error_counts,
            "last_error": asdict(recent_errors[-1]) if recent_errors else None
        }

# Global hardened error handler
hardened_handler = HardenedErrorHandler()

def get_hardened_handler() -> HardenedErrorHandler:
    """Get the global hardened error handler"""
    return hardened_handler

# Decorators for easy use
def retry_on_failure(max_retries: int = 3, base_delay: float = 0.5):
    """Decorator to add retry logic to any function"""
    def decorator(func):
        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            return await hardened_handler.with_retry(
                func, *args,
                operation=f"{func.__module__}.{func.__name__}",
                base_delay=base_delay,
                max_retries=max_retries,
                **kwargs
            )

        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            for attempt in range(max_retries):
                try:
                    result = func(*args, **kwargs)
                    return hardened_handler.validate_result(
                        result, f"{func.__module__}.{func.__name__}"
                    )
                except Exception as e:
                    if attempt == max_retries - 1:
                        raise
                    delay = base_delay * (2 ** attempt)
                    time.sleep(delay)

        return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper
    return decorator

def timeout_operation(timeout_seconds: int = 30):
    """Decorator to add timeout to async functions"""
    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            coro = func(*args, **kwargs)
            return await hardened_handler.with_timeout(
                coro, timeout_seconds, f"{func.__module__}.{func.__name__}"
            )
        return wrapper
    return decorator

def validate_result(operation: str = "operation"):
    """Decorator to validate function results"""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            result = func(*args, **kwargs)
            return hardened_handler.validate_result(result, operation)
        return wrapper
    return decorator

if __name__ == "__main__":
    # Test the hardened error handler
    import sys

    print("Testing Hardened Error Handler")
    print("=" * 40)

    # Test 1: Validate good result
    try:
        result = hardened_handler.validate_result([1, 2, 3], "test_operation")
        print(f"✅ Good result validation passed: {result}")
    except Exception as e:
        print(f"❌ Good result validation failed: {e}")

    # Test 2: Validate None result
    try:
        hardened_handler.validate_result(None, "test_none")
        print("❌ None validation should have failed")
    except Exception as e:
        print(f"✅ None validation correctly failed: {e}")

    # Test 3: Validate empty result
    try:
        hardened_handler.validate_result([], "test_empty")
        print("❌ Empty validation should have failed")
    except Exception as e:
        print(f"✅ Empty validation correctly failed: {e}")

    # Test 4: Environment validation
    try:
        hardened_handler.validate_environment(["PATH", "HOME"])
        print("✅ Environment validation passed")
    except Exception as e:
        print(f"❌ Environment validation failed: {e}")

    print("\nError Summary:")
    summary = hardened_handler.get_error_summary()
    print(json.dumps(summary, indent=2))
