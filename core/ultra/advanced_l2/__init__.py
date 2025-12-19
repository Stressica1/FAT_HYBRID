"""
Advanced L2 Trading Engine - Integration with FATDOG
Peer-reviewed order book analysis with leverage-aware position management
"""

from .advanced_l2_trading_engine import (
    AdvancedL2TradingEngine,
    TradeSignal,
    L2Snapshot,
    OBIMetrics,
    HawkesSignal,
    LeveragePosition,
    VolatilityRegimeDetector,
    OrderFlowImbalanceAnalyzer,
)

from .risk_manager import (
    RiskManager,
    RiskMetrics,
    RiskLevel,
    PositionTracker,
)

from .backtester import (
    BacktestEngine,
    BacktestResult,
)

from .trading_runner import (
    TradingRunner,
)

__all__ = [
    # Core Engine
    "AdvancedL2TradingEngine",
    "TradeSignal",
    "L2Snapshot",
    "OBIMetrics",
    "HawkesSignal",
    "LeveragePosition",
    # Analysis Components
    "VolatilityRegimeDetector",
    "OrderFlowImbalanceAnalyzer",
    # Risk Management
    "RiskManager",
    "RiskMetrics",
    "RiskLevel",
    "PositionTracker",
    # Backtesting
    "BacktestEngine",
    "BacktestResult",
    # Trading Runner
    "TradingRunner",
]
