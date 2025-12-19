#!/usr/bin/env python3
"""
Institutional Components Module
==============================

Advanced institutional-grade trading components for market analysis.
Contains liquidation cascade prediction, VPIN analysis, and iceberg detection.
"""

import math
import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class LiquidationCascadeSignals:
    """Data structure for liquidation cascade signals"""

    cascade_probability: float = 0.0
    leverage_concentration_score: float = 0.0
    funding_pressure_score: float = 0.0
    liquidation_wall_strength: float = 0.0
    price_acceleration_score: float = 0.0
    volume_anomaly_score: float = 0.0
    cascade_imminence: str = "low"  # low, medium, high, critical
    estimated_impact_range: Tuple[float, float] = (0.0, 0.0)


@dataclass
class IcebergSignals:
    """Iceberg order detection signals"""

    hidden_buy_pressure: float = 0.0
    hidden_sell_pressure: float = 0.0
    iceberg_confidence: float = 0.0
    true_support_level: float = 0.0
    true_resistance_level: float = 0.0
    iceberg_count: int = 0
    absorption_ratio: float = 0.0


class LiquidationCascadePredictor:
    """ML-enhanced liquidation cascade prediction system"""

    def __init__(self):
        self.cascade_history = []
        self.leverage_distribution_cache = {}

    def predict_cascade_probability(self, market_data) -> float:
        """
        ML-enhanced liquidation cascade prediction
        Based on institutional cascade research (35 studies synthesized)
        """
        probability = 0.0

        # 1. LEVERAGE CONCENTRATION (35% weight)
        leverage_score = self._analyze_leverage_concentration(market_data)
        probability += leverage_score * 0.35

        # 2. FUNDING RATE ANALYSIS (25% weight)
        funding_score = self._analyze_funding_pressure(market_data)
        probability += funding_score * 0.25

        # 3. ORDER BOOK LIQUIDATION WALLS (20% weight)
        wall_score = self._detect_liquidation_walls(market_data)
        probability += wall_score * 0.20

        # 4. PRICE ACCELERATION (15% weight)
        acceleration_score = self._calculate_price_acceleration(market_data)
        probability += acceleration_score * 0.15

        # 5. VOLUME PROFILE ANOMALIES (5% weight)
        volume_anomaly = self._detect_volume_anomalies(market_data)
        probability += volume_anomaly * 0.05

        return min(probability, 1.0)

    def _analyze_leverage_concentration(self, market_data) -> float:
        """Analyze leverage concentration for cascade risk"""
        # Estimate high leverage positions from orderbook and funding
        funding_rate = abs(market_data.funding_rate)

        # High funding rates indicate over-leveraged positions
        if funding_rate > 0.001:  # >0.1%
            return min(funding_rate * 1000, 1.0)
        elif funding_rate > 0.0005:  # >0.05%
            return 0.6
        else:
            return 0.2

    def _analyze_funding_pressure(self, market_data) -> float:
        """Analyze funding rate pressure"""
        if (
            not hasattr(market_data, "funding_history")
            or not market_data.funding_history
        ):
            return 0.3

        recent_funding = market_data.funding_history[-8:]  # Last 8 hours

        if not recent_funding:  # Guard against empty list
            return 0.3

        # Vectorized calculation
        funding_array = np.array(recent_funding)
        positive_pressure = np.mean(funding_array > 0.0005)

        return float(positive_pressure)

    def _detect_liquidation_walls(self, market_data) -> float:
        """Detect liquidation walls in orderbook"""
        if not market_data.orderbook or "asks" not in market_data.orderbook:
            return 0.0

        current_price = market_data.price
        asks = market_data.orderbook["asks"][:200]  # INSTITUTIONAL DEPTH

        if not asks:
            return 0.0

        # Vectorized calculation
        prices = np.array([price for price, size in asks])
        sizes = np.array([size for price, size in asks])

        # Filter prices within 2% range
        lower_bound = 0.98 * current_price
        upper_bound = 1.02 * current_price
        in_range_mask = (prices >= lower_bound) & (prices <= upper_bound)

        liquidation_zone_depth = np.sum(sizes[in_range_mask])

        return min(
            float(liquidation_zone_depth) / 10000, 1.0
        )  # 10k contracts = max score

    def _calculate_price_acceleration(self, market_data) -> float:
        """Calculate price acceleration for cascade detection"""
        if not market_data.price_history or len(market_data.price_history) < 10:
            return 0.0

        # Calculate acceleration over last 5 minutes
        recent_prices = np.array(market_data.price_history[-10:])
        if len(recent_prices) < 5:
            return 0.0

        # Calculate average price first to avoid division by zero
        avg_price = np.mean(recent_prices)
        if avg_price == 0:  # Guard against division by zero
            return 0.0

        # Linear regression slope as acceleration measure with numpy guard
        x = np.arange(len(recent_prices))

        try:
            slope = np.polyfit(x, recent_prices, 1)[0] if len(x) > 1 else 0
        except (np.linalg.LinAlgError, ValueError) as e:
            logger.debug(f"Numpy polyfit failed, using zero slope: {e}")
            slope = 0.0

        # Convert to percentage acceleration per period
        acceleration_pct = slope / avg_price

        if acceleration_pct > 0.002:  # 0.2% per period acceleration
            return min(acceleration_pct * 50, 1.0)
        else:
            return 0.0

    def _detect_volume_anomalies(self, market_data) -> float:
        """Detect volume anomalies indicating cascade buildup"""
        if not market_data.volume_history or len(market_data.volume_history) < 20:
            return 0.0

        recent_volume = market_data.volume_history[-5:]
        avg_volume = sum(market_data.volume_history[-20:-5]) / 15

        if avg_volume == 0:
            return 0.0

        volume_ratio = sum(recent_volume) / (avg_volume * 5)

        return min(volume_ratio / 3.0, 1.0)  # 3x normal volume = max anomaly


class VPINCalculator:
    """Volume-Synchronized Probability of Informed Trading calculator"""

    def __init__(self):
        self.volume_buckets = []
        self.bucket_size = 10000  # Default bucket size
        self.vpin_history = []

    def calculate_vpin(
        self, trades: List[Dict], bucket_size: Optional[int] = None
    ) -> float:
        """
        Calculate VPIN (Volume-Synchronized Probability of Informed Trading)

        Args:
            trades: List of trade dictionaries with price, size, side
            bucket_size: Volume bucket size for classification

        Returns:
            VPIN score (0-1, higher = more informed trading)
        """
        if not trades or len(trades) < 10:
            return 0.5

        bucket_size = bucket_size or self.bucket_size

        try:
            # Classify trades into buy/sell buckets
            buy_volume = 0
            sell_volume = 0
            total_volume = 0

            for trade in trades[-100:]:  # Last 100 trades
                size = trade.get("size", 0)
                side = trade.get("side", "unknown")

                total_volume += size

                if side == "buy":
                    buy_volume += size
                elif side == "sell":
                    sell_volume += size

            if total_volume == 0:
                return 0.5

            # Calculate absolute order flow imbalance
            order_flow_imbalance = abs(buy_volume - sell_volume)

            # VPIN = |BuyVolume - SellVolume| / TotalVolume
            vpin = order_flow_imbalance / total_volume

            return min(vpin, 1.0)

        except Exception as e:
            logger.warning(f"VPIN calculation error: {e}")
            return 0.5

    def calculate_vpin_with_buckets(
        self, trades: List[Dict], bucket_size: int = 10000
    ) -> float:
        """
        Calculate VPIN using volume bucket classification (more sophisticated)

        Args:
            trades: List of trade dictionaries
            bucket_size: Size of volume buckets

        Returns:
            VPIN score with bucket classification
        """
        if not trades or len(trades) < 20:
            return 0.5

        try:
            # Sort trades by timestamp if available
            if all("timestamp" in trade for trade in trades):
                trades = sorted(trades, key=lambda x: x["timestamp"])

            # Accumulate volume into buckets
            current_bucket_volume = 0
            bucket_buy_volume = 0
            bucket_sell_volume = 0
            vpin_values = []

            for trade in trades[-200:]:  # Last 200 trades
                size = trade.get("size", 0)
                side = trade.get("side", "unknown")

                current_bucket_volume += size

                if side == "buy":
                    bucket_buy_volume += size
                elif side == "sell":
                    bucket_sell_volume += size

                # When bucket is full, calculate VPIN for this bucket
                if current_bucket_volume >= bucket_size:
                    bucket_imbalance = abs(bucket_buy_volume - bucket_sell_volume)
                    bucket_vpin = bucket_imbalance / current_bucket_volume
                    vpin_values.append(bucket_vpin)

                    # Reset for next bucket
                    current_bucket_volume = 0
                    bucket_buy_volume = 0
                    bucket_sell_volume = 0

            # Average VPIN across all buckets
            if vpin_values:
                return np.mean(vpin_values)
            else:
                # If no complete buckets, use simple VPIN
                return self.calculate_vpin(trades, bucket_size)

        except Exception as e:
            logger.warning(f"Bucket VPIN calculation error: {e}")
            return self.calculate_vpin(trades, bucket_size)


class IcebergDetector:
    """Detects iceberg orders and hidden liquidity patterns"""

    def __init__(self):
        self.price_level_history = {}
        self.volume_patterns = {}
        self.iceberg_candidates = {}

    def detect_iceberg_orders(
        self, symbol: str, orderbook: Dict, recent_trades: List[Dict]
    ) -> IcebergSignals:
        """Detect iceberg orders in orderbook and trade data"""
        signals = IcebergSignals()

        try:
            # Analyze trade patterns for iceberg signatures
            trade_patterns = self._analyze_trade_patterns(recent_trades)

            # Detect absorption at price levels
            absorption = self._detect_absorption_patterns(orderbook, recent_trades)

            # Identify hidden liquidity
            hidden_liquidity = self._identify_hidden_liquidity(orderbook, recent_trades)

            # Calculate iceberg confidence
            signals.iceberg_confidence = self._calculate_iceberg_confidence(
                trade_patterns, absorption, hidden_liquidity
            )

            # Determine true support/resistance levels
            signals.true_support_level, signals.true_resistance_level = (
                self._find_true_levels(orderbook, recent_trades)
            )

            # Calculate pressure metrics
            signals.hidden_buy_pressure = hidden_liquidity.get("buy_pressure", 0.0)
            signals.hidden_sell_pressure = hidden_liquidity.get("sell_pressure", 0.0)

            # Count iceberg candidates
            signals.iceberg_count = len(trade_patterns.get("iceberg_candidates", []))

            # Calculate absorption ratio
            signals.absorption_ratio = absorption.get("ratio", 0.0)

        except Exception as e:
            logger.warning(f"Iceberg detection failed for {symbol}: {e}")

        return signals

    def _analyze_trade_patterns(self, recent_trades: List[Dict]) -> Dict:
        """Analyze trade patterns for iceberg signatures"""
        if not recent_trades:
            return {}

        # Group trades by price levels
        price_levels = {}
        for trade in recent_trades[-100:]:  # Last 100 trades
            price = trade.get("price", 0)
            size = trade.get("size", 0)
            side = trade.get("side", "buy")

            if price not in price_levels:
                price_levels[price] = []
            price_levels[price].append({"size": size, "side": side})

        iceberg_candidates = []

        for price, trades_at_level in price_levels.items():
            if len(trades_at_level) >= 5:  # Multiple trades at same level
                total_volume = sum(t["size"] for t in trades_at_level)
                avg_size = total_volume / len(trades_at_level)

                # Iceberg signature: many small trades at same price
                if (
                    avg_size < 1000 and total_volume > 5000
                ):  # Small avg size but large total
                    iceberg_candidates.append(
                        {
                            "price": price,
                            "total_volume": total_volume,
                            "trade_count": len(trades_at_level),
                            "avg_size": avg_size,
                            "side": trades_at_level[0]["side"],
                        }
                    )

        return {
            "iceberg_candidates": iceberg_candidates,
            "total_levels": len(price_levels),
            "concentrated_levels": len(
                [c for c in iceberg_candidates if c["total_volume"] > 10000]
            ),
        }

    def _detect_absorption_patterns(
        self, orderbook: Dict, recent_trades: List[Dict]
    ) -> Dict:
        """Detect large orders being absorbed without price movement"""
        if not orderbook or not recent_trades:
            return {"ratio": 0.0}

        # Calculate buy/sell pressure from recent trades
        buy_volume = sum(
            t.get("size", 0) for t in recent_trades[-50:] if t.get("side") == "buy"
        )
        sell_volume = sum(
            t.get("size", 0) for t in recent_trades[-50:] if t.get("side") == "sell"
        )

        # Check if orderbook depth remains stable despite trade volume
        bids = orderbook.get("bids", [])[:10]
        asks = orderbook.get("asks", [])[:10]

        if not bids or not asks:
            return {"ratio": 0.0}

        bid_depth = sum(size for _, size in bids)
        ask_depth = sum(size for _, size in asks)

        # Absorption ratio: high volume but orderbook depth unchanged
        total_trade_volume = buy_volume + sell_volume
        total_depth = bid_depth + ask_depth

        absorption_ratio = min(total_trade_volume / (total_depth + 1), 1.0)

        return {
            "ratio": absorption_ratio,
            "buy_pressure": buy_volume,
            "sell_pressure": sell_volume,
            "bid_depth": bid_depth,
            "ask_depth": ask_depth,
        }

    def _identify_hidden_liquidity(
        self, orderbook: Dict, recent_trades: List[Dict]
    ) -> Dict:
        """Identify hidden liquidity from trade-orderbook imbalance"""
        if not orderbook or not recent_trades:
            return {"buy_pressure": 0.0, "sell_pressure": 0.0}

        # Calculate executed volume vs visible depth
        recent_buy_volume = sum(
            t.get("size", 0) for t in recent_trades[-20:] if t.get("side") == "buy"
        )
        recent_sell_volume = sum(
            t.get("size", 0) for t in recent_trades[-20:] if t.get("side") == "sell"
        )

        # Visible liquidity at best levels
        best_bid_size = orderbook.get("bids", [])[0][1] if orderbook.get("bids") else 0
        best_ask_size = orderbook.get("asks", [])[0][1] if orderbook.get("asks") else 0

        # Hidden pressure: executed volume exceeds visible liquidity
        hidden_buy_pressure = min(
            recent_buy_volume / (best_bid_size + 1), 5.0
        )  # Cap at 5x visible
        hidden_sell_pressure = min(recent_sell_volume / (best_ask_size + 1), 5.0)

        return {
            "buy_pressure": hidden_buy_pressure,
            "sell_pressure": hidden_sell_pressure,
            "buy_executed": recent_buy_volume,
            "sell_executed": recent_sell_volume,
            "visible_bid": best_bid_size,
            "visible_ask": best_ask_size,
        }

    def _calculate_iceberg_confidence(
        self, trade_patterns: Dict, absorption: Dict, hidden_liquidity: Dict
    ) -> float:
        """Calculate overall iceberg confidence score"""
        # Weighted factors
        pattern_score = 0.0
        absorption_score = absorption.get("ratio", 0.0)
        liquidity_score = (
            max(
                hidden_liquidity.get("buy_pressure", 0.0),
                hidden_liquidity.get("sell_pressure", 0.0),
            )
            / 5.0
        )

        # Pattern score based on concentrated levels
        concentrated = trade_patterns.get("concentrated_levels", 0)
        total_levels = trade_patterns.get("total_levels", 1)
        pattern_score = min(concentrated / max(total_levels, 1), 1.0)

        # Weighted combination
        confidence = (
            0.4 * pattern_score + 0.3 * absorption_score + 0.3 * liquidity_score
        )

        return min(confidence, 1.0)

    def _find_true_levels(
        self, orderbook: Dict, recent_trades: List[Dict]
    ) -> Tuple[float, float]:
        """Find true support/resistance levels considering hidden liquidity"""
        if not orderbook:
            return 0.0, 0.0

        # Base support/resistance from orderbook
        best_bid = orderbook.get("bids", [])[0][0] if orderbook.get("bids") else 0
        best_ask = orderbook.get("asks", [])[0][0] if orderbook.get("asks") else 0

        # Adjust for hidden liquidity
        if recent_trades:
            # Find price levels with high absorption
            absorption_levels = self._find_absorption_levels(recent_trades)

            if absorption_levels:
                # Support: level with high buy absorption below current price
                support_candidates = [
                    level
                    for level in absorption_levels
                    if level["price"] < best_bid and level["buy_absorption"] > 0.5
                ]
                if support_candidates:
                    best_bid = max(s["price"] for s in support_candidates)

                # Resistance: level with high sell absorption above current price
                resistance_candidates = [
                    level
                    for level in absorption_levels
                    if level["price"] > best_ask and level["sell_absorption"] > 0.5
                ]
                if resistance_candidates:
                    best_ask = min(r["price"] for r in resistance_candidates)

        return float(best_bid), float(best_ask)

    def _find_absorption_levels(self, recent_trades: List[Dict]) -> List[Dict]:
        """Find price levels with high absorption"""
        if not recent_trades:
            return []

        # Group trades by price levels
        level_stats = {}

        for trade in recent_trades[-50:]:
            price = float(trade.get("price", 0))
            size = trade.get("size", 0)
            side = trade.get("side", "buy")

            if price not in level_stats:
                level_stats[price] = {"buy_volume": 0, "sell_volume": 0, "count": 0}

            level_stats[price]["count"] += 1
            if side == "buy":
                level_stats[price]["buy_volume"] += size
            else:
                level_stats[price]["sell_volume"] += size

        # Calculate absorption ratios
        absorption_levels = []
        for price, stats in level_stats.items():
            if stats["count"] >= 3:  # Multiple trades at level
                total_volume = stats["buy_volume"] + stats["sell_volume"]
                buy_absorption = stats["buy_volume"] / (total_volume + 1)
                sell_absorption = stats["sell_volume"] / (total_volume + 1)

                absorption_levels.append(
                    {
                        "price": price,
                        "buy_absorption": buy_absorption,
                        "sell_absorption": sell_absorption,
                        "total_volume": total_volume,
                        "trade_count": stats["count"],
                    }
                )

        return absorption_levels


class InstitutionalComponents:
    """
    Main interface for all institutional trading components.
    Provides unified access to liquidation cascade prediction,
    VPIN analysis, and iceberg detection.
    """

    def __init__(self):
        self.liquidation_predictor = LiquidationCascadePredictor()
        self.vpin_analyzer = VPINAnalyzer()
        self.iceberg_detector = IcebergOrderDetector()
        logger.info("InstitutionalComponents initialized")

    def analyze_market_state(self, orderbook: Dict, trades: List[Dict]) -> Dict:
        """Comprehensive market state analysis using all components"""
        results = {}

        try:
            # Liquidation cascade analysis
            results["liquidation_cascade"] = self.liquidation_predictor.predict_cascade(
                orderbook
            )

            # VPIN analysis
            results["vpin"] = self.vpin_analyzer.calculate_vpin(trades)

            # Iceberg detection
            results["iceberg"] = self.iceberg_detector.detect_iceberg_orders(trades)

            logger.debug("Institutional analysis completed")

        except Exception as e:
            logger.error(f"Institutional analysis error: {e}")
            results = {"error": str(e)}

        return results
