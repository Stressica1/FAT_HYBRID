"""
Institutional Signals Backtesting Framework
============================================

Comprehensive backtesting system for validating institutional dumping detection
against historical market events and volatility patterns.
"""

from .institutional_backtester import InstitutionalBacktester, BacktestConfig

__all__ = ["InstitutionalBacktester", "BacktestConfig"]

__version__ = "1.0.0"
__author__ = "FATDOG_TRADING_SYSTEM"
