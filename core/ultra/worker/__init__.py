"""
SIMPLE WORKER MODULE - Just Trading Workers
==========================================

Clean worker module with only essential trading components.
"""

# from .bitget_trade_executor import BitgetTradeExecutor  # Removed to fix circular import
# from .simple_trading_worker import SimpleTradingWorker  # Removed to fix circular import
from .multi_account.isolated_worker_minimal import IsolatedAccountWorker
from .multi_account.manager import MultiAccountManager
from .multi_account.config import WorkerConfig, AccountConfig, InstitutionalConfig

# from .trade_executor.executor import BitgetTradeExecutor as BitgetExecutorV2
# from .trade_executor.tpsl_manager import TPSLManager
# from .trade_executor.price_precision import PricePrecisionManager
# from .trade_executor.position_manager import PositionManager
# from .trade_executor.order_manager import OrderManager
# from .trade_executor.balance_manager import BalanceManager

__all__ = [
    "BitgetTradeExecutor",
    "SimpleTradingWorker",
    "IsolatedAccountWorker",
    "MultiAccountManager",
    "WorkerConfig",
    "AccountConfig",
    "InstitutionalConfig",
    # "BitgetExecutorV2",
    # "TPSLManager",
    # "PricePrecisionManager",
    # "PositionManager",
    # "OrderManager",
    # "BalanceManager",
]

__version__ = "3.0.0-simple"
