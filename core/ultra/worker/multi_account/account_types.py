"""
Type definitions and data structures for multi-account trading system.
"""

import os
import sys

if os.path.basename(__file__) == "types.py":
    raise ImportError(
        "This project file 'src/ultra/worker/multi_account/types.py' shadows Python's stdlib module 'types'. "
        "Rename it (e.g. to 'account_types.py') and update imports."
    )

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Any, Optional


@dataclass(slots=True)
class AccountStatus:
    """Real-time account status with live trading data."""

    account_id: str
    account_name: str
    # Balance & PnL (live from exchange)
    balance_usdt: float = 0.0
    available_balance: float = 0.0
    total_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    # Positions (live tracking)
    positions_count: int = 0
    active_positions: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    # Trading activity (last 24h)
    orders_today: int = 0
    successful_trades: int = 0
    failed_trades: int = 0
    # System status
    status: str = "initializing"  # initializing, active, error, stopped
    last_update: datetime = field(default_factory=datetime.now)
    uptime_seconds: float = 0.0
    # Risk metrics
    risk_utilization_pct: float = 0.0
    max_drawdown_pct: float = 0.0
    # Error tracking and metrics
    error_count: int = 0
    last_error: Optional[str] = None
    last_error_time: Optional[datetime] = None
    error_types: Dict[str, int] = field(default_factory=dict)  # error_type -> count
    consecutive_failures: int = 0
    last_success_time: Optional[datetime] = None
    health_score: float = 100.0  # 0-100, decreases with errors
