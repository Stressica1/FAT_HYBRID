"""
FATDOG Trading System - Comprehensive Error Handling
CRITICAL: No silent failures allowed in real money trading
"""

import logging
import traceback
import sys
from datetime import datetime
from typing import Optional, Dict, Any
from enum import Enum

logger = logging.getLogger(__name__)


class ErrorSeverity(Enum):
    CRITICAL = "CRITICAL"  # System-breaking, real money loss risk
    HIGH = "HIGH"  # Feature-breaking, trading impact
    MEDIUM = "MEDIUM"  # Degraded function
    LOW = "LOW"  # Edge cases, minor issues


class TradingError(Exception):
    """Base class for all trading system errors"""

    def __init__(
        self,
        message: str,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
        context: Optional[Dict[str, Any]] = None,
        symbol: Optional[str] = None,
    ):
        super().__init__(message)
        self.message = message
        self.severity = severity
        self.context = context or {}
        self.symbol = symbol
        self.timestamp = datetime.utcnow()

        # CRITICAL: Log ALL errors immediately
        self._log_error()

        # CRITICAL: Report critical errors immediately
        if severity == ErrorSeverity.CRITICAL:
            self._report_critical()

    def _log_error(self):
        """Log error with full context"""
        log_msg = f"[{self.severity.value}] {self.message}"
        if self.symbol:
            log_msg += f" | Symbol: {self.symbol}"
        if self.context:
            log_msg += f" | Context: {self.context}"

        if self.severity == ErrorSeverity.CRITICAL:
            logger.critical(log_msg)
        elif self.severity == ErrorSeverity.HIGH:
            logger.error(log_msg)
        elif self.severity == ErrorSeverity.MEDIUM:
            logger.warning(log_msg)
        else:
            logger.info(log_msg)

    def _report_critical(self):
        """Report critical errors with full traceback"""
        error_report = {
            "timestamp": self.timestamp.isoformat(),
            "severity": self.severity.value,
            "message": self.message,
            "symbol": self.symbol,
            "context": self.context,
            "traceback": traceback.format_exc(),
        }

        # Log to separate critical errors file
        critical_logger = logging.getLogger("FATDOG_CRITICAL")
        critical_logger.critical(f"CRITICAL ERROR: {error_report}")

        # CRITICAL: Send external alerts immediately
        self._send_alerts(error_report)

    def _send_alerts(self, error_report: str):
        """Send critical error alerts to external systems"""
        import os
        import requests
        import json

        try:
            # Telegram alert if configured
            telegram_token = os.getenv("TELEGRAM_BOT_TOKEN")
            telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID")
            if telegram_token and telegram_chat_id:
                telegram_url = (
                    f"https://api.telegram.org/bot{telegram_token}/sendMessage"
                )
                telegram_msg = {
                    "chat_id": telegram_chat_id,
                    "text": f"🚨 FATDOG CRITICAL ERROR 🚨\n\n{error_report}",
                    "parse_mode": "HTML",
                }
                requests.post(telegram_url, json=telegram_msg, timeout=10)

        except Exception as e:
            # Log alert failures but don't crash
            logger.error(f"Failed to send Telegram alert: {e}")

        try:
            # Discord webhook alert if configured
            discord_webhook = os.getenv("DISCORD_WEBHOOK_URL")
            if discord_webhook:
                discord_msg = {
                    "content": f"🚨 **FATDOG CRITICAL ERROR** 🚨\n\n```\n{error_report}\n```"
                }
                requests.post(discord_webhook, json=discord_msg, timeout=10)

        except Exception as e:
            logger.error(f"Failed to send Discord alert: {e}")


class CredentialError(TradingError):
    """Credential and authentication errors"""

    def __init__(self, message: str, context: Optional[Dict[str, Any]] = None):
        super().__init__(message, ErrorSeverity.CRITICAL, context)


class OrderExecutionError(TradingError):
    """Order execution failures"""

    def __init__(
        self,
        message: str,
        symbol: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message, ErrorSeverity.CRITICAL, context, symbol)


class MarketDataError(TradingError):
    """Market data issues"""

    def __init__(
        self,
        message: str,
        symbol: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message, ErrorSeverity.HIGH, context, symbol)


class PositionError(TradingError):
    """Position management errors"""

    def __init__(
        self, message: str, symbol: str, context: Optional[Dict[str, Any]] = None
    ):
        super().__init__(message, ErrorSeverity.HIGH, context, symbol)


class ConfigurationError(TradingError):
    """Configuration and setup errors"""

    def __init__(self, message: str, context: Optional[Dict[str, Any]] = None):
        super().__init__(message, ErrorSeverity.HIGH, context)


class ValidationError(TradingError):
    """Data validation failures"""

    def __init__(
        self,
        message: str,
        symbol: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message, ErrorSeverity.MEDIUM, context, symbol)


class BitgetAPIError(TradingError):
    """Bitget API specific errors"""

    def __init__(
        self,
        message: str,
        error_code: Optional[str] = None,
        symbol: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ):
        if error_code:
            message = f"[{error_code}] {message}"
        super().__init__(message, ErrorSeverity.HIGH, context, symbol)


class ConnectionError(TradingError):
    """WebSocket and API connection issues"""

    def __init__(self, message: str, context: Optional[Dict[str, Any]] = None):
        super().__init__(message, ErrorSeverity.MEDIUM, context)


class ResourceLeakError(TradingError):
    """Resource cleanup failures"""

    def __init__(self, message: str, context: Optional[Dict[str, Any]] = None):
        super().__init__(message, ErrorSeverity.LOW, context)


def handle_error(func):
    """
    Decorator to catch and convert exceptions to TradingErrors
    CRITICAL: No exception should escape without proper handling
    """

    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except TradingError:
            # Re-raise TradingErrors as-is
            raise
        except (KeyError, FileNotFoundError) as e:
            raise ConfigurationError(
                f"Configuration error in {func.__name__}: {str(e)}",
                {"function": func.__name__, "args": str(args)[:100]},
            )
        except (ConnectionError, TimeoutError) as e:
            raise ConnectionError(
                f"Connection error in {func.__name__}: {str(e)}",
                {"function": func.__name__, "args": str(args)[:100]},
            )
        except ValueError as e:
            raise ValidationError(
                f"Validation error in {func.__name__}: {str(e)}",
                {"function": func.__name__, "args": str(args)[:100]},
            )
        except Exception as e:
            # Catch-all for unexpected errors
            raise TradingError(
                f"Unexpected error in {func.__name__}: {str(e)}",
                ErrorSeverity.HIGH,
                {
                    "function": func.__name__,
                    "args": str(args)[:100],
                    "type": type(e).__name__,
                },
            )

    return wrapper


def trading_safe(severity: ErrorSeverity = ErrorSeverity.HIGH):
    """
    Enhanced decorator for trading functions with configurable severity
    """

    def decorator(func):
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except TradingError:
                raise
            except Exception as e:
                raise TradingError(
                    f"Trading function {func.__name__} failed: {str(e)}",
                    severity,
                    {
                        "function": func.__name__,
                        "args": str(args)[:100],
                        "type": type(e).__name__,
                    },
                )

        return wrapper

    return decorator


# Global error handler to catch unhandled exceptions
def setup_global_error_handler():
    """Setup global exception handler to catch ALL unhandled exceptions"""

    def handle_exception(exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return

        # CRITICAL: Log unhandled exceptions
        error_msg = f"Unhandled exception: {exc_type.__name__}: {exc_value}"
        logger.critical(error_msg)

        # Create TradingError for reporting
        error = TradingError(
            f"Unhandled exception in {exc_type.__name__}: {exc_value}",
            ErrorSeverity.CRITICAL,
            {"traceback": "".join(traceback.format_tb(exc_traceback))},
        )

    sys.excepthook = handle_exception
