#!/usr/bin/env python3
"""
Hedge Trading Manager for FATDOG V2
===================================

Implements hedge mode trading with pullback detection and dynamic position sizing.
- Simultaneous long/short positions in hedge mode
- 25% increased position size during pullbacks
- RSI and price-based pullback detection
- Integration with existing grid reversal engine
"""

import asyncio
import logging
from decimal import Decimal
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
from enum import Enum
import time
import numpy as np
from collections import deque

logger = logging.getLogger(__name__)

class PullbackType(Enum):
    """Types of pullback detection"""
    NONE = "none"
    RSI_OVERSOLD = "rsi_oversold"
    RSI_OVERBOUGHT = "rsi_overbought"
    PRICE_RETRACEMENT = "price_retracement"
    VOLUME_SPIKE = "volume_spike"

@dataclass
class HedgePosition:
    """Represents a hedge position pair"""
    symbol: str
    long_size: Decimal
    short_size: Decimal
    long_entry: Decimal
    short_entry: Decimal
    pullback_multiplier: Decimal
    timestamp: float

    @property
    def net_exposure(self) -> Decimal:
        """Calculate net exposure (long - short)"""
        return self.long_size - self.short_size

    @property
    def hedge_ratio(self) -> float:
        """Calculate hedge ratio (0-1, where 1 is fully hedged)"""
        total = abs(self.long_size) + abs(self.short_size)
        if total == 0:
            return 0.0
        return float(min(abs(self.long_size), abs(self.short_size)) / total)

@dataclass
class PullbackSignal:
    """Represents a pullback detection signal"""
    type: PullbackType
    strength: float  # 0-1, higher = stronger pullback
    confidence: float  # 0-1, higher = more reliable
    price: Decimal
    timestamp: float

class HedgeTradingManager:
    """
    Manages hedge mode trading with pullback detection
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize hedge trading manager

        Args:
            config: Configuration dictionary with hedge settings
        """
        self.config = config

        # Hedge mode settings
        self.hedge_enabled = config.get("hedge_enabled", True)
        self.pullback_size_increase = Decimal(str(config.get("pullback_size_increase", 0.25)))  # 25%
        self.max_hedge_ratio = config.get("max_hedge_ratio", 0.8)  # Max 80% hedge

        # Pullback detection settings
        self.rsi_period = config.get("rsi_period", 14)
        self.rsi_oversold = config.get("rsi_oversold", 30)
        self.rsi_overbought = config.get("rsi_overbought", 70)
        self.retracement_threshold = Decimal(str(config.get("retracement_threshold", 0.02)))  # 2%
        self.volume_multiplier = config.get("volume_multiplier", 1.5)

        # Position tracking
        self.active_hedges: Dict[str, HedgePosition] = {}
        self.price_history: Dict[str, deque] = {}
        self.volume_history: Dict[str, deque] = {}

        # Performance tracking
        self.hedge_pnl = Decimal('0')
        self.pullback_count = 0
        self.successful_pullbacks = 0

        logger.info("🔄 Hedge Trading Manager initialized")
        logger.info(f"⚙️ Pullback size increase: {self.pullback_size_increase * 100}%")
        logger.info(f"📊 RSI settings: {self.rsi_oversold}/{self.rsi_overbought}")
        logger.info(f"🎯 Retracement threshold: {self.retracement_threshold * 100}%")

    def detect_pullback(self, symbol: str, current_price: Decimal,
                       current_volume: float, rsi: float) -> PullbackSignal:
        """
        Detect pullback conditions using multiple indicators

        Args:
            symbol: Trading symbol
            current_price: Current market price
            current_volume: Current trading volume
            rsi: Current RSI value

        Returns:
            PullbackSignal with detected pullback information
        """
        signals = []

        # RSI-based pullback detection
        if rsi <= self.rsi_oversold:
            strength = (self.rsi_oversold - rsi) / self.rsi_oversold
            signals.append(PullbackSignal(
                type=PullbackType.RSI_OVERSOLD,
                strength=min(strength, 1.0),
                confidence=0.8,
                price=current_price,
                timestamp=time.time()
            ))
        elif rsi >= self.rsi_overbought:
            strength = (rsi - self.rsi_overbought) / (100 - self.rsi_overbought)
            signals.append(PullbackSignal(
                type=PullbackType.RSI_OVERBOUGHT,
                strength=min(strength, 1.0),
                confidence=0.8,
                price=current_price,
                timestamp=time.time()
            ))

        # Price retracement detection
        if symbol in self.price_history and len(self.price_history[symbol]) >= 20:
            prices = list(self.price_history[symbol])
            recent_high = max(prices[-10:])
            recent_low = min(prices[-10:])
            current_level = float(current_price)

            # Check for pullback from high
            if recent_high > 0:
                retracement = (recent_high - current_level) / recent_high
                if retracement >= float(self.retracement_threshold):
                    strength = min(retracement / float(self.retracement_threshold), 1.0)
                    signals.append(PullbackSignal(
                        type=PullbackType.PRICE_RETRACEMENT,
                        strength=strength,
                        confidence=0.7,
                        price=current_price,
                        timestamp=time.time()
                    ))

            # Check for pullback from low (upside)
            if recent_low > 0:
                retracement = (current_level - recent_low) / recent_low
                if retracement >= float(self.retracement_threshold):
                    strength = min(retracement / float(self.retracement_threshold), 1.0)
                    signals.append(PullbackSignal(
                        type=PullbackType.PRICE_RETRACEMENT,
                        strength=strength,
                        confidence=0.7,
                        price=current_price,
                        timestamp=time.time()
                    ))

        # Volume spike detection
        if symbol in self.volume_history and len(self.volume_history[symbol]) >= 20:
            avg_volume = np.mean(list(self.volume_history[symbol])[-20:])
            if current_volume > avg_volume * self.volume_multiplier:
                strength = min(current_volume / (avg_volume * self.volume_multiplier), 1.0)
                signals.append(PullbackSignal(
                    type=PullbackType.VOLUME_SPIKE,
                    strength=strength,
                    confidence=0.6,
                    price=current_price,
                    timestamp=time.time()
                ))

        # Return strongest signal
        if signals:
            return max(signals, key=lambda s: s.strength * s.confidence)

        return PullbackSignal(
            type=PullbackType.NONE,
            strength=0.0,
            confidence=0.0,
            price=current_price,
            timestamp=time.time()
        )

    def calculate_hedge_sizes(self, symbol: str, base_size: Decimal,
                            pullback_signal: PullbackSignal) -> Tuple[Decimal, Decimal]:
        """
        Calculate optimal long and short position sizes for hedge

        Args:
            symbol: Trading symbol
            base_size: Base position size
            pullback_signal: Detected pullback signal

        Returns:
            Tuple of (long_size, short_size)
        """
        # Apply pullback multiplier if detected
        if pullback_signal.type != PullbackType.NONE:
            multiplier = Decimal('1') + self.pullback_size_increase
            self.pullback_count += 1
            logger.info(f"📉 Pullback detected! Increasing position size by {self.pullback_size_increase * 100}%")
        else:
            multiplier = Decimal('1')

        # Calculate adjusted base size
        adjusted_size = base_size * multiplier

        # Determine hedge direction based on pullback type
        if pullback_signal.type == PullbackType.RSI_OVERSOLD or \
           (pullback_signal.type == PullbackType.PRICE_RETRACEMENT and pullback_signal.strength > 0.5):
            # Oversold/Downward pullback - favor long
            long_size = adjusted_size
            short_size = adjusted_size * Decimal(str(self.max_hedge_ratio))
        elif pullback_signal.type == PullbackType.RSI_OVERBOUGHT or \
             (pullback_signal.type == PullbackType.PRICE_RETRACEMENT and pullback_signal.strength <= 0.5):
            # Overbought/Upward pullback - favor short
            short_size = adjusted_size
            long_size = adjusted_size * Decimal(str(self.max_hedge_ratio))
        else:
            # Neutral - balanced hedge
            long_size = short_size = adjusted_size

        return long_size, short_size

    async def execute_hedge_position(self, symbol: str, long_size: Decimal,
                                   short_size: Decimal, long_price: Decimal,
                                   short_price: Decimal) -> HedgePosition:
        """
        Execute hedge position (placeholder for actual trading logic)

        Args:
            symbol: Trading symbol
            long_size: Long position size
            short_size: Short position size
            long_price: Long entry price
            short_price: Short entry price

        Returns:
            Created HedgePosition
        """
        # This would integrate with the actual trading executor
        # For now, create the position object
        hedge = HedgePosition(
            symbol=symbol,
            long_size=long_size,
            short_size=short_size,
            long_entry=long_price,
            short_entry=short_price,
            pullback_multiplier=Decimal('1') + self.pullback_size_increase,
            timestamp=time.time()
        )

        self.active_hedges[symbol] = hedge
        logger.info(f"🔄 Hedge position opened for {symbol}")
        logger.info(f"   Long: {long_size} @ {long_price}")
        logger.info(f"   Short: {short_size} @ {short_price}")
        logger.info(f"   Hedge ratio: {hedge.hedge_ratio:.2%}")

        return hedge

    def update_market_data(self, symbol: str, price: Decimal, volume: float):
        """
        Update price and volume history for analysis

        Args:
            symbol: Trading symbol
            price: Current price
            volume: Current volume
        """
        # Initialize deques if needed
        if symbol not in self.price_history:
            self.price_history[symbol] = deque(maxlen=100)
        if symbol not in self.volume_history:
            self.volume_history[symbol] = deque(maxlen=100)

        # Add new data
        self.price_history[symbol].append(float(price))
        self.volume_history[symbol].append(volume)

    async def close_hedge_position(self, symbol: str) -> Optional[Decimal]:
        """
        Close hedge position and return P&L

        Args:
            symbol: Symbol to close

        Returns:
            Realized P&L from hedge position
        """
        if symbol not in self.active_hedges:
            logger.warning(f"⚠️ No active hedge position for {symbol}")
            return None

        hedge = self.active_hedges[symbol]

        # This would calculate actual P&L from closing positions
        # For now, return placeholder
        pnl = Decimal('0')  # Placeholder

        # Track performance
        if pnl > 0:
            self.successful_pullbacks += 1

        self.hedge_pnl += pnl

        # Remove from active positions
        del self.active_hedges[symbol]

        logger.info(f"✅ Hedge position closed for {symbol}")
        logger.info(f"   P&L: {pnl}")
        logger.info(f"   Success rate: {self.successful_pullbacks}/{self.pullback_count}")

        return pnl

    def get_hedge_status(self, symbol: str) -> Dict[str, Any]:
        """
        Get current hedge status for a symbol

        Args:
            symbol: Trading symbol

        Returns:
            Status dictionary with hedge information
        """
        if symbol not in self.active_hedges:
            return {"status": "no_hedge", "message": "No active hedge position"}

        hedge = self.active_hedges[symbol]
        return {
            "status": "active",
            "symbol": hedge.symbol,
            "long_size": float(hedge.long_size),
            "short_size": float(hedge.short_size),
            "net_exposure": float(hedge.net_exposure),
            "hedge_ratio": hedge.hedge_ratio,
            "pullback_multiplier": float(hedge.pullback_multiplier),
            "duration": time.time() - hedge.timestamp
        }

    def get_performance_summary(self) -> Dict[str, Any]:
        """
        Get overall performance summary

        Returns:
            Performance metrics dictionary
        """
        win_rate = self.successful_pullbacks / max(self.pullback_count, 1)

        return {
            "total_pnl": float(self.hedge_pnl),
            "pullback_detections": self.pullback_count,
            "successful_pullbacks": self.successful_pullbacks,
            "win_rate": win_rate,
            "active_hedges": len(self.active_hedges),
            "average_hedge_ratio": np.mean([h.hedge_ratio for h in self.active_hedges.values()]) if self.active_hedges else 0.0
        }
