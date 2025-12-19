#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
                 UNIFIED ORDERBOOK ANALYSIS
      Advanced L2/L3 Orderbook Analysis from UltraTrader Platform
═══════════════════════════════════════════════════════════════════════════════

This module contains the advanced orderbook analysis components extracted
from ultra_simple_trader, including multi-layer analysis, wall detection,
toxicity analysis, and institutional signal generation.
"""

import logging
import asyncio
import time
from typing import Dict, Any, Optional, List, Tuple
from dataclasses import dataclass
import numpy as np

from .models import Signal, OrderBook

logger = logging.getLogger(__name__)


@dataclass
class OrderbookMetrics:
    """Metrics from orderbook analysis."""

    composite_score: float
    confidence: float
    imbalance_score: float
    wall_score: float
    spread_toxicity: float
    depth_gradient: float
    vacuum_risk: float
    signal: str  # 'LONG', 'SHORT', or 'HOLD'
    execution_mode: str
    microstructure_signals: Dict[str, float]
    risk_metrics: Dict[str, float]


class OrderbookAnalyzer:
    """
    Advanced orderbook analysis with multi-layer detection.

    Extracted from UltraTrader with institutional-grade analysis capabilities.
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.entry_threshold = float(config.get("entry_threshold", 70.0))
        self.imbalance_threshold = float(config.get("imbalance_threshold", 0.12))
        self.wall_threshold = float(config.get("wall_threshold", 10.0))

        # Precompute depth weights to avoid repeated np.exp calls in hot path
        self._depth_weight_levels = 10
        self._depth_weights = [
            float(np.exp(-i * 0.3)) for i in range(self._depth_weight_levels)
        ]

        # Analysis history for trend detection
        self.analysis_history: List[OrderbookMetrics] = []
        self.max_history = 100

    def analyze_orderbook(
        self,
        symbol: str,
        orderbook: Dict[str, Any],
        trades: Optional[List[Dict]] = None,
    ) -> OrderbookMetrics:
        """
        Perform comprehensive orderbook analysis.

        Args:
            symbol: Trading symbol
            orderbook: Orderbook data with bids/asks
            trades: Recent trades data (optional)

        Returns:
            OrderbookMetrics with analysis results
        """
        try:
            # Convert to unified OrderBook format
            unified_book = OrderBook(
                symbol=symbol,
                bids=orderbook.get("bids", []),
                asks=orderbook.get("asks", []),
            )

            # 1. Depth Imbalance Analysis
            imbalance_score = self._analyze_depth_imbalance(unified_book)

            # 2. Wall Detection
            wall_score = self._detect_walls(unified_book)

            # 3. Spread Toxicity Analysis
            spread_toxicity = self._analyze_spread_toxicity(unified_book)

            # 4. Depth Gradient (Momentum)
            depth_gradient = self._analyze_depth_gradient(unified_book)

            # 5. Vacuum Risk Detection
            vacuum_risk = self._detect_vacuum_risk(unified_book)

            # 6. Trade Flow Analysis (if trades provided)
            flow_score = 0.0
            if trades:
                flow_score = self._analyze_trade_flow(trades)

            # 7. Calculate composite score and signal
            composite_score, signal, confidence = self._calculate_composite_signal(
                imbalance_score,
                wall_score,
                spread_toxicity,
                depth_gradient,
                vacuum_risk,
                flow_score,
            )

            # 8. Determine execution mode
            execution_mode = self._determine_execution_mode(composite_score, signal)

            # 9. Compile microstructure signals
            microstructure_signals = {
                "depth_imbalance": imbalance_score,
                "wall_strength": wall_score,
                "spread_toxicity": spread_toxicity,
                "order_pressure": depth_gradient,
                "liquidity_vacuum": vacuum_risk,
                "trade_flow": flow_score,
            }

            # 10. Risk metrics
            risk_metrics = {
                "liquidity_risk": vacuum_risk,
                "slippage_risk": spread_toxicity,
                "volatility_risk": abs(depth_gradient),
                "concentration_risk": wall_score,
            }

            # Create metrics object
            metrics = OrderbookMetrics(
                composite_score=composite_score,
                confidence=confidence,
                imbalance_score=imbalance_score,
                wall_score=wall_score,
                spread_toxicity=spread_toxicity,
                depth_gradient=depth_gradient,
                vacuum_risk=vacuum_risk,
                signal=signal,
                execution_mode=execution_mode,
                microstructure_signals=microstructure_signals,
                risk_metrics=risk_metrics,
            )

            # Update history
            self._update_history(metrics)

            return metrics

        except Exception as e:
            logger.error(f"Orderbook analysis error: {e}")
            # Return neutral metrics on error
            return OrderbookMetrics(
                composite_score=0.0,
                confidence=0.0,
                imbalance_score=0.0,
                wall_score=0.0,
                spread_toxicity=1.0,
                depth_gradient=0.0,
                vacuum_risk=1.0,
                signal="HOLD",
                execution_mode="PASSIVE",
                microstructure_signals={},
                risk_metrics={"liquidity_risk": 1.0},
            )

    def _analyze_depth_imbalance(self, book: OrderBook) -> float:
        """
        Analyze depth imbalance between bids and asks.

        Uses exponential weighting for deeper levels.
        """
        try:
            if not book.bids or not book.asks:
                return 0.0

            bid_volume = 0.0
            ask_volume = 0.0

            bids = book.bids
            asks = book.asks
            weights = self._depth_weights
            levels = min(self._depth_weight_levels, len(bids), len(asks))

            for i in range(levels):
                w = weights[i]
                bid_volume += bids[i][1] * w
                ask_volume += asks[i][1] * w

            # Calculate imbalance
            total_volume = bid_volume + ask_volume
            if total_volume == 0:
                return 0.0

            imbalance = (bid_volume - ask_volume) / total_volume

            # Normalize to 0-1 scale
            return max(0.0, min(1.0, (imbalance + 1) / 2))

        except Exception as e:
            logger.error(f"Depth imbalance analysis error: {e}")
            return 0.0

    def _detect_walls(self, book: OrderBook) -> float:
        """
        Detect large order walls that indicate support/resistance.

        Uses statistical outlier detection to identify walls.
        """
        try:
            if not book.bids or not book.asks:
                return 0.0

            # Analyze bid walls (support)
            bid_sizes = [level[1] for level in book.bids[:20]]
            ask_sizes = [level[1] for level in book.asks[:20]]

            # Calculate average and standard deviation
            if not bid_sizes or not ask_sizes:
                return 0.0

            avg_bid = np.mean(bid_sizes)
            std_bid = np.std(bid_sizes)
            avg_ask = np.mean(ask_sizes)
            std_ask = np.std(ask_sizes)

            # Detect walls (3 sigma outliers)
            wall_score = 0.0
            for size in bid_sizes:
                if size > avg_bid + 3 * std_bid:
                    wall_score += min(1.0, size / (avg_bid + 3 * std_bid))

            for size in ask_sizes:
                if size > avg_ask + 3 * std_ask:
                    wall_score += min(1.0, size / (avg_ask + 3 * std_ask))

            # Normalize
            return min(1.0, wall_score / 10)

        except Exception as e:
            logger.error(f"Wall detection error: {e}")
            return 0.0

    def _analyze_spread_toxicity(self, book: OrderBook) -> float:
        """
        Analyze spread toxicity (wide spreads indicate toxicity).
        """
        try:
            if book.spread_pct == 0:
                return 1.0

            # Toxicity increases with spread percentage
            # 0.01% = 0.1, 0.1% = 0.5, 0.5% = 1.0
            if book.spread_pct <= 0.01:
                return 0.1
            elif book.spread_pct <= 0.05:
                return 0.3
            elif book.spread_pct <= 0.1:
                return 0.5
            elif book.spread_pct <= 0.2:
                return 0.7
            else:
                return 1.0

        except Exception as e:
            logger.error(f"Spread toxicity analysis error: {e}")
            return 1.0

    def _analyze_depth_gradient(self, book: OrderBook) -> float:
        """
        Analyze depth gradient for momentum acceleration.
        """
        try:
            if not book.bids or not book.asks:
                return 0.0

            # Calculate gradient (change in volume per level)
            bid_gradients = []
            ask_gradients = []

            for i in range(1, min(5, len(book.bids))):
                gradient = book.bids[i][1] - book.bids[i - 1][1]
                bid_gradients.append(gradient)

            for i in range(1, min(5, len(book.asks))):
                gradient = book.asks[i][1] - book.asks[i - 1][1]
                ask_gradients.append(gradient)

            # Net gradient (positive = bullish, negative = bearish)
            if not bid_gradients or not ask_gradients:
                return 0.0

            net_gradient = np.mean(bid_gradients) - np.mean(ask_gradients)

            # Normalize to -1 to 1
            max_gradient = max(abs(g) for g in bid_gradients + ask_gradients)
            if max_gradient > 0:
                net_gradient = net_gradient / max_gradient

            return net_gradient

        except Exception as e:
            logger.error(f"Depth gradient analysis error: {e}")
            return 0.0

    def _detect_vacuum_risk(self, book: OrderBook) -> float:
        """
        Detect liquidity vacuum risk (thin orderbook).
        """
        try:
            if not book.bids or not book.asks:
                return 1.0

            # Calculate total depth at different levels
            depth_1 = book.get_volume_at_level("buy", 1) + book.get_volume_at_level(
                "sell", 1
            )
            depth_5 = book.get_volume_at_level("buy", 5) + book.get_volume_at_level(
                "sell", 5
            )
            depth_10 = book.get_volume_at_level("buy", 10) + book.get_volume_at_level(
                "sell", 10
            )

            # Vacuum risk if depth drops off quickly
            if depth_1 == 0:
                return 1.0

            depth_ratio_5 = depth_5 / depth_1 if depth_1 > 0 else 1.0
            depth_ratio_10 = depth_10 / depth_5 if depth_5 > 0 else 1.0

            # High risk if ratios are low (thin book)
            vacuum_score = 0.0
            if depth_ratio_5 < 2:
                vacuum_score += 0.5
            if depth_ratio_10 < 1.5:
                vacuum_score += 0.5

            return min(1.0, vacuum_score)

        except Exception as e:
            logger.error(f"Vacuum risk detection error: {e}")
            return 1.0

    def _analyze_trade_flow(self, trades: List[Dict]) -> float:
        """
        Analyze recent trade flow for aggression.
        """
        try:
            if not trades or len(trades) < 10:
                return 0.0

            # Count aggressive trades (market orders)
            buy_aggressive = 0
            sell_aggressive = 0

            for trade in trades[:20]:  # Last 20 trades
                if trade.get("side") == "buy":
                    buy_aggressive += trade.get("amount", 0)
                else:
                    sell_aggressive += trade.get("amount", 0)

            # Net flow
            net_flow = buy_aggressive - sell_aggressive
            total_flow = buy_aggressive + sell_aggressive

            if total_flow == 0:
                return 0.0

            # Normalize to -1 to 1
            return net_flow / total_flow

        except Exception as e:
            logger.error(f"Trade flow analysis error: {e}")
            return 0.0

    def _calculate_composite_signal(
        self,
        imbalance: float,
        wall: float,
        toxicity: float,
        gradient: float,
        vacuum: float,
        flow: float,
    ) -> Tuple[float, str, float]:
        """
        Calculate composite signal from all metrics.
        """
        # Weight components
        weights = {
            "imbalance": 0.3,
            "gradient": 0.25,
            "flow": 0.2,
            "wall": 0.1,
            "vacuum": -0.1,  # Negative (vacuum is bad)
            "toxicity": -0.05,  # Negative (toxicity is bad)
        }

        # Calculate weighted score
        score = (
            imbalance * weights["imbalance"]
            + gradient * weights["gradient"]
            + flow * weights["flow"]
            + wall * weights["wall"]
            + vacuum * weights["vacuum"]
            + (1 - toxicity) * weights["toxicity"]
        )

        # Normalize to 0-100
        composite_score = max(0, min(100, (score + 1) * 50))

        # Determine signal
        if composite_score > 60:
            signal = "LONG"
        elif composite_score < 40:
            signal = "SHORT"
        else:
            signal = "HOLD"

        # Confidence based on distance from neutral
        confidence = abs(composite_score - 50) / 50

        return composite_score, signal, confidence

    def _determine_execution_mode(self, score: float, signal: str) -> str:
        """
        Determine optimal execution mode based on signal strength.
        """
        if signal == "HOLD":
            return "PASSIVE"
        elif score > 80:
            return "AGGRESSIVE"
        elif score > 65:
            return "NORMAL"
        else:
            return "CAUTIOUS"

    def _update_history(self, metrics: OrderbookMetrics) -> None:
        """Update analysis history for trend detection."""
        self.analysis_history.append(metrics)

        # Trim history
        if len(self.analysis_history) > self.max_history:
            self.analysis_history = self.analysis_history[-self.max_history :]

    def get_trend_metrics(self) -> Dict[str, float]:
        """Get trend metrics from analysis history."""
        if len(self.analysis_history) < 10:
            return {"trend": 0.0, "momentum": 0.0, "stability": 0.0}

        recent = self.analysis_history[-10:]
        scores = [m.composite_score for m in recent]

        # Trend (slope)
        x = np.arange(len(scores))
        trend = np.polyfit(x, scores, 1)[0] if len(scores) > 1 else 0.0

        # Momentum (rate of change)
        momentum = scores[-1] - scores[0] if len(scores) > 1 else 0.0

        # Stability (inverse of volatility)
        stability = 1.0 / (np.std(scores) + 0.01)

        return {"trend": trend, "momentum": momentum, "stability": min(1.0, stability)}


class InstitutionalSignalAnalyzer:
    """
    Institutional signal analysis for confirmation.

    Provides additional context from institutional flows.
    """

    def __init__(self, executor):
        self.executor = executor
        self.cache = {}
        self.cache_ttl = 60  # 1 minute cache

    async def get_institutional_signals(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Get institutional signals for a symbol.

        Returns mock data for now - can be enhanced with real institutional feeds.
        """
        try:
            # Check cache
            now = time.time()
            if symbol in self.cache:
                ts, data = self.cache[symbol]
                if now - ts < self.cache_ttl:
                    return data

            # Mock institutional signals
            signals = {
                "institutional_bias": "NEUTRAL",
                "funding_velocity": 0.0,
                "oi_delta_1h": 0.0,
                "composite_institutional_score": 50.0,
                "cascade_signal": None,
                "iceberg_detected": False,
            }

            # Cache result
            self.cache[symbol] = (now, signals)

            return signals

        except Exception as e:
            logger.error(f"Institutional signals error: {e}")
            return None


# Export main classes
__all__ = ["OrderbookAnalyzer", "OrderbookMetrics", "InstitutionalSignalAnalyzer"]
