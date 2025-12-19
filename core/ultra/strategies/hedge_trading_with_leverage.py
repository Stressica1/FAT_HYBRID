#!/usr/bin/env python3
"""
Enhanced Hedge Trading with Dynamic Leverage
===========================================

Integrates LeverageManager for dynamic leverage sizing based on confidence scores.
Filters for 25x+ leverage pairs and adjusts position sizing accordingly.
"""

import asyncio
import logging
from decimal import Decimal
from typing import Dict, List, Optional, Tuple, Any
import time
from dataclasses import dataclass, field
from enum import Enum

from .hedge_trading_manager import HedgePosition, PullbackSignal, PullbackType
from ..utils.leverage_manager import LeverageManager

logger = logging.getLogger(__name__)

@dataclass
class EnhancedHedgePosition:
    """Enhanced hedge position with leverage information"""
    symbol: str
    long_size: Decimal
    short_size: Decimal
    long_entry_price: Decimal
    short_entry_price: Decimal
    timestamp: float
    leverage: float
    min_leverage: float
    max_leverage: float
    confidence_score: float
    pnl_tracker: Optional[Any] = None

class HedgeTradingManagerWithLeverage:
    """
    Enhanced hedge trading manager with dynamic leverage sizing
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize enhanced hedge trading manager

        Args:
            config: Configuration dictionary
        """
        self.config = config

        # Initialize leverage manager
        self.leverage_manager = LeverageManager(config.get("leverage", {}))

        # Hedge settings
        self.hedge_enabled = config.get("hedge_enabled", True)
        self.pullback_size_increase = Decimal(str(config.get("pullback_size_increase", 0.25)))
        self.max_hedge_ratio = Decimal(str(config.get("max_hedge_ratio", 0.8)))

        # Leverage settings
        self.use_dynamic_leverage = config.get("use_dynamic_leverage", True)
        self.confidence_threshold = config.get("confidence_threshold", 0.6)
        self.max_leverage_cap = config.get("max_leverage_cap", 125)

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
        self.active_hedges: Dict[str, EnhancedHedgePosition] = {}

        # Performance tracking
        self.pullback_detections = 0
        self.successful_pullbacks = 0
        self.total_pnl = Decimal('0')

        # WebSocket integration
        self._websocket_manager = None
        self._subscribed_symbols = set()

        logger.info("🔄 Enhanced Hedge Trading Manager with Leverage initialized")
        logger.info(f"⚙️ Dynamic leverage: {self.use_dynamic_leverage}")
        logger.info(f"📊 Confidence threshold: {self.confidence_threshold}")
        logger.info(f"⚡ Max leverage cap: {self.max_leverage_cap}x")

    async def initialize(self):
        """Initialize the manager by fetching leverage data"""
        logger.info("🔄 Initializing leverage manager...")
        await self.leverage_manager.fetch_leverage_limits()

        # Log statistics
        stats = self.leverage_manager.get_leverage_stats()
        logger.info(f"📊 Leverage stats: {stats}")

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
                # Update P&L if tracker is available
                position = self.active_hedges[symbol]
                if position.pnl_tracker:
                    position.pnl_tracker.update_price(symbol, price)

    def is_symbol_eligible(self, symbol: str) -> bool:
        """
        Check if symbol is eligible for hedge trading (25x+ leverage)

        Args:
            symbol: Trading symbol

        Returns:
            True if eligible
        """
        return self.leverage_manager.is_symbol_eligible(symbol)

    def get_eligible_symbols(self) -> List[str]:
        """
        Get list of symbols eligible for hedge trading

        Returns:
            List of eligible symbols
        """
        return self.leverage_manager.get_filtered_symbols()

    def calculate_dynamic_leverage(self, symbol: str, confidence: float) -> float:
        """
        Calculate dynamic leverage based on confidence score

        Args:
            symbol: Trading symbol
            confidence: Confidence score (0-1)

        Returns:
            Calculated leverage
        """
        if not self.use_dynamic_leverage:
            # Use minimum leverage
            leverage_info = self.leverage_manager.get_leverage_info(symbol)
            return leverage_info.min_leverage if leverage_info else 10

        # Apply confidence threshold
        if confidence < self.confidence_threshold:
            # Use minimum leverage for low confidence
            leverage_info = self.leverage_manager.get_leverage_info(symbol)
            return leverage_info.min_leverage if leverage_info else 10

        # Calculate dynamic leverage
        leverage = self.leverage_manager.calculate_dynamic_leverage(
            symbol,
            confidence,
            min_leverage=10,
            max_leverage=self.max_leverage_cap
        )

        return leverage

    def calculate_position_sizes_with_leverage(self, symbol: str, base_size: Decimal,
                                            pullback_signal: PullbackSignal,
                                            confidence: float) -> Tuple[Decimal, Decimal, float]:
        """
        Calculate position sizes with dynamic leverage

        Args:
            symbol: Trading symbol
            base_size: Base position size
            pullback_signal: Pullback signal
            confidence: Confidence score

        Returns:
            Tuple of (long_size, short_size, leverage)
        """
        # Calculate dynamic leverage
        leverage = self.calculate_dynamic_leverage(symbol, confidence)

        # Apply leverage to base size
        leveraged_size = base_size * Decimal(str(leverage))

        # Apply pullback size increase
        if pullback_signal.type != PullbackType.NONE:
            adjusted_size = leveraged_size * (Decimal('1') + self.pullback_size_increase)
            logger.info(f"📉 Pullback detected! Increasing position size by {self.pullback_size_increase:.2%}")
        else:
            adjusted_size = leveraged_size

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

        logger.info(f"📊 Position sizing for {symbol}:")
        logger.info(f"   Leverage: {leverage:.2f}x (confidence: {confidence:.2f})")
        logger.info(f"   Long size: {long_size}")
        logger.info(f"   Short size: {short_size}")

        return long_size, short_size, leverage

    async def execute_hedge_with_leverage(self, symbol: str, long_size: Decimal,
                                        short_size: Decimal, long_price: Decimal,
                                        short_price: Decimal, leverage: float,
                                        confidence: float) -> Optional[EnhancedHedgePosition]:
        """
        Execute a hedge position with leverage information

        Args:
            symbol: Trading symbol
            long_size: Long position size
            short_size: Short position size
            long_price: Long entry price
            short_price: Short entry price
            leverage: Applied leverage
            confidence: Confidence score

        Returns:
            Created enhanced hedge position
        """
        if not self.hedge_enabled:
            logger.warning("⚠️ Hedge trading is disabled")
            return None

        if symbol in self.active_hedges:
            logger.warning(f"⚠️ Hedge position already exists for {symbol}")
            return None

        # Get leverage info
        leverage_info = self.leverage_manager.get_leverage_info(symbol)
        min_lev = leverage_info.min_leverage if leverage_info else 10
        max_lev = leverage_info.max_leverage if leverage_info else 125

        # Create enhanced hedge position
        position = EnhancedHedgePosition(
            symbol=symbol,
            long_size=long_size,
            short_size=short_size,
            long_entry_price=long_price,
            short_entry_price=short_price,
            timestamp=time.time(),
            leverage=leverage,
            min_leverage=min_lev,
            max_leverage=max_lev,
            confidence_score=confidence
        )

        # Add to active hedges
        self.active_hedges[symbol] = position

        # Subscribe to WebSocket updates
        if self._websocket_manager and symbol not in self._subscribed_symbols:
            asyncio.create_task(self._subscribe_to_symbol(symbol))

        logger.info(f"🔄 Enhanced hedge position opened for {symbol}")
        logger.info(f"   Long: {long_size} @ {long_price}")
        logger.info(f"   Short: {short_size} @ {short_price}")
        logger.info(f"   Leverage: {leverage:.2f}x (min: {min_lev}x, max: {max_lev}x)")
        logger.info(f"   Confidence: {confidence:.2f}")
        logger.info(f"   Hedge ratio: {((short_size / long_size) * 100):.2f}%")

        return position

    async def analyze_and_execute_with_leverage(self, symbol: str, market_data: Dict,
                                              rsi: float, confidence: float) -> Dict[str, Any]:
        """
        Analyze market and execute hedge with dynamic leverage

        Args:
            symbol: Trading symbol
            market_data: Market data dictionary
            rsi: RSI value
            confidence: Confidence score

        Returns:
            Execution result
        """
        # Check symbol eligibility
        if not self.is_symbol_eligible(symbol):
            return {
                "action": "no_action",
                "reason": f"Symbol {symbol} does not meet minimum leverage requirement",
                "min_required_leverage": self.leverage_manager.min_required_leverage
            }

        # Update market data
        price = Decimal(str(market_data.get("price", 0)))
        volume = market_data.get("volume", 0)
        self.update_market_data(symbol, price, volume)

        # Detect pullback
        pullback_signal = self.detect_pullback(symbol, price, volume, rsi)

        if pullback_signal.type == PullbackType.NONE:
            return {
                "action": "no_action",
                "reason": "No pullback signal detected",
                "symbol": symbol
            }

        # Calculate position sizes with leverage
        base_size = Decimal(str(self.config.get("default_position_size", 1000)))
        long_size, short_size, leverage = self.calculate_position_sizes_with_leverage(
            symbol, base_size, pullback_signal, confidence
        )

        # Execute hedge
        position = await self.execute_hedge_with_leverage(
            symbol, long_size, short_size, price, price, leverage, confidence
        )

        if position:
            return {
                "action": "hedge_executed",
                "symbol": symbol,
                "pullback_type": pullback_signal.type.value,
                "leverage": leverage,
                "confidence": confidence,
                "long_size": float(long_size),
                "short_size": float(short_size)
            }
        else:
            return {
                "action": "no_action",
                "reason": "Failed to execute hedge position",
                "symbol": symbol
            }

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

    async def _subscribe_to_symbol(self, symbol: str):
        """
        Subscribe to WebSocket updates for a symbol

        Args:
            symbol: Symbol to subscribe to
        """
        if self._websocket_manager:
            try:
                # Subscribe to ticker for real-time price updates
                if hasattr(self._websocket_manager, 'subscribe_ticker'):
                    await self._websocket_manager.subscribe_ticker(symbol)
                    self._subscribed_symbols.add(symbol)
                    logger.info(f"📊 Subscribed to real-time updates for {symbol}")
            except Exception as e:
                logger.error(f"❌ Failed to subscribe to {symbol}: {e}")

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

        # Calculate realized P&L (simplified)
        # In production, this would use actual exit prices
        realized_pnl = Decimal('0')  # Placeholder

        # Update statistics
        self.total_pnl += realized_pnl
        if realized_pnl > 0:
            self.successful_pullbacks += 1

        # Remove from active hedges
        del self.active_hedges[symbol]

        # Unsubscribe from WebSocket updates
        if symbol in self._subscribed_symbols:
            self._subscribed_symbols.discard(symbol)
            logger.info(f"📊 Unsubscribed from {symbol} updates")

        logger.info(f"✅ Enhanced hedge position closed for {symbol}")
        logger.info(f"   Leverage used: {position.leverage:.2f}x")
        logger.info(f"   Confidence score: {position.confidence_score:.2f}")
        logger.info(f"   P&L: {realized_pnl}")

        return realized_pnl

    def get_hedge_status(self, symbol: str) -> Dict[str, Any]:
        """
        Get status of enhanced hedge position

        Args:
            symbol: Trading symbol

        Returns:
            Position status with leverage info
        """
        if symbol not in self.active_hedges:
            return {"status": "no_hedge"}

        position = self.active_hedges[symbol]

        return {
            "status": "active",
            "symbol": symbol,
            "long_size": float(position.long_size),
            "short_size": float(position.short_size),
            "long_entry": float(position.long_entry_price),
            "short_entry": float(position.short_entry_price),
            "hedge_ratio": float((position.short_size / position.long_size) * 100),
            "leverage": position.leverage,
            "min_leverage": position.min_leverage,
            "max_leverage": position.max_leverage,
            "confidence_score": position.confidence_score,
            "duration": time.time() - position.timestamp
        }

    def get_leverage_summary(self) -> Dict[str, Any]:
        """
        Get leverage usage summary

        Returns:
            Leverage summary statistics
        """
        if not self.active_hedges:
            return {
                "active_positions": 0,
                "avg_leverage": 0,
                "max_leverage_used": 0,
                "total_exposure": 0
            }

        leverages = [pos.leverage for pos in self.active_hedges.values()]
        exposures = [
            float(pos.long_size * pos.long_entry_price + pos.short_size * pos.short_entry_price)
            for pos in self.active_hedges.values()
        ]

        return {
            "active_positions": len(self.active_hedges),
            "avg_leverage": sum(leverages) / len(leverages),
            "max_leverage_used": max(leverages),
            "min_leverage_used": min(leverages),
            "total_exposure": sum(exposures),
            "leverage_distribution": {
                "10-25x": len([l for l in leverages if l <= 25]),
                "26-50x": len([l for l in leverages if 25 < l <= 50]),
                "51-75x": len([l for l in leverages if 50 < l <= 75]),
                "75x+": len([l for l in leverages if l > 75])
            }
        }

    def get_performance_summary(self) -> Dict[str, Any]:
        """
        Get performance summary with leverage metrics

        Returns:
            Performance summary
        """
        leverage_summary = self.get_leverage_summary()

        return {
            "total_pnl": float(self.total_pnl),
            "pullback_detections": self.pullback_detections,
            "successful_pullbacks": self.successful_pullbacks,
            "win_rate": (self.successful_pullbacks / max(1, self.pullback_detections)) * 100,
            "active_hedges": len(self.active_hedges),
            "leverage_metrics": leverage_summary,
            "eligible_symbols": len(self.get_eligible_symbols())
        }
