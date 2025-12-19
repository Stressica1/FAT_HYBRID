"""
Bitget Trade Executor Package
"""

import logging

from .exceptions import BitgetAPIError

# Temporarily disabled due to corruption
BitgetWebSocketClient = None

# Use the modular compat executor for all imports
from .executor import BitgetTradeExecutor

__all__ = [
    "BitgetAPIError",
    "BitgetWebSocketClient",
    "BitgetTradeExecutor",
]
