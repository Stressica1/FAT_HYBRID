"""
Logging utilities for multi-account trading system.
Clean rewrite - no corruption.
"""

import os
import time
import logging
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Callable, Optional
from functools import wraps
from datetime import datetime

# Import trading error handling
from ultra.core.trading_errors import (
    CredentialError,
    OrderExecutionError,
    MarketDataError,
    PositionError,
    ConfigurationError,
    ValidationError,
    ConnectionError,
    handle_error,
    trading_safe,
)

# ============================================================================
# VERBOSE DEBUG CONFIGURATION
# ============================================================================
VERBOSE_DEBUG = os.getenv("FATDOG_VERBOSE", "0") == "1"
LOG_LEVEL = os.getenv("FATDOG_LOG_LEVEL", "DEBUG" if VERBOSE_DEBUG else "INFO")

# ============================================================================
# GLOBAL LOGGER SETUP
# ============================================================================
logger = logging.getLogger("fatdog")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    )
    logger.addHandler(handler)
    logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))


class SafeRotatingFileHandler(RotatingFileHandler):
    def doRollover(self):
        try:
            super().doRollover()
        except PermissionError:
            return
        except OSError:
            return


_pid = None
try:
    import os as _os

    _pid = _os.getpid()
except Exception:
    _pid = None

_debug_log_name = f"fatdog_debug_{_pid}.log" if _pid else "fatdog_debug.log"
debug_log_path = Path(__file__).resolve().parents[4] / "logs" / _debug_log_name
try:
    debug_log_path.parent.mkdir(parents=True, exist_ok=True)
except Exception:
    pass

_has_debug_file_handler = any(
    isinstance(h, RotatingFileHandler)
    and getattr(h, "baseFilename", "") == str(debug_log_path)
    for h in logger.handlers
)
if not _has_debug_file_handler:
    try:
        file_handler = SafeRotatingFileHandler(
            str(debug_log_path),
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
            delay=True,
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(
            logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        logger.addHandler(file_handler)
    except Exception:
        pass


def install_global_exception_logger() -> None:
    """Install global exception hook to guarantee full traceback is written to the debug log."""

    def _excepthook(exc_type, exc, tb):
        try:
            logger.critical(
                "UNCAUGHT EXCEPTION",
                exc_info=(exc_type, exc, tb),
            )
        except Exception:
            pass

    try:
        import sys

        sys.excepthook = _excepthook
    except Exception:
        pass


install_global_exception_logger()

# ============================================================================
# DEBUG SUITE INITIALIZATION
# ============================================================================
try:
    from src.ultra.utils.lightweight_debug_suite import DebugSuite

    debug = DebugSuite(
        log_file="fatdog_verbose.log" if VERBOSE_DEBUG else None,
        log_level=LOG_LEVEL,
        enable_console=True,
        enable_file=VERBOSE_DEBUG,
    )
    debug.start_logging()
except (ImportError, AttributeError, ConnectionError) as e:
    logger.warning(f"⚠️ Debug suite initialization failed: {e}")
    debug = logger  # Fallback to standard logger

# ============================================================================
# FORMATTER INITIALIZATION
# ============================================================================
try:
    from src.ultra.utils.terminal_formatter import get_formatter

    formatter = get_formatter()
except (ImportError, AttributeError, ConnectionError) as e:
    logger.warning(f"⚠️ Terminal formatter initialization failed: {e}")
    formatter = None


# ============================================================================
# SAFE LOGGING FUNCTIONS
# ============================================================================
def _log(level: str, msg: str, exc_info: bool = False):
    """Safe logging that works even if debug is None."""
    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]

    if debug is not None:
        log_fn = getattr(debug, level, None)
        if log_fn:
            if exc_info and level == "error":
                log_fn(msg, exc_info=True)
            else:
                log_fn(msg)
        else:
            logger.info(f"[{timestamp}] [{level.upper()}] {msg}")
    else:
        logger.info(f"[{timestamp}] [{level.upper()}] {msg}")


def _log_verbose(msg: str, category: str = "TRACE"):
    """Log verbose debug message (only when FATDOG_VERBOSE=1)."""
    if not VERBOSE_DEBUG:
        return
    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    _log("debug", f"[{category}] {msg}")


def _log_call(
    func_name: str, args: tuple = (), kwargs: dict = None, result: Any = None
):
    """Log function call with arguments and result."""
    if not VERBOSE_DEBUG:
        return

    kwargs = kwargs or {}

    def truncate(val, max_len=100):
        s = str(val)
        return s[:max_len] + "..." if len(s) > max_len else s

    args_str = ", ".join(truncate(a) for a in args)
    kwargs_str = ", ".join(f"{k}={truncate(v)}" for k, v in kwargs.items())
    all_args = ", ".join(filter(None, [args_str, kwargs_str]))

    if result is not None:
        _log("debug", f"[CALL] {func_name}({all_args}) -> {truncate(result)}")
    else:
        _log("debug", f"[CALL] {func_name}({all_args})")


def _log_error_verbose(msg: str, exc: Exception = None):
    """Log error with full stack trace in verbose mode."""
    _log("error", msg)
    if exc:
        try:
            logger.error("[STACK TRACE]", exc_info=True)
        except Exception:
            try:
                _log("error", f"[STACK TRACE]\n{traceback.format_exc()}")
            except Exception:
                pass


def _fmt(method: str, *args, **kwargs):
    """Safe formatter call that works even if formatter is None."""
    if formatter is not None:
        fn = getattr(formatter, method, None)
        if fn:
            return fn(*args, **kwargs)
    if args:
        logger.info(f"  {args[0]}")


# ============================================================================
# DECORATORS
# ============================================================================
def verbose_trace(func: Callable) -> Callable:
    """Decorator to trace function calls with full details."""

    @wraps(func)
    async def async_wrapper(*args, **kwargs):
        if not VERBOSE_DEBUG:
            return await func(*args, **kwargs)

        func_name = func.__qualname__
        start_time = time.perf_counter()
        _log_call(func_name, args[1:] if args else (), kwargs)

        try:
            result = await func(*args, **kwargs)
            elapsed = (time.perf_counter() - start_time) * 1000
            _log("debug", f"[EXIT] {func_name} completed in {elapsed:.2f}ms")
            return result
        except Exception as e:
            elapsed = (time.perf_counter() - start_time) * 1000
            _log("error", f"[FAIL] {func_name} failed after {elapsed:.2f}ms: {e}")
            raise

    @wraps(func)
    def sync_wrapper(*args, **kwargs):
        if not VERBOSE_DEBUG:
            return func(*args, **kwargs)

        func_name = func.__qualname__
        start_time = time.perf_counter()
        _log_call(func_name, args[1:] if args else (), kwargs)

        try:
            result = func(*args, **kwargs)
            elapsed = (time.perf_counter() - start_time) * 1000
            _log("debug", f"[EXIT] {func_name} completed in {elapsed:.2f}ms")
            return result
        except Exception as e:
            elapsed = (time.perf_counter() - start_time) * 1000
            _log("error", f"[FAIL] {func_name} failed after {elapsed:.2f}ms: {e}")
            raise

    import asyncio

    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    return sync_wrapper


def log_api_call(func: Callable) -> Callable:
    """Decorator to log API calls with timing and details."""

    @wraps(func)
    async def async_wrapper(*args, **kwargs):
        if not VERBOSE_DEBUG:
            return await func(*args, **kwargs)

        func_name = func.__qualname__
        start_time = time.perf_counter()
        _log_verbose(f"API CALL: {func_name}", "API")

        try:
            result = await func(*args, **kwargs)
            elapsed = (time.perf_counter() - start_time) * 1000
            _log_verbose(f"API SUCCESS: {func_name} in {elapsed:.2f}ms", "API")
            return result
        except Exception as e:
            elapsed = (time.perf_counter() - start_time) * 1000
            _log_error_verbose(f"API FAILED: {func_name} after {elapsed:.2f}ms", e)
            raise

    @wraps(func)
    def sync_wrapper(*args, **kwargs):
        if not VERBOSE_DEBUG:
            return func(*args, **kwargs)

        func_name = func.__qualname__
        start_time = time.perf_counter()
        _log_verbose(f"API CALL: {func_name}", "API")

        try:
            result = func(*args, **kwargs)
            elapsed = (time.perf_counter() - start_time) * 1000
            _log_verbose(f"API SUCCESS: {func_name} in {elapsed:.2f}ms", "API")
            return result
        except Exception as e:
            elapsed = (time.perf_counter() - start_time) * 1000
            _log_error_verbose(f"API FAILED: {func_name} after {elapsed:.2f}ms", e)
            raise

    import asyncio

    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    return sync_wrapper


# ============================================================================
# DEBUG STATE TRACKING
# ============================================================================
class DebugState:
    """Track debug state for the trading system."""

    def __init__(self):
        self.call_count = 0
        self.error_count = 0
        self.api_calls = 0
        self.start_time = time.time()
        self.last_activity = time.time()
        self.function_timings = {}

    def record_call(self, func_name: str, elapsed_ms: float):
        """Record a function call timing."""
        self.call_count += 1
        self.last_activity = time.time()

        if func_name not in self.function_timings:
            self.function_timings[func_name] = {"count": 0, "total_ms": 0, "max_ms": 0}

        self.function_timings[func_name]["count"] += 1
        self.function_timings[func_name]["total_ms"] += elapsed_ms
        self.function_timings[func_name]["max_ms"] = max(
            self.function_timings[func_name]["max_ms"], elapsed_ms
        )

    def record_error(self):
        """Record an error."""
        self.error_count += 1

    def record_api_call(self):
        """Record an API call."""
        self.api_calls += 1

    def get_summary(self) -> dict:
        """Get debug summary."""
        uptime = time.time() - self.start_time
        return {
            "uptime_seconds": uptime,
            "total_calls": self.call_count,
            "total_errors": self.error_count,
            "total_api_calls": self.api_calls,
            "calls_per_minute": self.call_count / (uptime / 60) if uptime > 0 else 0,
            "slowest_functions": sorted(
                self.function_timings.items(),
                key=lambda x: x[1]["max_ms"],
                reverse=True,
            )[:10],
        }


# Global debug state
debug_state = DebugState()


def get_debug_summary() -> dict:
    """Get current debug summary."""
    return debug_state.get_summary()


def setup_account_logging(account_name: str, log_level: str = None):
    """Setup logging for a specific account."""
    account_logger = logging.getLogger(f"fatdog.{account_name}")

    if not account_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                f"%(asctime)s - [{account_name}] - %(levelname)s - %(message)s"
            )
        )
        account_logger.addHandler(handler)
        account_logger.setLevel(getattr(logging, log_level or LOG_LEVEL, logging.INFO))

    return account_logger


# ============================================================================
# STARTUP BANNER
# ============================================================================
if VERBOSE_DEBUG:
    logger.info("\n" + "=" * 60)
    logger.debug("FATDOG VERBOSE DEBUG MODE ENABLED")
    logger.info("=" * 60)
    logger.info(f"  Log Level: {LOG_LEVEL}")
    logger.info(f"  Log File: fatdog_verbose.log")
    logger.info(f"  Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60 + "\n")
