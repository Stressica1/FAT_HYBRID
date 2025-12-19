#!/usr/bin/env python3
"""
Signal Confidence Decay Manager - Clean Working Version
======================================================

Reduces signal confidence as time passes since signal generation.
Prevents trading on stale signals and improves win rate.
"""

import time
import logging
from datetime import datetime, timedelta
from typing import Dict, Optional, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class SignalInfo:
    """Track signal information with timestamp."""

    signal_id: str
    symbol: str
    direction: str
    initial_confidence: float
    timestamp: float
    half_life_minutes: float
    min_confidence: float


class SignalDecayManager:
    """
    Manages signal confidence decay over time.

    Uses exponential decay with configurable half-life.
    """

    def __init__(
        self,
        default_half_life_minutes: float = 30.0,
        default_min_confidence: float = 50.0,
    ):
        self.default_half_life = default_half_life_minutes * 60  # Convert to seconds
        self.default_min_confidence = default_min_confidence
        self.active_signals: Dict[str, SignalInfo] = {}

    def register_signal(
        self,
        signal_id: str,
        symbol: str,
        direction: str,
        initial_confidence: float,
        half_life_minutes: Optional[float] = None,
        min_confidence: Optional[float] = None,
    ) -> None:
        """Register a new signal for decay tracking."""
        signal = SignalInfo(
            signal_id=signal_id,
            symbol=symbol,
            direction=direction,
            initial_confidence=initial_confidence,
            timestamp=time.time(),
            half_life_minutes=half_life_minutes or self.default_half_life / 60,
            min_confidence=min_confidence or self.default_min_confidence,
        )

        self.active_signals[signal_id] = signal
        logger.debug(
            f"📉 Registered signal {signal_id} for {symbol} with {initial_confidence:.1f}% confidence"
        )

    def calculate_decayed_confidence(self, signal_id: str) -> Optional[float]:
        """
        Calculate current confidence after decay.

        Args:
            signal_id: Unique signal identifier

        Returns:
            Current confidence or None if signal not found
        """
        if signal_id not in self.active_signals:
            return None

        signal = self.active_signals[signal_id]
        current_time = time.time()
        age_seconds = current_time - signal.timestamp

        # Exponential decay formula
        decay_factor = 2 ** (-age_seconds / (signal.half_life_minutes * 60))
        current_confidence = signal.initial_confidence * decay_factor

        logger.debug(
            f"📉 Signal {signal_id}: {signal.initial_confidence:.1f}% → {current_confidence:.1f}% "
            f"(age: {age_seconds/60:.1f}min)"
        )

        return current_confidence

    def should_trade_signal(
        self,
        signal_id: str,
        min_confidence: Optional[float] = None,
    ) -> bool:
        """
        Check if signal is still valid for trading.

        Args:
            signal_id: Unique signal identifier
            min_confidence: Override minimum confidence threshold

        Returns:
            True if signal should be traded
        """
        current_confidence = self.calculate_decayed_confidence(signal_id)

        if current_confidence is None:
            logger.warning(f"📉 Signal {signal_id} not found")
            return False

        threshold = min_confidence or self.default_min_confidence

        if current_confidence < threshold:
            logger.info(
                f"📉 Signal {signal_id} expired: {current_confidence:.1f}% < {threshold:.1f}%"
            )
            return False

        return True

    def get_signal_strength(self, signal_id: str) -> Dict[str, Any]:
        """
        Get comprehensive signal strength information.

        Args:
            signal_id: Unique signal identifier

        Returns:
            Signal strength information
        """
        if signal_id not in self.active_signals:
            return {"error": "Signal not found"}

        signal = self.active_signals[signal_id]
        current_confidence = self.calculate_decayed_confidence(signal_id)

        if current_confidence is None:
            return {"error": "Failed to calculate confidence"}

        age_seconds = time.time() - signal.timestamp
        strength_ratio = current_confidence / signal.initial_confidence

        return {
            "signal_id": signal.signal_id,
            "symbol": signal.symbol,
            "direction": signal.direction,
            "initial_confidence": signal.initial_confidence,
            "current_confidence": current_confidence,
            "strength_ratio": strength_ratio,
            "age_minutes": age_seconds / 60,
            "is_tradeable": current_confidence >= signal.min_confidence,
        }

    def cleanup_expired_signals(self, max_age_hours: float = 24.0) -> int:
        """
        Remove old expired signals to prevent memory buildup.

        Args:
            max_age_hours: Maximum age before cleanup

        Returns:
            Number of signals cleaned up
        """
        try:
            current_time = time.time()
            max_age_seconds = max_age_hours * 3600

            expired_signals = [
                signal_id
                for signal_id, signal in self.active_signals.items()
                if current_time - signal.timestamp > max_age_seconds
            ]

            for signal_id in expired_signals:
                del self.active_signals[signal_id]

            if expired_signals:
                logger.info(f"🧹 Cleaned up {len(expired_signals)} expired signals")

            return len(expired_signals)

        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
            return 0

    def get_active_signals_summary(self) -> Dict[str, Any]:
        """Get summary of all active signals."""
        if not self.active_signals:
            return {"total": 0, "tradeable": 0, "expired": 0}

        tradeable = 0
        expired = 0

        for signal_id, signal in self.active_signals.items():
            current_confidence = self.calculate_decayed_confidence(signal_id)
            if current_confidence and current_confidence >= signal.min_confidence:
                tradeable += 1
            else:
                expired += 1

        return {
            "total": len(self.active_signals),
            "tradeable": tradeable,
            "expired": expired,
        }


# Global instance
_signal_decay_manager = None


def get_signal_decay_manager() -> SignalDecayManager:
    """Get or create global signal decay manager."""
    global _signal_decay_manager
    if _signal_decay_manager is None:
        _signal_decay_manager = SignalDecayManager()
    return _signal_decay_manager


# Convenience functions
def register_signal(
    signal_id: str,
    symbol: str,
    direction: str,
    confidence: float,
    half_life_minutes: float = 30.0,
) -> None:
    """Register a signal for decay tracking."""
    manager = get_signal_decay_manager()
    manager.register_signal(signal_id, symbol, direction, confidence, half_life_minutes)


def is_signal_tradeable(signal_id: str, min_confidence: float = 50.0) -> bool:
    """Check if signal is still tradeable."""
    manager = get_signal_decay_manager()
    return manager.should_trade_signal(signal_id, min_confidence)


def get_signal_current_confidence(signal_id: str) -> Optional[float]:
    """Get current confidence of a signal."""
    manager = get_signal_decay_manager()
    return manager.calculate_decayed_confidence(signal_id)


# Test function
async def test_signal_decay():
    """Test signal decay functionality."""
    manager = SignalDecayManager(half_life_minutes=30.0)

    # Register test signal
    signal_id = "TEST_BTC_LONG"
    manager.register_signal(signal_id, "BTCUSDT", "LONG", 80.0)

    # Test immediate confidence
    confidence = manager.calculate_decayed_confidence(signal_id)
    assert confidence is not None
    assert abs(confidence - 80.0) < 0.1, f"Expected ~80.0, got {confidence}"

    # Test tradeability
    assert manager.should_trade_signal(signal_id, 50.0) == True
    assert manager.should_trade_signal(signal_id, 90.0) == False

    print("✅ Signal decay manager test passed")
    return True


if __name__ == "__main__":
    import asyncio

    asyncio.run(test_signal_decay())
