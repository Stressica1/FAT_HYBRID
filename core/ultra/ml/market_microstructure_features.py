#!/usr/bin/env python3
"""
Market Microstructure Features
═══════════════════════════════════════════════════════════════════════════════
Advanced feature extraction for institutional-grade TP/SL prediction:

1. Kyle's Lambda - Measures informed trading intensity
2. Order Flow Imbalance (OFI) derivatives - Momentum in order flow
3. VPIN (Volume-Synchronized Probability of Informed Trading)
4. Liquidity absorption metrics
5. Market impact estimation

These features provide predictive power beyond basic technical indicators.
"""

import logging
import numpy as np
import pandas as pd
from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple, Any
import time

logger = logging.getLogger(__name__)


@dataclass
class TradeData:
    """Container for trade data."""

    price: float
    volume: float
    timestamp: float
    side: Optional[str] = None  # 'BUY' or 'SELL' if known


@dataclass
class OrderBookSnapshot:
    """Container for orderbook data."""

    bids: List[Tuple[float, float]]  # [(price, size), ...]
    asks: List[Tuple[float, float]]
    timestamp: float


class KyleLambdaCalculator:
    """
    Kyle's Lambda - Measures price impact per unit volume.

    Higher lambda indicates more informed trading activity.
    Based on Kyle (1985) model of informed trading.
    """

    def __init__(self, window_size: int = 50):
        self.window_size = window_size
        self.price_history: deque = deque(maxlen=window_size)
        self.volume_history: deque = deque(maxlen=window_size)
        self.mid_prices: deque = deque(maxlen=window_size)

    def update(self, trade: TradeData, mid_price: float) -> Optional[float]:
        """Update with new trade data and return current lambda."""

        self.price_history.append(trade.price)
        self.volume_history.append(trade.volume)
        self.mid_prices.append(mid_price)

        if len(self.price_history) < 10:
            return None

        # Calculate price changes and volumes
        prices = np.array(self.price_history)
        volumes = np.array(self.volume_history)
        mids = np.array(self.mid_prices)

        # Price impact = (trade_price - mid_price) / volume
        # Use signed impact based on trade direction
        price_impacts = []
        signed_volumes = []

        for i in range(len(prices)):
            impact = prices[i] - mids[i]
            # Determine side from price impact if not provided
            if impact > 0:
                signed_volume = volumes[i]
            else:
                signed_volume = -volumes[i]

            if volumes[i] > 0:
                price_impacts.append(abs(impact))
                signed_volumes.append(abs(signed_volume))

        if len(price_impacts) < 5:
            return None

        # Kyle's Lambda = regression coefficient of price impact on volume
        # Simple OLS: lambda = Cov(impact, volume) / Var(volume)
        impacts = np.array(price_impacts)
        vols = np.array(signed_volumes)

        cov_matrix = np.cov(np.vstack([impacts, vols]))

        if cov_matrix[1, 1] > 1e-8:  # Avoid division by zero
            lambda_kyle = cov_matrix[0, 1] / cov_matrix[1, 1]
            return lambda_kyle

        return None


class OrderFlowImbalance:
    """
    Order Flow Imbalance (OFI) and its derivatives.

    OFI measures net order flow pressure.
    Derivatives show acceleration/deceleration of pressure.
    """

    def __init__(self, depth_levels: int = 10):
        self.depth_levels = depth_levels
        self.last_bids: Optional[np.ndarray] = None
        self.last_asks: Optional[np.ndarray] = None
        self.ofi_history: deque = deque(maxlen=20)
        self.last_timestamp = 0.0

    def calculate_ofi(self, orderbook: OrderBookSnapshot) -> float:
        """Calculate current OFI from orderbook."""

        if (
            len(orderbook.bids) < self.depth_levels
            or len(orderbook.asks) < self.depth_levels
        ):
            return 0.0

        bids = np.array(orderbook.bids[: self.depth_levels])
        asks = np.array(orderbook.asks[: self.depth_levels])

        # OFI = sum(change in bid volume * I(bid price increased)
        #           - change in ask volume * I(ask price decreased))

        if self.last_bids is not None and self.last_asks is not None:
            # Calculate changes
            bid_price_changes = bids[:, 0] - self.last_bids[:, 0]
            ask_price_changes = asks[:, 0] - self.last_asks[:, 0]

            bid_volume_changes = bids[:, 1] - self.last_bids[:, 1]
            ask_volume_changes = asks[:, 1] - self.last_asks[:, 1]

            # OFI calculation
            ofi = 0.0
            for i in range(self.depth_levels):
                if bid_price_changes[i] > 0:
                    ofi += bids[i, 1]
                elif bid_price_changes[i] < 0:
                    ofi -= self.last_bids[i, 1]
                else:
                    ofi += max(0, bid_volume_changes[i])

                if ask_price_changes[i] < 0:
                    ofi -= asks[i, 1]
                elif ask_price_changes[i] > 0:
                    ofi += self.last_asks[i, 1]
                else:
                    ofi -= max(0, ask_volume_changes[i])

            # Normalize by total volume at best levels
            total_volume = bids[0, 1] + asks[0, 1]
            if total_volume > 0:
                ofi = ofi / total_volume

            self.ofi_history.append(ofi)

        # Store current state
        self.last_bids = bids.copy()
        self.last_asks = asks.copy()
        self.last_timestamp = orderbook.timestamp

        return self.ofi_history[-1] if self.ofi_history else 0.0

    def get_ofi_derivative(self, order: int = 1) -> Optional[float]:
        """Get nth derivative of OFI (rate of change)."""

        if len(self.ofi_history) < order + 2:
            return None

        ofi_values = np.array(self.ofi_history)

        if order == 1:
            # First derivative (velocity)
            return ofi_values[-1] - ofi_values[-2]
        elif order == 2:
            # Second derivative (acceleration)
            return ofi_values[-1] - 2 * ofi_values[-2] + ofi_values[-3]

        return None


class LiquidityAbsorption:
    """
    Measures liquidity absorption - when large orders are absorbed
    without significant price movement.
    """

    def __init__(self, window_size: int = 30):
        self.window_size = window_size
        self.trade_history: deque = deque(maxlen=window_size)
        self.mid_price_history: deque = deque(maxlen=window_size)

    def update(self, trade: TradeData, mid_price: float):
        """Update with new trade data."""
        self.trade_history.append(trade)
        self.mid_price_history.append(mid_price)

    def calculate_absorption_ratio(self) -> Tuple[float, str]:
        """
        Calculate absorption ratio and direction.

        Returns:
            (absorption_score, direction)
            absorption_score: 0-1, higher = more absorption
            direction: 'BUY' or 'SELL' if asymmetric, 'NEUTRAL' otherwise
        """

        if len(self.trade_history) < 10:
            return 0.0, "NEUTRAL"

        trades = list(self.trade_history)
        mids = list(self.mid_price_history)

        # Calculate price impact per unit volume
        buy_impacts = []
        sell_impacts = []

        for i, (trade, mid) in enumerate(zip(trades, mids)):
            price_impact = abs(trade.price - mid)
            volume_normalized = trade.volume / mid  # Normalize by price

            if trade.price > mid:
                buy_impacts.append(
                    price_impact / volume_normalized if volume_normalized > 0 else 0
                )
            else:
                sell_impacts.append(
                    price_impact / volume_normalized if volume_normalized > 0 else 0
                )

        # Calculate absorption metrics
        if buy_impacts and sell_impacts:
            avg_buy_impact = np.mean(buy_impacts)
            avg_sell_impact = np.mean(sell_impacts)

            # Low impact with high volume = high absorption
            buy_absorption = 1.0 / (1.0 + avg_buy_impact * 1000)
            sell_absorption = 1.0 / (1.0 + avg_sell_impact * 1000)

            # Overall absorption
            total_absorption = (buy_absorption + sell_absorption) / 2

            # Directional bias
            if buy_absorption > sell_absorption * 1.3:
                direction = "BUY"
            elif sell_absorption > buy_absorption * 1.3:
                direction = "SELL"
            else:
                direction = "NEUTRAL"

            return total_absorption, direction

        return 0.0, "NEUTRAL"


class MarketImpactEstimator:
    """
    Estimates market impact for different order sizes.
    Uses orderbook depth to predict price impact.
    """

    def __init__(self, depth_levels: int = 20):
        self.depth_levels = depth_levels

    def estimate_impact(
        self, orderbook: OrderBookSnapshot, order_size: float, side: str
    ) -> Dict[str, float]:
        """
        Estimate market impact for a given order size.

        Returns:
            Dict with impact estimates at different quantiles
        """

        if side == "BUY":
            levels = orderbook.asks[: self.depth_levels]
        else:
            levels = orderbook.bids[: self.depth_levels]

        if not levels:
            return {"impact_10": 0.0, "impact_50": 0.0, "impact_90": 0.0}

        levels = np.array(levels)
        prices = levels[:, 0]
        volumes = np.cumsum(levels[:, 1])

        # Find price levels for different volume quantiles
        total_volume = volumes[-1]
        if total_volume == 0:
            return {"impact_10": 0.0, "impact_50": 0.0, "impact_90": 0.0}

        mid_price = (orderbook.bids[0][0] + orderbook.asks[0][0]) / 2

        impacts = {}
        for quantile in [0.1, 0.5, 0.9]:
            target_volume = order_size * quantile

            if target_volume <= total_volume:
                # Find the price level
                idx = np.searchsorted(volumes, target_volume)
                if idx < len(prices):
                    impact_price = prices[idx]
                    impact_pct = abs(impact_price - mid_price) / mid_price
                    impacts[f"impact_{int(quantile*100)}"] = impact_pct
                else:
                    impacts[f"impact_{int(quantile*100)}"] = 0.0
            else:
                impacts[f"impact_{int(quantile*100)}"] = 0.0

        return impacts


class MicrostructureFeatureExtractor:
    """
    Main class for extracting all microstructure features.
    """

    def __init__(self):
        self.kyle_lambda = KyleLambdaCalculator()
        self.ofi_calculator = OrderFlowImbalance()
        self.liquidity_absorption = LiquidityAbsorption()
        self.impact_estimator = MarketImpactEstimator()

        # Feature cache
        self.feature_cache: Dict[str, Tuple[float, float]] = {}
        self.cache_ttl = 1.0  # 1 second cache

    def extract_features(
        self,
        orderbook: OrderBookSnapshot,
        recent_trades: List[TradeData],
        position_info: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        """
        Extract all microstructure features.

        Args:
            orderbook: Current orderbook snapshot
            recent_trades: Recent trades (last ~100)
            position_info: Optional position context

        Returns:
            Dict with all extracted features
        """

        now = time.time()
        cache_key = f"{orderbook.timestamp}_{len(recent_trades)}"

        # Check cache
        if cache_key in self.feature_cache:
            cached_time, cached_features = self.feature_cache[cache_key]
            if now - cached_time < self.cache_ttl:
                return cached_features

        features = {}

        try:
            # Basic orderbook features
            if orderbook.bids and orderbook.asks:
                best_bid = orderbook.bids[0][0]
                best_ask = orderbook.asks[0][0]
                mid_price = (best_bid + best_ask) / 2

                # Imbalance at different levels
                for levels in [5, 10, 20]:
                    if len(orderbook.bids) >= levels and len(orderbook.asks) >= levels:
                        bid_vol = sum(b[1] for b in orderbook.bids[:levels])
                        ask_vol = sum(a[1] for a in orderbook.asks[:levels])
                        total = bid_vol + ask_vol
                        features[f"imbalance_{levels}"] = (
                            (bid_vol - ask_vol) / total if total > 0 else 0
                        )

                # Spread features
                features["spread_pct"] = (best_ask - best_bid) / mid_price * 100
                features["spread_bps"] = (best_ask - best_bid) / mid_price * 10000

                # Depth features
                features["bid_depth_5"] = sum(b[1] for b in orderbook.bids[:5])
                features["ask_depth_5"] = sum(a[1] for a in orderbook.asks[:5])
                features["depth_ratio_5"] = features["bid_depth_5"] / (
                    features["ask_depth_5"] + 1e-9
                )

            # Kyle's Lambda
            if recent_trades:
                for trade in recent_trades[-10:]:  # Use last 10 trades
                    lambda_val = self.kyle_lambda.update(trade, mid_price)
                    if lambda_val is not None:
                        features["kyles_lambda"] = lambda_val

            # Order Flow Imbalance
            ofi = self.ofi_calculator.calculate_ofi(orderbook)
            features["ofi"] = ofi

            ofi_deriv = self.ofi_calculator.get_ofi_derivative(1)
            if ofi_deriv is not None:
                features["ofi_velocity"] = ofi_deriv

            ofi_accel = self.ofi_calculator.get_ofi_derivative(2)
            if ofi_accel is not None:
                features["ofi_acceleration"] = ofi_accel

            # Liquidity Absorption
            for trade in recent_trades[-20:]:
                self.liquidity_absorption.update(trade, mid_price)

            absorption, direction = (
                self.liquidity_absorption.calculate_absorption_ratio()
            )
            features["absorption_ratio"] = absorption
            features["absorption_direction"] = direction

            # Market Impact
            if position_info and "size" in position_info:
                impact = self.impact_estimator.estimate_impact(
                    orderbook, position_info["size"], position_info.get("side", "BUY")
                )
                features.update({f"market_impact_{k}": v for k, v in impact.items()})

            # Volatility from orderbook
            if len(orderbook.bids) >= 10 and len(orderbook.asks) >= 10:
                bid_prices = np.array([b[0] for b in orderbook.bids[:10]])
                ask_prices = np.array([a[0] for a in orderbook.asks[:10]])

                bid_volatility = np.std(bid_prices) / np.mean(bid_prices) * 100
                ask_volatility = np.std(ask_prices) / np.mean(ask_prices) * 100

                features["bid_volatility"] = bid_volatility
                features["ask_volatility"] = ask_volatility
                features["micro_volatility"] = (bid_volatility + ask_volatility) / 2

            # Time features
            features["timestamp"] = orderbook.timestamp
            features["hour_of_day"] = int(
                time.strftime("%H", time.localtime(orderbook.timestamp))
            )
            features["day_of_week"] = int(
                time.strftime("%w", time.localtime(orderbook.timestamp))
            )

            # Add volatility feature
            if "bid_volatility" in features or "ask_volatility" in features:
                features["volatility"] = features.get("micro_volatility", 0.0)
            else:
                # Calculate basic volatility from price range
                if orderbook.bids and orderbook.asks:
                    bid_prices = [b[0] for b in orderbook.bids[:10]]
                    ask_prices = [a[0] for a in orderbook.asks[:10]]
                    all_prices = bid_prices + ask_prices
                    if all_prices:
                        price_std = np.std(all_prices)
                        price_mean = np.mean(all_prices)
                        features["volatility"] = (
                            (price_std / price_mean * 100) if price_mean > 0 else 0
                        )
                    else:
                        features["volatility"] = 0
                else:
                    features["volatility"] = 0

            # Cache features
            self.feature_cache[cache_key] = (now, features)

            # Clean old cache entries
            self._clean_cache()

        except Exception as e:
            logger.error(f"❌ Feature extraction error: {e}")
            return {}

        return features

    def _clean_cache(self):
        """Remove old cache entries."""
        now = time.time()
        expired_keys = [
            k
            for k, (t, _) in self.feature_cache.items()
            if now - t > self.cache_ttl * 5
        ]
        for k in expired_keys:
            del self.feature_cache[k]


# Factory function
def create_microstructure_extractor() -> MicrostructureFeatureExtractor:
    """Create and return a microstructure feature extractor."""
    return MicrostructureFeatureExtractor()
