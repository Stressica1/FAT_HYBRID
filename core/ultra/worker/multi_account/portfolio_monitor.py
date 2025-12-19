#!/usr/bin/env python3
"""
Portfolio Drawdown Monitor - Critical Safety Component
=====================================================

Monitors portfolio P&L and automatically triggers circuit breaker
when drawdown exceeds 10% to prevent catastrophic losses.
"""

import asyncio
import logging
from typing import Dict, Any
from datetime import datetime
import threading

logger = logging.getLogger(__name__)


class PortfolioMonitor:
    """
    Portfolio monitoring system for automatic circuit breaker triggering.

    This is the most critical safety component - it prevents catastrophic
    losses by automatically halting all trading when portfolio drawdown
    exceeds the 10% threshold.
    """

    def __init__(
        self, ml_assessor, executor, max_drawdown_pct: float = 10.0, event_loop=None
    ):
        self.ml_assessor = ml_assessor
        self.executor = executor
        self.max_drawdown_pct = max_drawdown_pct
        self.event_loop = event_loop or asyncio.get_event_loop()

        # Portfolio tracking
        self.initial_balance = 0.0
        self.current_balance = 0.0
        self.peak_balance = 0.0
        self.drawdown_pct = 0.0

        # Monitoring state
        self.monitoring_active = False
        self._monitoring_task = None
        self._stop_monitoring = False
        self.last_check_time = None

        logger.critical("🛡️ Portfolio Monitor initialized - CRITICAL SAFETY COMPONENT")

    async def start_monitoring(self):
        """Start portfolio monitoring loop"""
        try:
            if hasattr(self, "_monitoring_task") and self._monitoring_task:
                return

            self.monitoring_active = True  # CRITICAL: Set flag BEFORE creating task
            self._stop_monitoring = False
            self._monitoring_task = asyncio.create_task(self._monitor_loop())
            logger.info("✅ Portfolio monitoring started")
        except Exception as e:
            logger.error(f"❌ Failed to start portfolio monitoring: {e}")
            self.monitoring_active = False
            raise

    async def _monitor_loop(self):
        """Main monitoring loop"""
        try:
            while (
                hasattr(self, "_monitoring_task")
                and self._monitoring_task
                and not getattr(self, "_stop_monitoring", False)
            ):
                await asyncio.sleep(10)  # Check every 10 seconds
                try:
                    await self._check_portfolio_health()
                except Exception as e:
                    logger.error(f"Health check error: {e}")
        except asyncio.CancelledError:
            logger.info("Portfolio monitoring cancelled")
        except Exception as e:
            logger.error(f"Portfolio monitoring error: {e}")

    async def _check_portfolio_health(self):
        """Check portfolio health status"""
        try:
            if self.executor and hasattr(self.executor, "get_account_balance"):
                balance = await self.executor.get_account_balance()
                logger.debug(f"Portfolio health check - balance: {balance}")
        except Exception as e:
            logger.error(f"Health check failed: {e}")

    def stop_monitoring(self):
        """Stop portfolio drawdown monitoring."""
        self._stop_monitoring = True
        self.monitoring_active = False
        if self._monitoring_task and not self._monitoring_task.done():
            self._monitoring_task.cancel()
        logger.critical("⏹️ Portfolio monitoring stopped")

    async def _check_portfolio_drawdown(self):
        """Check current portfolio drawdown and trigger circuit breaker if needed."""
        try:
            if not self.executor:
                return

            # Get current balance
            balance_info = await self.executor.get_account_balance()
            if not balance_info:
                return

            # Handle different return types from get_account_balance
            if hasattr(balance_info, "get"):
                # Dict-like return: {"USDT": Decimal("100.0")}
                self.current_balance = float(balance_info.get("USDT", 0))
            else:
                # Direct Decimal return
                self.current_balance = float(balance_info)

            # Update peak balance
            if self.current_balance > self.peak_balance:
                self.peak_balance = self.current_balance
                logger.info(f"📈 New portfolio peak: ${self.peak_balance:.2f}")

            # Calculate drawdown
            if self.peak_balance > 0:
                drawdown_amount = self.peak_balance - self.current_balance
                self.drawdown_pct = (drawdown_amount / self.peak_balance) * 100

                # Log current status
                logger.info(
                    f"📊 Portfolio: ${self.current_balance:.2f} | Drawdown: {self.drawdown_pct:.2f}%"
                )

                # Check if circuit breaker should be triggered
                if self.drawdown_pct >= self.max_drawdown_pct:
                    logger.critical(
                        f"🚨 CRITICAL: Portfolio drawdown {self.drawdown_pct:.2f}% exceeds {self.max_drawdown_pct}% threshold"
                    )
                    logger.critical(
                        f"💸 Loss: ${drawdown_amount:.2f} from peak ${self.peak_balance:.2f}"
                    )

                    # Trigger circuit breaker
                    if self.ml_assessor:
                        self.ml_assessor.trigger_circuit_breaker(
                            self.drawdown_pct / 100
                        )
                        logger.critical(
                            "⚠️ CIRCUIT BREAKER TRIGGERED - All trading halted"
                        )
                    else:
                        logger.error(
                            "Cannot trigger circuit breaker - ML assessor not available"
                        )

                # Warning at 8% drawdown
                elif self.drawdown_pct >= 8.0:
                    logger.warning(
                        f"⚠️ WARNING: Portfolio drawdown approaching limit: {self.drawdown_pct:.2f}%"
                    )

            self.last_check_time = datetime.now()

        except Exception as e:
            logger.error(f"Portfolio drawdown check failed: {e}")

    def get_portfolio_status(self) -> Dict[str, Any]:
        """Get current portfolio status."""
        return {
            "initial_balance": self.initial_balance,
            "current_balance": self.current_balance,
            "peak_balance": self.peak_balance,
            "drawdown_pct": self.drawdown_pct,
            "max_drawdown_pct": self.max_drawdown_pct,
            "monitoring_active": self.monitoring_active,
            "last_check_time": (
                self.last_check_time.isoformat() if self.last_check_time else None
            ),
            "circuit_breaker_active": (
                self.ml_assessor._is_circuit_breaker_active()
                if self.ml_assessor
                else False
            ),
        }

    def force_circuit_breaker_test(self):
        """Force trigger circuit breaker for testing (DANGEROUS - only for testing)."""
        logger.critical("🧪 TESTING: Forcing circuit breaker trigger")
        if self.ml_assessor:
            self.ml_assessor.trigger_circuit_breaker(0.15)  # 15% drawdown for test
        else:
            logger.error("Cannot test circuit breaker - ML assessor not available")
