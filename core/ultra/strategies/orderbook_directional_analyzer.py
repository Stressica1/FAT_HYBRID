#!/usr/bin/env python3
"""
L2/L3 Orderbook Directional Analyzer

Real-time orderbook analysis for directional trading signals.
Replaces mock data with actual Bitget orderbook calculations.

Features:
- Real OFI (Order Flow Imbalance) calculation
- Volume-weighted directional bias
- Bid-ask spread analysis
- Dynamic threshold adaptation
- Market depth imbalance detection
"""

from decimal import Decimal, InvalidOperation
from typing import Dict, List, Tuple, Optional, Any
import asyncio
import time
import logging
from collections import deque

logger = logging.getLogger(__name__)


class OrderbookDirectionalAnalyzer:
    """
    Real-time L2/L3 orderbook analyzer for directional signals.

    Calculates directional bias from live orderbook data instead of mock values.
    """

    def __init__(self, executor_client=None):
        """
        Initialize analyzer with optional executor client for orderbook fetching.

        Args:
            executor_client: BitgetTradeExecutor instance for API calls
        """
        self.executor = executor_client
        self.orderbook_cache = {}
        self.spread_history = deque(
            maxlen=10
        )  # Track recent spreads for dynamic thresholds

        # Dynamic thresholds (will be adjusted based on market conditions)
        self.ofi_threshold = Decimal("0.02")  # Start conservative
        self.depth_threshold = Decimal("0.015")
        self.spread_threshold = Decimal("0.001")  # 0.1% spread threshold

    async def analyze_symbol_direction(self, symbol: str) -> Dict[str, Any]:
        """
        Analyze directional signals for a single symbol using real orderbook data.

        Args:
            symbol: Trading symbol (e.g., "BTC/USDT")

        Returns:
            Dict with directional analysis including:
            - direction_bias: "bullish", "bearish", or "neutral"
            - ofi_score: Order Flow Imbalance (-1 to 1)
            - depth_imbalance: Depth imbalance (-1 to 1)
            - signal_strength: "strong", "moderate", "weak"
            - spread_analysis: Spread metrics
            - confidence: Overall directional confidence (0-100)
        """
        try:
            # Fetch real orderbook data
            orderbook = await self._get_orderbook(symbol)
            if not orderbook or not orderbook.get("bids") or not orderbook.get("asks"):
                return self._neutral_signal("No orderbook data")

            # Calculate directional metrics
            ofi_score = self._calculate_ofi(orderbook)
            depth_imbalance = self._calculate_depth_imbalance(orderbook)
            spread_metrics = self._analyze_spread(orderbook)

            # Determine directional bias
            direction_bias = self._determine_direction_bias(
                ofi_score, depth_imbalance, spread_metrics
            )

            # Calculate signal strength and confidence
            signal_strength = self._calculate_signal_strength(
                ofi_score, depth_imbalance, spread_metrics
            )
            confidence = self._calculate_confidence(
                ofi_score, depth_imbalance, spread_metrics
            )

            # Update dynamic thresholds based on current market conditions
            self._update_thresholds(spread_metrics)

            return {
                "symbol": symbol,
                "direction_bias": direction_bias,
                "ofi_score": float(ofi_score),
                "depth_imbalance": float(depth_imbalance),
                "signal_strength": signal_strength,
                "confidence": confidence,
                "spread_analysis": spread_metrics,
                "timestamp": int(time.time() * 1000),
            }

        except Exception as e:
            logger.error(f"Orderbook analysis failed for {symbol}: {e}")
            return self._neutral_signal(f"Analysis error: {e}")

    async def _get_orderbook(self, symbol: str) -> Optional[Dict]:
        """Fetch orderbook data from executor or cache."""
        if not self.executor:
            logger.warning("No executor client - returning mock data")
            return None

        try:
            # Use executor's orderbook method
            orderbook = await self.executor.fetch_order_book(symbol, limit=100)
            return orderbook
        except Exception as e:
            logger.error(f"Failed to fetch orderbook for {symbol}: {e}")
            return None

    def _calculate_ofi(self, orderbook: Dict) -> Decimal:
        """
        Calculate Order Flow Imbalance (OFI) from real orderbook data.

        OFI = (Volume at best bid - Volume at best ask) / Total volume at top 5 levels
        Positive OFI = Buying pressure, Negative OFI = Selling pressure
        """
        bids = orderbook.get("bids", [])
        asks = orderbook.get("asks", [])

        if not bids or not asks:
            return Decimal("0")

        # Calculate volume at top 5 levels
        top_bid_volume = sum(size for _, size in bids[:5])
        top_ask_volume = sum(size for _, size in asks[:5])
        total_volume = top_bid_volume + top_ask_volume

        if total_volume == 0:
            return Decimal("0")

        # OFI calculation
        ofi = (top_bid_volume - top_ask_volume) / total_volume
        return ofi

    def _calculate_depth_imbalance(self, orderbook: Dict) -> Decimal:
        """
        Calculate depth imbalance from orderbook.

        Measures the imbalance between bid and ask liquidity at different price levels.
        """
        bids = orderbook.get("bids", [])
        asks = orderbook.get("asks", [])

        if not bids or not asks:
            return Decimal("0")

        # Calculate weighted depth (price * volume) for top 10 levels
        bid_depth = sum(price * size for price, size in bids[:10])
        ask_depth = sum(price * size for price, size in asks[:10])
        total_depth = bid_depth + ask_depth

        if total_depth == 0:
            return Decimal("0")

        # Depth imbalance
        imbalance = (bid_depth - ask_depth) / total_depth
        return imbalance

    def _analyze_spread(self, orderbook: Dict) -> Dict[str, Any]:
        """
        Analyze bid-ask spread for entry timing and market efficiency.
        """
        if not orderbook.get("bids") or not orderbook.get("asks"):
            return {"spread_pct": 0, "spread_tight": False, "trend": "stable"}

        best_bid = orderbook["bids"][0][0]  # Highest bid price
        best_ask = orderbook["asks"][0][0]  # Lowest ask price

        spread = best_ask - best_bid
        mid_price = (Decimal(str(best_bid)) + Decimal(str(best_ask))) / Decimal("2")
        spread_pct = (Decimal(str(spread)) / mid_price) if mid_price > 0 else Decimal("0")

        # Store spread history for trend analysis
        self.spread_history.append(float(spread_pct))

        # Determine if spread is tight and trending
        spread_tight = spread_pct < self.spread_threshold
        trend = self._analyze_spread_trend()

        return {
            "spread_pct": float(spread_pct),
            "spread_tight": spread_tight,
            "trend": trend,
            "best_bid": float(best_bid),
            "best_ask": float(best_ask),
        }

    def _analyze_spread_trend(self) -> str:
        """Analyze spread trend from recent history."""
        if len(self.spread_history) < 3:
            return "stable"

        recent = list(self.spread_history)[-3:]
        if recent[-1] < recent[-2] < recent[-3]:
            return "tightening"
        elif recent[-1] > recent[-2] > recent[-3]:
            return "widening"
        else:
            return "stable"

    def _determine_direction_bias(
        self, ofi: Decimal, depth: Decimal, spread: Dict
    ) -> str:
        """
        Determine overall directional bias from multiple signals.
        """
        # Strong bullish signals
        if (
            ofi > self.ofi_threshold
            and depth > self.depth_threshold
            and spread.get("spread_tight", False)
        ):
            return "bullish"

        # Strong bearish signals
        if (
            ofi < -self.ofi_threshold
            and depth < -self.depth_threshold
            and spread.get("spread_tight", False)
        ):
            return "bearish"

        # Moderate signals
        if ofi > self.ofi_threshold and depth > Decimal("0"):
            return "bullish"

        if ofi < -self.ofi_threshold and depth < Decimal("0"):
            return "bearish"

        return "neutral"

    def _calculate_signal_strength(
        self, ofi: Decimal, depth: Decimal, spread: Dict
    ) -> str:
        """Calculate signal strength based on signal alignment."""
        # Check if all signals agree
        bullish_signals = sum(
            [
                ofi > self.ofi_threshold,
                depth > self.depth_threshold,
                spread.get("spread_tight", False),
            ]
        )

        bearish_signals = sum(
            [
                ofi < -self.ofi_threshold,
                depth < -self.depth_threshold,
                spread.get("spread_tight", False),
            ]
        )

        max_agreement = max(bullish_signals, bearish_signals)

        if max_agreement >= 3:
            return "strong"
        elif max_agreement >= 2:
            return "moderate"
        else:
            return "weak"

    def _calculate_confidence(
        self, ofi: Decimal, depth: Decimal, spread: Dict
    ) -> float:
        """Calculate overall confidence score (0-100)."""
        # Base confidence from signal alignment
        ofi_confidence = min(abs(ofi) * 100, 40)  # Max 40 points from OFI
        depth_confidence = min(abs(depth) * 100, 30)  # Max 30 points from depth
        spread_confidence = (
            20 if spread.get("spread_tight", False) else 0
        )  # Max 20 points from spread
        trend_confidence = (
            10 if spread.get("trend") == "tightening" else 0
        )  # Max 10 points from trend

        total_confidence = (
            ofi_confidence + depth_confidence + spread_confidence + trend_confidence
        )
        return min(total_confidence, 100.0)

    def _update_thresholds(self, spread: Dict):
        """Dynamically adjust thresholds based on market conditions."""
        spread_pct = spread.get("spread_pct", 0)

        # Adjust thresholds based on spread volatility
        if spread_pct > float(self.spread_threshold) * 2:  # Wide spread market
            self.ofi_threshold = Decimal("0.03")  # More conservative
            self.depth_threshold = Decimal("0.025")
        elif spread_pct < float(self.spread_threshold) * 0.5:  # Very tight spread
            self.ofi_threshold = Decimal("0.015")  # More sensitive
            self.depth_threshold = Decimal("0.01")

    def _neutral_signal(self, reason: str) -> Dict[str, Any]:
        """Return neutral signal when analysis fails."""
        return {
            "symbol": "unknown",
            "direction_bias": "neutral",
            "ofi_score": 0.0,
            "depth_imbalance": 0.0,
            "signal_strength": "weak",
            "confidence": 0.0,
            "spread_analysis": {
                "spread_pct": 0,
                "spread_tight": False,
                "trend": "stable",
            },
            "reason": reason,
            "timestamp": int(time.time() * 1000),
        }


# Convenience function for creating analyzer instances
def create_orderbook_analyzer(executor_client=None) -> OrderbookDirectionalAnalyzer:
    """Factory function to create orderbook analyzer."""
    return OrderbookDirectionalAnalyzer(executor_client)
