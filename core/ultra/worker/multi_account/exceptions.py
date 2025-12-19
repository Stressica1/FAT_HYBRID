"""
Custom exceptions for the multi-account trading system.
"""

from typing import Optional
from datetime import datetime


class MultiAccountError(Exception):
    """Base exception for multi-account trading system."""

    def __init__(
        self,
        message: str,
        account_id: Optional[str] = None,
        error_type: str = "general",
    ):
        self.account_id = account_id
        self.error_type = error_type
        self.timestamp = datetime.now()
        super().__init__(message)


class AccountInitializationError(MultiAccountError):
    """Raised when account initialization fails."""

    def __init__(self, message: str, account_id: str):
        super().__init__(message, account_id, "initialization")


class AccountConnectionError(MultiAccountError):
    """Raised when account connection/API fails."""

    def __init__(self, message: str, account_id: str):
        super().__init__(message, account_id, "connection")


class AccountTradingError(MultiAccountError):
    """Raised when trading operations fail."""

    def __init__(self, message: str, account_id: str, symbol: Optional[str] = None):
        self.symbol = symbol
        super().__init__(message, account_id, "trading")


class AccountBalanceError(MultiAccountError):
    """Raised when balance operations fail."""

    def __init__(self, message: str, account_id: str):
        super().__init__(message, account_id, "balance")


class AccountPositionError(MultiAccountError):
    """Raised when position operations fail."""

    def __init__(self, message: str, account_id: str, symbol: Optional[str] = None):
        self.symbol = symbol
        super().__init__(message, account_id, "position")


class ValidationError(MultiAccountError):
    """Raised when validation fails."""

    def __init__(self, message: str, account_id: Optional[str] = None):
        super().__init__(message, account_id, "validation")


class ConfigurationError(MultiAccountError):
    """Raised when configuration is invalid."""

    def __init__(self, message: str, config_key: Optional[str] = None):
        self.config_key = config_key
        super().__init__(message, None, "configuration")


class RateLimitError(MultiAccountError):
    """Raised when API rate limit is hit."""

    def __init__(
        self, message: str, account_id: str, retry_after: Optional[int] = None
    ):
        self.retry_after = retry_after
        super().__init__(message, account_id, "rate_limit")


class InsufficientMarginError(AccountTradingError):
    """Raised when there's insufficient margin for a trade."""

    def __init__(
        self, message: str, account_id: str, required: float, available: float
    ):
        self.required = required
        self.available = available
        super().__init__(message, account_id)


class OrderPlacementError(AccountTradingError):
    """Raised when order placement fails."""

    def __init__(self, message: str, account_id: str, symbol: str, order_type: str):
        self.order_type = order_type
        super().__init__(message, account_id, symbol)


class NetworkError(MultiAccountError):
    """Raised when network operations fail."""

    def __init__(self, message: str, account_id: Optional[str] = None):
        super().__init__(message, account_id, "network")
