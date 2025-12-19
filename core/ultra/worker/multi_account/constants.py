"""
Constants for multi-account trading system.
"""

from decimal import Decimal

# SUPPORTED WORKER TYPES - Production-ready trading workers
SUPPORTED_WORKER_TYPES = [
    "TradingWorker",  # Full institutional trading with real execution
    "MCPWorker",  # MCP-powered trading worker with AI assistance
]

# OPTIMIZATION: Pre-calculated constants to avoid repeated computation
_LEVERAGE_THRESHOLDS = (
    (80, 50),
    (70, 40),
    (65, 30),
    (60, 25),
)  # (confidence, leverage) tuples

_MIN_ORDER_SIZE = 10.0  # Set to $10 for $40 balance at 25x leverage
_MAX_CAPITAL_PCT = 0.10  # INCREASED: 10% capital per trade
_SLIPPAGE_PCT = Decimal("0.001")  # Pre-create Decimal for slippage
