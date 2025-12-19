#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
                    UNIFIED FATDOG MODELS
                 Signal, Position, and Regime Detection
═══════════════════════════════════════════════════════════════════════════════

This module contains all shared data models used across the FATDOG trading
system, extracted from both original platforms for unification.
"""

from dataclasses import dataclass, field
from typing import Dict, Any, Optional
from datetime import datetime
import time


@dataclass
class Signal:
    """
    Unified trading signal structure.

    Combines features from both FATDOG and ultra_simple_trader platforms.
    """

    symbol: str
    side: str  # 'BUY', 'SELL', or 'HOLD'
    strength: float  # Signal strength (0-100)
    price: float  # Target entry price
    quantity: float  # Position size in base currency
    reason: str  # Human-readable signal explanation

    # UltraTrader analysis metrics
    imbalance_score: float = 0.0
    wall_score: float = 0.0
    spread_toxicity: float = 0.0
    depth_gradient: float = 0.0
    vacuum_risk: float = 0.0
    composite_score: float = 0.0

    # FATDOG extensions
    confidence: float = 0.0  # Signal confidence (0.0-1.0)
    timestamp: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def position_key(self) -> str:
        """Generate unique position key for tracking."""
        return f"{self.symbol}_{self.side}_{int(self.timestamp)}"

    def is_valid(self) -> bool:
        """Check if signal is valid for execution."""
        return (
            self.symbol
            and self.side in ["BUY", "SELL"]
            and self.strength > 0
            and self.price > 0
            and self.quantity > 0
        )


@dataclass
class Position:
    """
    Unified position tracking structure.

    Combines position management from both platforms with enhanced features.
    """

    symbol: str
    side: str  # 'BUY' for long, 'SELL' for short
    quantity: float  # Current position size
    entry_price: float  # Average entry price
    entry_time: float  # Unix timestamp of entry

    # TP/SL/TSL tracking
    take_profit_price: Optional[float] = None
    stop_loss_price: Optional[float] = None
    trailing_stop_price: Optional[float] = None
    tpsl_attached: bool = False

    # Performance tracking
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    fees_paid: float = 0.0

    # FATDOG extensions
    leverage: float = 1.0
    margin_used: float = 0.0
    liquidation_price: Optional[float] = None
    funding_rate: float = 0.0

    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def position_key(self) -> str:
        """Generate unique position key for tracking."""
        return f"{self.symbol}_{self.side}_{int(self.entry_time)}"

    @property
    def pnl_percentage(self) -> float:
        """Calculate P&L as percentage of entry value."""
        if self.entry_price == 0 or self.quantity == 0:
            return 0.0
        entry_value = self.entry_price * self.quantity
        if entry_value == 0:
            return 0.0
        return (self.unrealized_pnl / entry_value) * 100

    @property
    def is_long(self) -> bool:
        """Check if position is long."""
        return self.side.upper() == "BUY"

    @property
    def is_short(self) -> bool:
        """Check if position is short."""
        return self.side.upper() == "SELL"

    @property
    def age_seconds(self) -> float:
        """Get position age in seconds."""
        return time.time() - self.entry_time

    def update_pnl(self, current_price: float) -> None:
        """Update unrealized P&L based on current price."""
        if self.quantity == 0:
            self.unrealized_pnl = 0.0
            return

        if self.is_long:
            # Long: P&L = (current_price - entry_price) * quantity
            price_diff = current_price - self.entry_price
        else:
            # Short: P&L = (entry_price - current_price) * quantity
            price_diff = self.entry_price - current_price

        self.unrealized_pnl = price_diff * self.quantity


class RegimeDetector:
    """
    Market regime detection for adaptive trading strategies.

    Extracted from ultra_simple_trader with enhancements.
    """

    # Regime constants
    TRENDING_BULL = "TRENDING_BULL"
    TRENDING_BEAR = "TRENDING_BEAR"
    RANGING = "RANGING"
    VOLATILE = "VOLATILE"
    CHOPPY = "CHOPPY"

    def __init__(self):
        self.price_history: list = []
        self.imbalance_history: list = []
        self.volatility_history: list = []
        self.current_regime = self.RANGING
        self.regime_confidence = 0.5
        self.last_update = 0.0

    def update(self, price: float, imbalance: float, spread: float) -> None:
        """Update regime detection with new data."""
        now = time.time()

        # Add to history (keep last 100 points)
        self.price_history.append(price)
        self.imbalance_history.append(imbalance)
        self.volatility_history.append(spread)

        # Trim history
        max_history = 100
        if len(self.price_history) > max_history:
            self.price_history = self.price_history[-max_history:]
            self.imbalance_history = self.imbalance_history[-max_history:]
            self.volatility_history = self.volatility_history[-max_history:]

        # Detect regime
        self._detect_regime()
        self.last_update = now

    def _detect_regime(self) -> None:
        """Detect current market regime based on price and orderbook data."""
        if len(self.price_history) < 20:
            self.current_regime = self.RANGING
            self.regime_confidence = 0.5
            return

        # Calculate price trend
        prices = self.price_history[-20:]
        price_change = (prices[-1] - prices[0]) / prices[0] if prices[0] > 0 else 0

        # Calculate volatility
        volatility = (
            sum(self.volatility_history[-10:]) / 10 if self.volatility_history else 0
        )

        # Calculate imbalance strength
        avg_imbalance = (
            sum(self.imbalance_history[-10:]) / 10 if self.imbalance_history else 0
        )

        # Regime logic
        if abs(price_change) > 0.03 and volatility > 0.001:
            # Strong trend with volatility
            if price_change > 0:
                self.current_regime = self.TRENDING_BULL
            else:
                self.current_regime = self.TRENDING_BEAR
            self.regime_confidence = 0.8

        elif volatility > 0.002:
            # High volatility without clear trend
            self.current_regime = self.VOLATILE
            self.regime_confidence = 0.7

        elif abs(price_change) < 0.005 and avg_imbalance < 0.1:
            # Low volatility and balanced orderbook
            self.current_regime = self.CHOPPY
            self.regime_confidence = 0.6

        else:
            # Default to ranging
            self.current_regime = self.RANGING
            self.regime_confidence = 0.5

    def get_regime_multipliers(self) -> Dict[str, float]:
        """Get position size and TP/SL multipliers for current regime."""
        multipliers = {
            "entry_threshold": 1.0,
            "tp_multiplier": 1.0,
            "sl_multiplier": 1.0,
            "tsl_activation": 0.02,
            "tsl_distance": 0.008,
            "position_size": 1.0,
        }

        if self.current_regime in [self.TRENDING_BULL, self.TRENDING_BEAR]:
            # Trending: Lower threshold, wider TP, larger positions
            multipliers["entry_threshold"] = 0.85
            multipliers["tp_multiplier"] = 1.5
            multipliers["sl_multiplier"] = 1.0
            multipliers["tsl_activation"] = 0.025
            multipliers["tsl_distance"] = 0.01
            multipliers["position_size"] = 1.2

        elif self.current_regime == self.VOLATILE:
            # Volatile: Higher threshold, wider TP, smaller positions
            multipliers["entry_threshold"] = 1.2
            multipliers["tp_multiplier"] = 1.8
            multipliers["sl_multiplier"] = 1.0
            multipliers["tsl_activation"] = 0.03
            multipliers["tsl_distance"] = 0.012
            multipliers["position_size"] = 0.7

        elif self.current_regime == self.CHOPPY:
            # Choppy: Very picky, small positions
            multipliers["entry_threshold"] = 1.5
            multipliers["tp_multiplier"] = 1.0
            multipliers["sl_multiplier"] = 1.0
            multipliers["tsl_activation"] = 0.02
            multipliers["tsl_distance"] = 0.008
            multipliers["position_size"] = 0.5

        return multipliers


@dataclass
class OrderBook:
    """
    Unified orderbook structure for analysis.
    """

    symbol: str
    bids: list = field(default_factory=list)  # [[price, size], ...]
    asks: list = field(default_factory=list)  # [[price, size], ...]
    timestamp: float = field(default_factory=time.time)
    spread: float = 0.0
    spread_pct: float = 0.0

    def __post_init__(self):
        """Calculate spread after initialization."""
        if self.bids and self.asks:
            best_bid = self.bids[0][0] if self.bids else 0
            best_ask = self.asks[0][0] if self.asks else 0
            self.spread = best_ask - best_bid
            self.spread_pct = (self.spread / best_bid) * 100 if best_bid > 0 else 0

    def get_mid_price(self) -> float:
        """Get mid price."""
        if not self.bids or not self.asks:
            return 0.0
        return (self.bids[0][0] + self.asks[0][0]) / 2

    def get_volume_at_level(self, side: str, levels: int = 5) -> float:
        """Get total volume at N levels."""
        book_side = self.bids if side.lower() == "buy" else self.asks
        return sum(level[1] for level in book_side[:levels]) if book_side else 0.0


# Export all models for easy importing
__all__ = ["Signal", "Position", "RegimeDetector", "OrderBook"]
