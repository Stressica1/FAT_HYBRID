"""
Multi-Account Trading System - Fixed Package
"""

from .config import WorkerConfig, AccountConfig, InstitutionalConfig
from .exceptions import (
    MultiAccountError,
    AccountInitializationError,
    AccountConnectionError,
    AccountBalanceError,
    AccountTradingError,
    ConfigurationError,
    NetworkError,
    ValidationError,
)
from .loader import load_accounts_from_env

# Import MultiAccountManager directly
from .manager import MultiAccountManager

# Import IsolatedAccountWorker from minimal (working) implementation
from .isolated_worker_minimal import IsolatedAccountWorker

from .shared_signal_service import (
    SharedSignalService,
    SharedSignal,
    get_shared_signal_service,
)
from .logging_utils import _log

from .account_types import AccountStatus
from .constants import SUPPORTED_WORKER_TYPES

# Import logging utilities
from . import logging_utils


debug = None
formatter = None
_fmt = lambda x: x


def main():
    pass


def initialize_runtime():
    try:
        from .logging_utils import install_global_exception_logger

        install_global_exception_logger()
    except Exception:
        pass


PositionMonitor = None
get_position_monitor = None

# Export all
__all__ = [
    "WorkerConfig",
    "AccountConfig",
    "InstitutionalConfig",
    "MultiAccountManager",
    "IsolatedAccountWorker",
    "load_accounts_from_env",
    "SharedSignalService",
    "SharedSignal",
    "get_shared_signal_service",
    "_log",
    "logging_utils",
    "MultiAccountError",
    "AccountInitializationError",
    "AccountConnectionError",
    "AccountBalanceError",
    "AccountTradingError",
    "ConfigurationError",
    "NetworkError",
    "ValidationError",
]
