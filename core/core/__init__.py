"""
Core trading system components.
"""

from .trading_mode import (
    get_trading_mode_instance,
    TradingMode,
    TradingModeType,
    TradingModeError,
    validate_trading_prerequisites,
    is_live_trading,
    is_paper_trading,
    get_trading_mode,
)


# Simple wrapper for backward compatibility
def trading_mode():
    """Get the trading mode instance (backward compatibility)"""
    return get_trading_mode_instance()


__all__ = [
    "get_trading_mode_instance",
    "TradingMode",
    "TradingModeType",
    "TradingModeError",
    "validate_trading_prerequisites",
    "is_live_trading",
    "is_paper_trading",
    "get_trading_mode",
    "trading_mode",
]
