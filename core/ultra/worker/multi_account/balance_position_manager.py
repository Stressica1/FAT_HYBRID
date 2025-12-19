#!/usr/bin/env python3
"""
CRITICAL: Balance and Position Management Utilities

This module provides the missing balance and position management functionality
that was identified as gaps in the trading bot.
"""

import asyncio
import time
from typing import Dict, Any
from decimal import Decimal

from . import logging_utils

_log = logging_utils._log


class BalancePositionManager:
    """
    Manages real-time balance and position synchronization with the exchange.

    This addresses the critical gaps identified:
    - Real-time balance sync before trades
    - Position conflict detection
    - Post-trade verification
    - Periodic background sync
    """

    def __init__(self, worker):
        """Initialize with reference to the worker."""
        self.worker = worker
        self._sync_task = None
        self._running = False

    async def pre_trade_validation(
        self, symbol: str, price: Decimal, confidence: float
    ) -> bool:
        """
        CRITICAL: Real-time balance and position validation before trade execution.

        This ensures we have current data from the exchange before placing orders.
        Returns True if trade can proceed, False if validation fails.
        """
        try:
            # 1. Sync fresh balance from exchange
            _log(
                "info",
                f"🔄 [{self.worker.account_name}] Syncing balance before trade...",
            )
            await self.worker._sync_balance()

            if self.worker.balance <= 0:
                _log(
                    "warning",
                    f"⚠️ [{self.worker.account_name}] Zero balance after sync - cannot trade",
                )
                return False

            # 2. Sync positions to check for existing positions
            _log(
                "info",
                f"🔄 [{self.worker.account_name}] Syncing positions before trade...",
            )
            await self.worker._sync_positions()

            # 3. Position conflict detection
            api_symbol = symbol.replace("/USDT:USDT", "USDT").replace("/", "")
            if api_symbol in self.worker.active_positions:
                existing_pos = self.worker.active_positions[api_symbol]
                _log(
                    "warning",
                    f"⚠️ [{self.worker.account_name}] Position conflict: Already have {existing_pos.get('side', 'unknown')} position in {symbol}",
                )
                return False

            # 4. Minimum margin check
            MIN_REQUIRED_MARGIN = 1.0  # $1 minimum available margin
            if self.worker.available_balance < MIN_REQUIRED_MARGIN:
                _log(
                    "warning",
                    f"⚠️ [{self.worker.account_name}] Insufficient margin (${self.worker.available_balance:.2f}) - need at least ${MIN_REQUIRED_MARGIN}",
                )
                return False

            # 5. Confidence threshold check
            if confidence < self.worker._min_confidence:
                _log(
                    "debug",
                    f"⏭️ [{self.worker.account_name}] Skip {symbol} - confidence {confidence:.1f}% below threshold {self.worker._min_confidence:.1f}%",
                )
                return False

            # 6. Max positions check
            if len(self.worker.active_positions) >= self.worker._max_positions:
                _log(
                    "debug",
                    f"⏭️ [{self.worker.account_name}] Skip {symbol} - at max positions ({len(self.worker.active_positions)}/{self.worker._max_positions})",
                )
                return False

            _log(
                "info",
                f"✅ [{self.worker.account_name}] Pre-trade validation passed: Balance=${self.worker.balance:.2f}, Positions={len(self.worker.active_positions)}",
            )
            return True

        except Exception as e:
            _log(
                "error",
                f"❌ [{self.worker.account_name}] Pre-trade validation failed: {e}",
            )
            return False

    async def post_trade_verification(
        self, symbol: str, expected_position_size: float
    ) -> bool:
        """
        CRITICAL: Verify trade executed correctly and update local state.

        Returns True if verification passes, False if failed.
        """
        try:
            _log(
                "info",
                f"🔍 [{self.worker.account_name}] Post-trade verification for {symbol}...",
            )

            # Wait a moment for exchange to process
            await asyncio.sleep(2)

            # Sync positions to get updated state
            await self.worker._sync_positions()
            await self.worker._sync_balance()

            # Verify position was created/updated
            api_symbol = symbol.replace("/USDT:USDT", "USDT").replace("/", "")
            if api_symbol not in self.worker.active_positions:
                _log(
                    "warning",
                    f"⚠️ [{self.worker.account_name}] Position not found after trade: {symbol}",
                )
                return False

            # Verify position size is reasonable
            pos = self.worker.active_positions[api_symbol]
            actual_size = float(pos.get("positionAmt", 0))
            if abs(actual_size - expected_position_size) > (
                expected_position_size * 0.1
            ):
                _log(
                    "warning",
                    f"⚠️ [{self.worker.account_name}] Position size mismatch: expected {expected_position_size}, got {actual_size}",
                )
                return False

            _log(
                "info",
                f"✅ [{self.worker.account_name}] Post-trade verification passed: {symbol} position {actual_size}",
            )
            return True

        except Exception as e:
            _log(
                "error",
                f"❌ [{self.worker.account_name}] Post-trade verification failed: {e}",
            )
            return False

    async def periodic_sync_loop(self):
        """
        CRITICAL: Background task to keep balance and positions synchronized.

        Runs every 30 seconds to maintain current state with exchange.
        """
        _log(
            "info",
            f"🔄 [{self.worker.account_name}] Periodic sync loop started (30s interval)",
        )

        while self._running:
            try:
                # Sync balance and positions
                await self.worker._sync_balance()
                await self.worker._sync_positions()

                _log(
                    "debug",
                    f"📊 [{self.worker.account_name}] Sync: Balance=${self.worker.balance:.2f}, Positions={len(self.worker.active_positions)}",
                )

                # Wait 30 seconds
                await asyncio.sleep(30)

            except asyncio.CancelledError:
                break
            except Exception as e:
                _log(
                    "warning",
                    f"⚠️ [{self.worker.account_name}] Periodic sync error: {e}",
                )
                await asyncio.sleep(30)

        _log("info", f"🛑 [{self.worker.account_name}] Periodic sync loop stopped")

    def start_sync(self):
        """Start the periodic sync loop."""
        if not self._running:
            self._running = True
            self._sync_task = asyncio.create_task(self.periodic_sync_loop())
            _log(
                "info", f"🚀 [{self.worker.account_name}] Balance/Position sync started"
            )

    async def stop_sync(self):
        """Stop the periodic sync loop."""
        self._running = False
        if self._sync_task:
            self._sync_task.cancel()
            try:
                await self._sync_task
            except asyncio.CancelledError:
                pass
        _log("info", f"🛑 [{self.worker.account_name}] Balance/Position sync stopped")
