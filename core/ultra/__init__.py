"""
MAIN2 Ultra Trading System
===========================

An institutional-grade cryptocurrency trading platform with advanced AI/ML scoring,
real-time market analysis, and automated execution capabilities.

Features:
- 9-metric institutional scoring system
- Real-time WebSocket market data processing
- Advanced risk management (Kelly Criterion)
- Multi-factor signal confirmation
- Limit order execution only
- Live Bitget API integration

Version: 2.0.0
Author: MAIN2 Trading Systems
"""

__version__ = "2.0.0"
__author__ = "MAIN2 Trading Systems"
__description__ = "Institutional-grade cryptocurrency trading platform"
__url__ = "https://github.com/main2/ultra-trading-system"
__license__ = "MIT"

from typing import Any

__all__ = [
    "main",
    "run_ultra_main",
    "EnhancedInstitutionalScorer",
    "get_config",
    "BitgetTradeExecutor",
    "IntegratedL2Scanner",
    "UnifiedScoringAggregator",
    "ScoreComponent",
    "BitgetWebSocketManager",
    "IsolatedAccountWorker",
    "MultiAccountManager",
    "WorkerConfig",
    "AccountConfig",
    "InstitutionalConfig",
    "load_accounts_from_env",
    "mcp_integration",
    "perform_code_quality_analysis",
    "perform_sequential_analysis",
    "enhanced_web_search",
    "store_memory",
    "retrieve_memory",
    "search_memory",
    "list_memory_keys",
    "delete_memory",
    "clear_memory",
    "get_memory_stats",
    "auto_record_memory",
    "enable_auto_record",
    "record_error",
    "get_error_rankings",
    "get_error_prevention_guide",
    "check_error_prevention",
    "mark_error_prevented",
    "create_github_repo",
    "create_github_issue",
    "search_github_code",
]


def __getattr__(name: str) -> Any:
    if name == "main":
        from .core.main2 import main

        return main
    if name == "run_ultra_main":
        from .core.run_citadel_ultra_bot import main as run_ultra_main

        return run_ultra_main
    if name == "EnhancedInstitutionalScorer":
        from .strategies.citadel_ultra_scorer import EnhancedInstitutionalScorer

        return EnhancedInstitutionalScorer
    if name == "get_config":
        from .strategies.config_loader import get_config

        return get_config
    if name == "BitgetTradeExecutor":
        from .worker.bitget_trade_executor import BitgetTradeExecutor

        return BitgetTradeExecutor
    if name == "IntegratedL2Scanner":
        from .strategies.l2_scanner_integration import IntegratedL2Scanner

        return IntegratedL2Scanner
    if name == "UnifiedScoringAggregator":
        from .strategies.unified_scoring_aggregator import UnifiedScoringAggregator

        return UnifiedScoringAggregator
    if name == "ScoreComponent":
        from .strategies.unified_scoring_aggregator import ScoreComponent

        return ScoreComponent
    if name == "BitgetWebSocketManager":
        from .strategies.websocket_manager import BitgetWebSocketManager

        return BitgetWebSocketManager
    if name == "IsolatedAccountWorker":
        from .worker.multi_account.isolated_worker_minimal import IsolatedAccountWorker

        return IsolatedAccountWorker
    if name == "MultiAccountManager":
        from .worker.multi_account.manager import MultiAccountManager

        return MultiAccountManager
    if name == "WorkerConfig":
        from .worker.multi_account.config import WorkerConfig

        return WorkerConfig
    if name == "AccountConfig":
        from .worker.multi_account.config import AccountConfig

        return AccountConfig
    if name == "InstitutionalConfig":
        from .worker.multi_account.config import InstitutionalConfig

        return InstitutionalConfig
    if name == "load_accounts_from_env":
        from .worker.multi_account.loader import load_accounts_from_env

        return load_accounts_from_env

    if name in {
        "mcp_integration",
        "perform_code_quality_analysis",
        "perform_sequential_analysis",
        "enhanced_web_search",
        "store_memory",
        "retrieve_memory",
        "search_memory",
        "list_memory_keys",
        "delete_memory",
        "clear_memory",
        "get_memory_stats",
        "auto_record_memory",
        "enable_auto_record",
        "record_error",
        "get_error_rankings",
        "get_error_prevention_guide",
        "check_error_prevention",
        "mark_error_prevented",
        "create_github_repo",
        "create_github_issue",
        "search_github_code",
    }:
        from . import mcp_integration as _mcp

        return getattr(_mcp, name)

    raise AttributeError(name)
