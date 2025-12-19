#!/usr/bin/env python3
"""
Real-time P&L Tracker for Hedge Mode Trading
============================================

Provides real-time P&L calculation and tracking for hedge positions
using WebSocket price feeds for maximum performance.
"""

import asyncio
import logging
from decimal import Decimal
from typing import Dict, List, Optional, Callable, Any
import time
from dataclasses import dataclass, field
from collections import defaultdict

from .hedge_trading_manager import HedgePosition

logger = logging.getLogger(__name__)

@dataclass
class RealtimePnL:
    """Real-time P&L data for a position"""
    symbol: str
    long_size: Decimal
    short_size: Decimal
    long_entry: Decimal
    short_entry: Decimal
    long_pnl: Decimal = Decimal('0')
    short_pnl: Decimal = Decimal('0')
    total_pnl: Decimal = Decimal('0')
    hedge_ratio: Decimal = Decimal('0')
    last_price: Decimal = Decimal('0')
    last_update: float = field(default_factory=time.time)
    unrealized_pnl_pct: Decimal = Decimal('0')

    def update(self, current_price: Decimal):
        """Update P&L based on current price"""
        self.last_price = current_price
        self.last_update = time.time()

        # Calculate long P&L
        if self.long_size > 0:
            self.long_pnl = (current_price - self.long_entry) * self.long_size

        # Calculate short P&L
        if self.short_size > 0:
            self.short_pnl = (self.short_entry - current_price) * self.short_size

        # Calculate total P&L
        self.total_pnl = self.long_pnl + self.short_pnl

        # Calculate P&L percentage based on total position value
        total_value = (self.long_entry * self.long_size) + (self.short_entry * self.short_size)
        if total_value > 0:
            self.unrealized_pnl_pct = (self.total_pnl / total_value) * 100

        # Update hedge ratio
        if self.long_size > 0:
            self.hedge_ratio = (self.short_size / self.long_size) * 100

class RealtimePnLTracker:
    """
    Real-time P&L tracker with WebSocket integration
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize real-time P&L tracker

        Args:
            config: Configuration dictionary
        """
        self.config = config

        # Position tracking
        self.positions: Dict[str, RealtimePnL] = {}
        self.position_history: List[Dict] = []

        # Performance optimization
        self.update_throttle_ms = config.get("update_throttle_ms", 100)
        self.max_history_size = config.get("max_history_size", 1000)

        # Callbacks for P&L updates
        self.pnl_callbacks: List[Callable[[str, RealtimePnL], None]] = []

        # Throttling
        self._last_update_time: Dict[str, float] = defaultdict(float)
        self._update_lock = asyncio.Lock()

        # Statistics
        self.stats = {
            "total_updates": 0,
            "updates_per_second": 0,
            "last_update_time": 0,
            "peak_positions": 0
        }

        logger.info("📊 Real-time P&L Tracker initialized")
        logger.info(f"⚡ Update throttle: {self.update_throttle_ms}ms")
        logger.info(f"📈 Max history size: {self.max_history_size}")

    async def add_position(self, position: HedgePosition):
        """
        Add a hedge position for real-time tracking

        Args:
            position: Hedge position to track
        """
        async with self._update_lock:
            pnl = RealtimePnL(
                symbol=position.symbol,
                long_size=position.long_size,
                short_size=position.short_size,
                long_entry=position.long_entry,
                short_entry=position.short_entry,
                last_price=position.long_entry  # Initialize with entry price
            )

            self.positions[position.symbol] = pnl

            # Update statistics
            if len(self.positions) > self.stats["peak_positions"]:
                self.stats["peak_positions"] = len(self.positions)

            logger.info(f"📊 Added position tracking for {position.symbol}")
            logger.info(f"   Long: {position.long_size} @ {position.long_entry}")
            logger.info(f"   Short: {position.short_size} @ {position.short_entry}")

    async def remove_position(self, symbol: str) -> Optional[RealtimePnL]:
        """
        Remove a position from tracking

        Args:
            symbol: Symbol to remove

        Returns:
            Final P&L data if position existed
        """
        async with self._update_lock:
            if symbol in self.positions:
                pnl = self.positions.pop(symbol)

                # Add to history
                self.position_history.append({
                    "symbol": symbol,
                    "close_time": time.time(),
                    "final_pnl": float(pnl.total_pnl),
                    "final_pnl_pct": float(pnl.unrealized_pnl_pct),
                    "duration": time.time() - (pnl.last_update - 3600)  # Approximate
                })

                # Trim history if needed
                if len(self.position_history) > self.max_history_size:
                    self.position_history = self.position_history[-self.max_history_size:]

                logger.info(f"📊 Removed position tracking for {symbol}")
                logger.info(f"   Final P&L: {pnl.total_pnl} ({pnl.unrealized_pnl_pct:.2f}%)")

                return pnl

        return None

    async def update_price(self, symbol: str, price: float):
        """
        Update price for a symbol (called by WebSocket callback)

        Args:
            symbol: Trading symbol
            price: Current price
        """
        current_time = time.time()

        # Throttle updates
        last_update = self._last_update_time[symbol]
        if current_time - last_update < (self.update_throttle_ms / 1000):
            return

        async with self._update_lock:
            if symbol in self.positions:
                decimal_price = Decimal(str(price))
                self.positions[symbol].update(decimal_price)
                self._last_update_time[symbol] = current_time

                # Update statistics
                self.stats["total_updates"] += 1
                self.stats["last_update_time"] = current_time

                # Calculate updates per second
                if len(self._last_update_time) > 1:
                    time_span = current_time - min(self._last_update_time.values())
                    if time_span > 0:
                        self.stats["updates_per_second"] = len(self._last_update_time) / time_span

                # Notify callbacks
                pnl = self.positions[symbol]
                for callback in self.pnl_callbacks:
                    try:
                        if asyncio.iscoroutinefunction(callback):
                            asyncio.create_task(callback(symbol, pnl))
                        else:
                            callback(symbol, pnl)
                    except Exception as e:
                        logger.error(f"❌ P&L callback error: {e}")

    async def get_pnl(self, symbol: str) -> Optional[RealtimePnL]:
        """
        Get current P&L for a symbol

        Args:
            symbol: Trading symbol

        Returns:
            Current P&L data
        """
        async with self._update_lock:
            return self.positions.get(symbol)

    def get_all_pnl(self) -> Dict[str, RealtimePnL]:
        """
        Get P&L for all positions

        Returns:
            Dictionary of all position P&L
        """
        # Note: This is a synchronous method that returns a snapshot
        # For async operations, use the async version
        if hasattr(self._update_lock, '_locked') and self._update_lock._locked():
            # Lock is held, return empty to avoid blocking
            return {}
        return self.positions.copy()

    def get_total_pnl(self) -> Dict[str, Any]:
        """
        Get total P&L across all positions

        Returns:
            Total P&L summary
        """
        # Note: This is a synchronous method that returns a snapshot
        if hasattr(self._update_lock, '_locked') and self._update_lock._locked():
            # Lock is held, return zeros to avoid blocking
            return {
                "total_pnl": Decimal('0'),
                "total_long_pnl": Decimal('0'),
                "total_short_pnl": Decimal('0'),
                "total_value": Decimal('0'),
                "count": 0
            }

        total_pnl = Decimal('0')
        total_long_pnl = Decimal('0')
        total_short_pnl = Decimal('0')
        total_value = Decimal('0')

        for pnl in self.positions.values():
            total_pnl += pnl.total_pnl
            total_long_pnl += pnl.long_pnl
            total_short_pnl += pnl.short_pnl
            total_value += (pnl.long_entry * pnl.long_size) + (pnl.short_entry * pnl.short_size)

            total_pnl_pct = Decimal('0')
            if total_value > 0:
                total_pnl_pct = (total_pnl / total_value) * 100

            return {
                "total_pnl": float(total_pnl),
                "total_long_pnl": float(total_long_pnl),
                "total_short_pnl": float(total_short_pnl),
                "total_pnl_pct": float(total_pnl_pct),
                "total_value": float(total_value),
                "active_positions": len(self.positions),
                "stats": self.stats.copy()
            }

    def add_pnl_callback(self, callback: Callable[[str, RealtimePnL], None]):
        """
        Add a callback for P&L updates

        Args:
            callback: Function to call on P&L updates
        """
        self.pnl_callbacks.append(callback)
        logger.info(f"📊 Added P&L callback (total: {len(self.pnl_callbacks)})")

    def remove_pnl_callback(self, callback: Callable[[str, RealtimePnL], None]):
        """
        Remove a P&L update callback

        Args:
            callback: Function to remove
        """
        if callback in self.pnl_callbacks:
            self.pnl_callbacks.remove(callback)
            logger.info(f"📊 Removed P&L callback (total: {len(self.pnl_callbacks)})")

    def get_performance_stats(self) -> Dict[str, Any]:
        """
        Get performance statistics

        Returns:
            Performance statistics
        """
        # Note: This is a synchronous method that returns a snapshot
        return {
            "active_positions": len(self.positions),
            "total_updates": self.stats["total_updates"],
            "updates_per_second": self.stats["updates_per_second"],
            "last_update_time": self.stats["last_update_time"],
            "peak_positions": self.stats["peak_positions"],
            "history_size": len(self.position_history),
            "callbacks": len(self.pnl_callbacks)
        }

    async def clear_all_positions(self):
        """Clear all positions (useful for reset)"""
        async with self._update_lock:
            # Add all to history before clearing
            for symbol, pnl in self.positions.items():
                self.position_history.append({
                    "symbol": symbol,
                    "close_time": time.time(),
                    "final_pnl": float(pnl.total_pnl),
                    "final_pnl_pct": float(pnl.unrealized_pnl_pct),
                    "duration": 0
                })

            self.positions.clear()
            self._last_update_time.clear()

            logger.info("📊 Cleared all positions")

    def export_history(self, limit: Optional[int] = None) -> List[Dict]:
        """
        Export position history

        Args:
            limit: Maximum number of records to export

        Returns:
            Position history
        """
        # Note: This is a synchronous method that returns a snapshot
        history = self.position_history.copy()
        if limit:
            history = history[-limit:]
        return history
