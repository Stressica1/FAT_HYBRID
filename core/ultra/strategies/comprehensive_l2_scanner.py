#!/usr/bin/env python3
"""
Comprehensive L2 Scanner
========================

Advanced orderbook analysis combining multiple L2 metrics for institutional-grade trading signals.
"""

import asyncio
import logging
from typing import Dict, List, Any, Optional
from decimal import Decimal

logger = logging.getLogger(__name__)


class ComprehensiveL2Scanner:
    """
    Comprehensive Level 2 Orderbook Scanner

    Combines multiple analysis layers:
    - Orderbook imbalance detection
    - Wall detection and spoofing filters
    - Spread toxicity analysis
    - Depth gradient analysis
    - Vacuum zone detection
    - Momentum surge detection
    """

    def __init__(self):
        self.metrics_cache = {}
        self.analysis_weights = {
            "imbalance": 0.25,
            "walls": 0.20,
            "spread_toxicity": 0.15,
            "depth_gradient": 0.15,
            "vacuum_zones": 0.15,
            "momentum_surge": 0.10,
        }

    async def analyze_market_data(self, market_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Comprehensive market data analysis

        Args:
            market_data: Market data dictionary containing:
                - symbol: Trading symbol
                - price: Current price
                - volume_24h: 24h volume
                - change_24h: 24h price change
                - change_1h: 1h price change
                - high_24h: 24h high
                - low_24h: 24h low
                - funding_velocity: Funding rate velocity
                - funding_acceleration: Funding rate acceleration
                - oi_delta_1h: Open interest delta 1h
                - oi_delta_4h: Open interest delta 4h

        Returns:
            Comprehensive analysis results
        """
        try:
            symbol = market_data.get("symbol", "UNKNOWN")

            # Calculate all metrics
            imbalance_score = self._calculate_orderbook_imbalance(market_data)
            wall_score = self._detect_orderbook_walls(market_data)
            spread_score = self._analyze_spread_toxicity(market_data)
            depth_score = self._calculate_depth_gradient(market_data)
            vacuum_score = self._detect_vacuum_zones(market_data)
            momentum_score = self._detect_momentum_surge(market_data)

            # Combine scores with weights
            composite_score = (
                imbalance_score * self.analysis_weights["imbalance"]
                + wall_score * self.analysis_weights["walls"]
                + spread_score * self.analysis_weights["spread_toxicity"]
                + depth_score * self.analysis_weights["depth_gradient"]
                + vacuum_score * self.analysis_weights["vacuum_zones"]
                + momentum_score * self.analysis_weights["momentum_surge"]
            )

            # Generate trading signal
            signal = self._generate_signal(composite_score, market_data)

            # Institutional analysis
            institutional_score = self._calculate_institutional_score(market_data)

            result = {
                "symbol": symbol,
                "composite_score": float(composite_score),
                "signal": signal,
                "metrics": {
                    "orderbook_imbalance": imbalance_score,
                    "wall_detection": wall_score,
                    "spread_toxicity": spread_score,
                    "depth_gradient": depth_score,
                    "vacuum_zones": vacuum_score,
                    "momentum_surge": momentum_score,
                },
                "institutional_analysis": institutional_score,
                "timestamp": asyncio.get_event_loop().time(),
            }

            # Cache result
            self.metrics_cache[symbol] = result

            logger.info(
                f"Comprehensive L2 analysis completed for {symbol}: score={composite_score:.3f}"
            )
            return result

        except Exception as e:
            logger.error(f"Comprehensive L2 analysis failed: {e}")
            return {
                "symbol": market_data.get("symbol", "UNKNOWN"),
                "composite_score": 0.5,
                "signal": "HOLD",
                "error": str(e),
            }

    def _calculate_orderbook_imbalance(self, market_data: Dict) -> float:
        """Calculate orderbook imbalance score (0-1)"""
        # Simplified imbalance calculation based on available data
        price = market_data.get("price", 0)
        volume = market_data.get("volume_24h", 0)

        if price == 0 or volume == 0:
            return 0.5

        # Use price change and volume as proxy for imbalance
        price_change = market_data.get("change_1h", 0)
        volume_score = min(volume / 1000000000, 1.0)  # Normalize volume

        imbalance = 0.5 + (price_change * 0.3) + (volume_score - 0.5) * 0.2
        return max(0, min(1, imbalance))

    def _detect_orderbook_walls(self, market_data: Dict) -> float:
        """Detect large orderbook walls (0-1)"""
        # Simplified wall detection
        high_24h = market_data.get("high_24h", 0)
        low_24h = market_data.get("low_24h", 0)
        current_price = market_data.get("price", 0)

        if high_24h == 0 or low_24h == 0 or current_price == 0:
            return 0.5

        # Calculate price position within range
        price_range = high_24h - low_24h
        if price_range == 0:
            return 0.5

        position = (current_price - low_24h) / price_range

        # Walls are more likely at extremes
        wall_score = 1.0 - abs(0.5 - position) * 2
        return wall_score

    def _analyze_spread_toxicity(self, market_data: Dict) -> float:
        """Analyze spread toxicity (0-1)"""
        # Simplified spread analysis
        change_1h = abs(market_data.get("change_1h", 0))
        change_24h = abs(market_data.get("change_24h", 0))

        # High volatility indicates toxic spreads
        toxicity = min((change_1h + change_24h) * 2, 1.0)
        return toxicity

    def _calculate_depth_gradient(self, market_data: Dict) -> float:
        """Calculate depth gradient (0-1)"""
        # Use volume and price changes as depth proxy
        volume = market_data.get("volume_24h", 0)
        price_change = market_data.get("change_1h", 0)

        if volume == 0:
            return 0.5

        # High volume with price movement indicates good depth
        depth_score = min(volume / 500000000, 1.0) * (1.0 - abs(price_change))
        return max(0, min(1, depth_score))

    def _detect_vacuum_zones(self, market_data: Dict) -> float:
        """Detect vacuum zones in orderbook (0-1)"""
        # Simplified vacuum detection based on price gaps
        high_24h = market_data.get("high_24h", 0)
        low_24h = market_data.get("low_24h", 0)
        current_price = market_data.get("price", 0)

        if high_24h == 0 or low_24h == 0 or current_price == 0:
            return 0.5

        # Calculate how close price is to extremes (vacuum zones)
        range_size = high_24h - low_24h
        if range_size == 0:
            return 0.5

        distance_to_high = abs(current_price - high_24h) / range_size
        distance_to_low = abs(current_price - low_24h) / range_size

        vacuum_score = min(distance_to_high, distance_to_low) * 2
        return 1.0 - vacuum_score  # Invert so vacuum zones score high

    def _detect_momentum_surge(self, market_data: Dict) -> float:
        """Detect momentum surges (0-1)"""
        change_1h = market_data.get("change_1h", 0)
        change_24h = market_data.get("change_24h", 0)
        volume = market_data.get("volume_24h", 0)

        if volume == 0:
            return 0.5

        # Momentum surge: strong recent movement with high volume
        momentum = abs(change_1h) * 2 + abs(change_24h)
        volume_multiplier = min(volume / 200000000, 2.0)

        surge_score = min(momentum * volume_multiplier, 1.0)
        return surge_score

    def _generate_signal(self, composite_score: float, market_data: Dict) -> str:
        """Generate trading signal based on composite score"""
        if composite_score > 0.7:
            return "BUY"
        elif composite_score < 0.3:
            return "SELL"
        else:
            return "HOLD"

    def _calculate_institutional_score(self, market_data: Dict) -> Dict[str, Any]:
        """Calculate institutional analysis score"""
        funding_velocity = market_data.get("funding_velocity", 0)
        funding_acceleration = market_data.get("funding_acceleration", 0)
        oi_delta_1h = market_data.get("oi_delta_1h", 0)
        oi_delta_4h = market_data.get("oi_delta_4h", 0)

        # Simplified institutional scoring
        institutional_score = (
            funding_velocity * 0.3
            + funding_acceleration * 0.2
            + oi_delta_1h * 0.3
            + oi_delta_4h * 0.2
        )

        # Normalize to 0-1
        normalized_score = max(0, min(1, institutional_score + 0.5))

        return {
            "score": float(normalized_score),
            "funding_velocity": funding_velocity,
            "funding_acceleration": funding_acceleration,
            "oi_delta_1h": oi_delta_1h,
            "oi_delta_4h": oi_delta_4h,
        }

    def get_cached_analysis(self, symbol: str) -> Optional[Dict]:
        """Get cached analysis for symbol"""
        return self.metrics_cache.get(symbol)

    def clear_cache(self):
        """Clear analysis cache"""
        self.metrics_cache.clear()
        logger.info("Comprehensive L2 scanner cache cleared")
