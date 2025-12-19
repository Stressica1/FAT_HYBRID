#!/usr/bin/env python3
"""
Daily Loss Limit Risk Management
================================

Implements daily loss limits to prevent excessive drawdowns.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)


class DailyLossLimit:
    """
    Daily loss limit manager for risk control.

    Tracks daily P&L and prevents trading when loss limits are exceeded.
    """

    def __init__(self, max_daily_loss_pct: float = 5.0):
        """
        Initialize daily loss limit.

        Args:
            max_daily_loss_pct: Maximum daily loss as percentage of account balance
        """
        self.max_daily_loss_pct = max_daily_loss_pct
        self.daily_pnl = 0.0
        self.start_balance = 0.0
        self.trading_enabled = True
        self.last_reset = datetime.now().date()

        logger.info(f"Daily loss limit initialized: {max_daily_loss_pct}%")

    def reset_daily(self, current_balance: float):
        """Reset daily tracking at start of new day"""
        today = datetime.now().date()
        if today > self.last_reset:
            self.daily_pnl = 0.0
            self.start_balance = current_balance
            self.trading_enabled = True
            self.last_reset = today
            logger.info(f"Daily loss limit reset. Start balance: {current_balance}")

    def check_limit(self, current_balance: float) -> bool:
        """
        Check if daily loss limit has been exceeded.

        Args:
            current_balance: Current account balance

        Returns:
            True if trading is allowed, False if limit exceeded
        """
        self.reset_daily(current_balance)

        if not self.trading_enabled:
            return False

        # Calculate daily loss percentage
        if self.start_balance > 0:
            loss_pct = abs(self.daily_pnl) / self.start_balance * 100
            if loss_pct > self.max_daily_loss_pct:
                self.trading_enabled = False
                logger.warning(
                    f"Daily loss limit exceeded: {loss_pct:.2f}% > {self.max_daily_loss_pct}%"
                )
                return False

        return True

    def update_pnl(self, pnl: float, current_balance: float):
        """
        Update daily P&L and check limits.

        Args:
            pnl: Profit/loss from recent trade
            current_balance: Current account balance
        """
        self.daily_pnl += pnl
        self.check_limit(current_balance)

    def get_status(self) -> Dict[str, Any]:
        """Get current status of daily loss limit"""
        return {
            "daily_pnl": self.daily_pnl,
            "max_loss_pct": self.max_daily_loss_pct,
            "trading_enabled": self.trading_enabled,
            "last_reset": self.last_reset.isoformat(),
        }
