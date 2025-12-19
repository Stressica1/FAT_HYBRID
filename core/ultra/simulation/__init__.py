"""
Paper Trading Simulation Module
"""

from .paper_trader import PaperTrader, PaperPosition, PaperTrade, PortfolioStats
from .paper_trading_integration import (
    PaperTradingIntegration,
    get_paper_trading_integration,
    is_paper_trading_enabled,
    initialize_paper_trading,
    shutdown_paper_trading
)
from .paper_trading_executor_wrapper import PaperTradingExecutorWrapper, wrap_executor

__all__ = [
    'PaperTrader',
    'PaperPosition',
    'PaperTrade',
    'PortfolioStats',
    'PaperTradingIntegration',
    'get_paper_trading_integration',
    'is_paper_trading_enabled',
    'initialize_paper_trading',
    'shutdown_paper_trading',
    'PaperTradingExecutorWrapper',
    'wrap_executor'
]
