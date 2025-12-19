#!/usr/bin/env python3
"""
Hedge Trading Manager with Real-time P&L
=======================================

Enhanced hedge trading manager with real-time P&L tracking
using WebSocket price feeds for maximum performance.
"""

import asyncio
import logging
from decimal import Decimal
from typing import Dict, List, Optional, Tuple, Any
import time
from dataclasses import dataclass, field
from enum import Enum

from .realtime_pnl_tracker import RealtimePnLTracker, RealtimePnL

logger = logging.getLogger(__name__)

class PullbackType(Enum):
    """Types of pullback signals"""
    NONE = "none"
    RSI_OVERSOLD = "rsi_oversold"
    RSI_OVERBOUGHT = "rsi_overbought"
    PRICE_RETRACEMENT = "price_retracement"
    VOLUME_SPIKE = "volume_spike"

@dataclass
class PullbackSignal:
    """Pullback signal data"""
    type: PullbackType
    strength: float
    confidence: float
    price: Decimal
    timestamp: float

@dataclass
class HedgePosition:
    """Hedge position data"""
    symbol: str
    long_size: Decimal
    short_size: Decimal
    long_entry_price: Decimal
    short_entry_price: Decimal
    timestamp: float
    pnl_tracker: Optional[RealtimePnL] = None

class HedgeTradingManagerEnhanced:
    """
    Enhanced hedge trading manager with real-time P&L tracking
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize enhanced hedge trading manager

        Args:
            config: Configuration dictionary
        """
        self.config = config

        # Hedge settings
        self.hedge_enabled = config.get("hedge_enabled", True)
        self.pullback_size_increase = Decimal(str(config.get("pullback_size_increase", 0.25)))
        self.max_hedge_ratio = Decimal(str(config.get("max_hedge_ratio", 0.8)))

        # RSI settings
        self.rsi_period = config.get("rsi_period", 14)
        self.rsi_oversold = config.get("rsi_oversold", 30)
        self.rsi_overbought = config.get("rsi_overbought", 70)

        # Pullback detection settings
        self.retracement_threshold = Decimal(str(config.get("retracement_threshold", 0.02)))
        self.volume_multiplier = config.get("volume_multiplier", 1.5)
        self.max_hedge_age = config.get("max_hedge_age", 3600)

        # Market data history for analysis
        self.market_data_history: Dict[str, List[Dict]] = {}
        self.max_history_size = 100

        # Active hedge positions
        self.active_hedges: Dict[str, HedgePosition] = {}

        # Real-time P&L tracker
        self.pnl_tracker = RealtimePnLTracker(config.get("pnl_tracker", {}))

        # Performance tracking
        self.pullback_detections = 0
        self.successful_pullbacks = 0
        self.total_pnl = Decimal('0')

        # WebSocket integration
        self._websocket_manager = None
        self._subscribed_symbols = set()

        logger.info("🔄 Enhanced Hedge Trading Manager initialized")
        logger.info(f"⚙️ Pullback size increase: {self.pullback_size_increase:.2%}")
        logger.info(f"📊 RSI settings: {self.rsi_oversold}/{self.rsi_overbought}")
        logger.info(f"🎯 Retracement threshold: {self.retracement_threshold:.2%}")
        logger.info(f"📈 Real-time P&L tracking enabled")

    def set_websocket_manager(self, websocket_manager):
        """
        Set WebSocket manager for real-time price updates

        Args:
            websocket_manager: WebSocket manager instance
        """
        self._websocket_manager = websocket_manager

        # Add ticker callback for real-time P&L updates
        if hasattr(websocket_manager, 'add_ticker_callback'):
            websocket_manager.add_ticker_callback(self._on_ticker_update)
            logger.info("📊 WebSocket ticker callback registered for real-time P&L")

    def _on_ticker_update(self, symbol: str, ticker_data: Dict):
        """
        Handle WebSocket ticker updates for real-time P&L

        Args:
            symbol: Trading symbol
            ticker_data: Ticker data including price
        """
        if symbol in self.active_hedges:
            price = ticker_data.get('last_price', ticker_data.get('price', 0))
            if price > 0:
                self.pnl_tracker.update_price(symbol, price)

    def update_market_data(self, symbol: str, price: Decimal, volume: float):
        """
        Update market data history for analysis

        Args:
            symbol: Trading symbol
            price: Current price
            volume: Current volume
        """
        if symbol not in self.market_data_history:
            self.market_data_history[symbol] = []

        # Add new data point
        self.market_data_history[symbol].append({
            "price": price,
            "volume": volume,
            "timestamp": time.time()
        })

        # Trim history
        if len(self.market_data_history[symbol]) > self.max_history_size:
            self.market_data_history[symbol] = self.market_data_history[symbol][-self.max_history_size:]

        # Subscribe to real-time updates if not already
        if self._websocket_manager and symbol not in self._subscribed_symbols:
            self._subscribe_to_symbol(symbol)

    def _subscribe_to_symbol(self, symbol: str):
        """
        Subscribe to WebSocket updates for a symbol

        Args:
            symbol: Symbol to subscribe to
        """
        if self._websocket_manager:
            try:
                # Subscribe to ticker for real-time price updates
                if hasattr(self._websocket_manager, 'subscribe_ticker'):
                    asyncio.create_task(self._websocket_manager.subscribe_ticker(symbol))
                    self._subscribed_symbols.add(symbol)
                    logger.info(f"📊 Subscribed to real-time updates for {symbol}")
            except Exception as e:
                logger.error(f"❌ Failed to subscribe to {symbol}: {e}")

    def detect_pullback(self, symbol: str, current_price: Decimal,
                       current_volume: float, rsi: float) -> PullbackSignal:
        """
        Detect pullback signals based on multiple indicators

        Args:
            symbol: Trading symbol
            current_price: Current price
            current_volume: Current volume
            rsi: Current RSI value

        Returns:
            Pullback signal
        """
        signal = PullbackSignal(
            type=PullbackType.NONE,
            strength=0.0,
            confidence=0.0,
            price=current_price,
            timestamp=time.time()
        )

        # RSI-based pullback detection
        if rsi <= self.rsi_oversold:
            signal.type = PullbackType.RSI_OVERSOLD
            signal.strength = (self.rsi_oversold - rsi) / self.rsi_oversold
            signal.confidence = min(0.9, signal.strength * 1.5)
            self.pullback_detections += 1

        elif rsi >= self.rsi_overbought:
            signal.type = PullbackType.RSI_OVERBOUGHT
            signal.strength = (rsi - self.rsi_overbought) / (100 - self.rsi_overbought)
            signal.confidence = min(0.9, signal.strength * 1.5)
            self.pullback_detections += 1

        # Price retracement detection
        elif symbol in self.market_data_history and len(self.market_data_history[symbol]) >= 10:
            recent_prices = [d["price"] for d in self.market_data_history[symbol][-10:]]
            max_price = max(recent_prices)
            min_price = min(recent_prices)

            # Check for pullback from recent high
            if current_price < max_price:
                retracement = (max_price - current_price) / max_price
                if retracement >= self.retracement_threshold:
                    signal.type = PullbackType.PRICE_RETRACEMENT
                    signal.strength = min(1.0, retracement / self.retracement_threshold)
                    signal.confidence = min(0.8, signal.strength * 1.2)
                    self.pullback_detections += 1

        # Volume spike confirmation
        if signal.type != PullbackType.NONE and symbol in self.market_data_history:
            recent_volumes = [d["volume"] for d in self.market_data_history[symbol][-20:]]
            if recent_volumes:
                avg_volume = sum(recent_volumes) / len(recent_volumes)
                if current_volume > avg_volume * self.volume_multiplier:
                    signal.confidence = min(1.0, signal.confidence * 1.2)

        return signal

    def calculate_hedge_sizes(self, symbol: str, base_size: Decimal,
                            pullback_signal: PullbackSignal) -> Tuple[Decimal, Decimal]:
        """
        Calculate hedge position sizes based on pullback signal

        Args:
            symbol: Trading symbol
            base_size: Base position size
            pullback_signal: Pullback signal

        Returns:
            Tuple of (long_size, short_size)
        """
        # Apply pullback size increase
        if pullback_signal.type != PullbackType.NONE:
            adjusted_size = base_size * (Decimal('1') + self.pullback_size_increase)
            logger.info(f"📉 Pullback detected! Increasing position size by {self.pullback_size_increase:.2%}")
        else:
            adjusted_size = base_size

        # Calculate hedge ratio based on signal strength
        hedge_ratio = self.max_hedge_ratio * Decimal(str(pullback_signal.strength))

        # Determine position sizes
        if pullback_signal.type in [PullbackType.RSI_OVERSOLD, PullbackType.PRICE_RETRACEMENT]:
            # Oversold signal - go long with hedge
            long_size = adjusted_size
            short_size = adjusted_size * hedge_ratio
        elif pullback_signal.type == PullbackType.RSI_OVERBOUGHT:
            # Overbought signal - go short with hedge
            short_size = adjusted_size
            long_size = adjusted_size * hedge_ratio
        else:
            # Neutral - balanced hedge
            long_size = adjusted_size
            short_size = adjusted_size * self.max_hedge_ratio

        return long_size, short_size

    async def execute_hedge_position(self, symbol: str, long_size: Decimal,
                                   short_size: Decimal, long_price: Decimal,
                                   short_price: Decimal) -> Optional[HedgePosition]:
        """
        Execute a hedge position with real-time P&L tracking

        Args:
            symbol: Trading symbol
            long_size: Long position size
            short_size: Short position size
            long_price: Long entry price
            short_price: Short entry price

        Returns:
            Created hedge position
        """
        if not self.hedge_enabled:
            logger.warning("⚠️ Hedge trading is disabled")
            return None

        if symbol in self.active_hedges:
            logger.warning(f"⚠️ Hedge position already exists for {symbol}")
            return None

        # Create hedge position
        position = HedgePosition(
            symbol=symbol,
            long_size=long_size,
            short_size=short_size,
            long_entry_price=long_price,
            short_entry_price=short_price,
            timestamp=time.time()
        )

        # Add to active hedges
        self.active_hedges[symbol] = position

        # Add to real-time P&L tracker
        self.pnl_tracker.add_position(position)

        logger.info(f"🔄 Hedge position opened for {symbol}")
        logger.info(f"   Long: {long_size} @ {long_price}")
        logger.info(f"   Short: {short_size} @ {short_price}")
        logger.info(f"   Hedge ratio: {((short_size / long_size) * 100):.2f}%")

        return position

    async def close_hedge_position(self, symbol: str) -> Optional[Decimal]:
        """
        Close hedge position and return P&L

        Args:
            symbol: Symbol to close

        Returns:
            Realized P&L
        """
        if symbol not in self.active_hedges:
            logger.warning(f"⚠️ No active hedge position for {symbol}")
            return None

        position = self.active_hedges[symbol]

        # Get final P&L from tracker
        pnl_data = self.pnl_tracker.remove_position(symbol)
        realized_pnl = pnl_data.total_pnl if pnl_data else Decimal('0')

        # Update statistics
        self.total_pnl += realized_pnl
        if realized_pnl > 0:
            self.successful_pullbacks += 1

        # Remove from active hedges
        del self.active_hedges[symbol]

        # Unsubscribe from WebSocket updates if no more positions
        if self._websocket_manager and symbol in self._subscribed_symbols:
            # Check if any other positions need this symbol
            if symbol not in self.active_hedges:
                self._subscribed_symbols.discard(symbol)
                logger.info(f"📊 Unsubscribed from {symbol} updates")

        logger.info(f"✅ Hedge position closed for {symbol}")
        logger.info(f"   P&L: {realized_pnl}")
        logger.info(f"   Success rate: {self.successful_pullbacks}/{self.pullback_detections}")

        return realized_pnl

    def get_hedge_status(self, symbol: str) -> Dict[str, Any]:
        """
        Get status of hedge position

        Args:
            symbol: Trading symbol

        Returns:
            Position status
        """
        if symbol not in self.active_hedges:
            return {"status": "no_hedge"}

        position = self.active_hedges[symbol]
        pnl_data = self.pnl_tracker.get_pnl(symbol)

        status = {
            "status": "active",
            "symbol": symbol,
            "long_size": float(position.long_size),
            "short_size": float(position.short_size),
            "long_entry": float(position.long_entry_price),
            "short_entry": float(position.short_entry_price),
            "hedge_ratio": float((position.short_size / position.long_size) * 100),
            "duration": time.time() - position.timestamp
        }

        if pnl_data:
            status.update({
                "current_price": float(pnl_data.last_price),
                "long_pnl": float(pnl_data.long_pnl),
                "short_pnl": float(pnl_data.short_pnl),
                "total_pnl": float(pnl_data.total_pnl),
                "pnl_pct": float(pnl_data.unrealized_pnl_pct),
                "last_update": pnl_data.last_update
            })

        return status

    def get_realtime_pnl(self, symbol: str) -> Optional[RealtimePnL]:
        """
        Get real-time P&L for a symbol

        Args:
            symbol: Trading symbol

        Returns:
            Real-time P&L data
        """
        return self.pnl_tracker.get_pnl(symbol)

    def get_all_realtime_pnl(self) -> Dict[str, RealtimePnL]:
        """
        Get real-time P&L for all positions

        Returns:
            Dictionary of all real-time P&L
        """
        return self.pnl_tracker.get_all_pnl()

    def get_total_realtime_pnl(self) -> Dict[str, Any]:
        """
        Get total real-time P&L across all positions

        Returns:
            Total P&L summary
        """
        return self.pnl_tracker.get_total_pnl()

    def add_pnl_callback(self, callback):
        """
        Add callback for real-time P&L updates

        Args:
            callback: Callback function
        """
        self.pnl_tracker.add_pnl_callback(callback)

    def get_performance_summary(self) -> Dict[str, Any]:
        """
        Get performance summary

        Returns:
            Performance summary
        """
        pnl_summary = self.pnl_tracker.get_total_pnl()

        return {
            "total_pnl": float(self.total_pnl),
            "pullback_detections": self.pullback_detections,
            "successful_pullbacks": self.successful_pullbacks,
            "win_rate": (self.successful_pullbacks / max(1, self.pullback_detections)) * 100,
            "active_hedges": len(self.active_hedges),
            "realtime_pnl": pnl_summary,
            "pnl_stats": self.pnl_tracker.get_performance_stats()
        }
