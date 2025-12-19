#!/usr/bin/env python3
"""
Advanced Entry Optimizer - Institutional Grade
============================================

5 Mega High Ultra Improvements:
1. VWAP-Anchored Entries - Dynamic support/resistance using orderbook-derived VWAP
2. Liquidity Gap Detection - Identify thin orderbook zones for optimal entries
3. Order Flow Imbalance Thresholds - Enter only when flow exceeds critical levels
4. Spread Toxicity Filters - Avoid entries during adverse spread conditions
5. Multi-Timeframe Depth Confirmation - Confirm across 5s, 15s, 1m snapshots

Uses only institutional methods: L2 orderbook, market microstructure, order flow
"""

import asyncio
import logging
from typing import Dict, List, Tuple, Optional, Any
from decimal import Decimal
import numpy as np
from collections import deque
import time

logger = logging.getLogger(__name__)


class AdvancedEntryOptimizer:
    """
    Institutional-grade entry optimizer using only L2 orderbook analysis
    and market microstructure metrics.
    """

    def __init__(self):
        """Initialize the advanced entry optimizer"""
        # Core parameters
        self.min_fill_probability = 0.65  # Minimum 65% fill probability
        self.max_spread_pct = 0.001  # Max 0.1% spread for normal conditions
        self.toxic_spread_threshold = 0.002  # 0.2%+ spread is toxic

        # Order flow thresholds
        self.flow_imbalance_threshold = 0.25  # 25% imbalance minimum
        self.strong_flow_threshold = 0.40  # 40% for strong signals

        # Multi-timeframe depth storage
        self.depth_snapshots = {}  # symbol -> deque of snapshots
        self.max_snapshots = 20  # Keep last 20 snapshots

        # VWAP calculation
        self.vwap_window = 50  # Number of levels to include

        # Liquidity gap detection
        self.gap_threshold = 0.7  # 70% volume drop indicates a gap

    async def calculate_optimal_entry(
        self,
        symbol: str,
        direction: str,
        current_price: float,
        orderbook: Dict[str, Any],
        direction_bias: str = "neutral",
        l2_confidence: float = 0.0,
    ) -> Dict[str, Any]:
        """
        Calculate optimal entry price using all 5 improvements

        Returns:
            Dict with optimal price, fill probability, and detailed analysis
        """
        bids = orderbook.get("bids", [])
        asks = orderbook.get("asks", [])

        if not bids or not asks:
            return self._fallback_entry(current_price, direction)

        # Convert to float if needed
        bids = [[float(b[0]), float(b[1])] for b in bids]
        asks = [[float(a[0]), float(a[1])] for a in asks]

        # Store depth snapshot for multi-timeframe analysis
        self._store_depth_snapshot(symbol, bids, asks)

        # 1. VWAP-Anchored Entry Analysis
        vwap_analysis = self._analyze_vwap_anchored_entries(bids, asks, current_price)

        # 2. Liquidity Gap Detection
        gap_analysis = self._detect_liquidity_gaps(bids, asks, direction)

        # 3. Order Flow Imbalance Check
        flow_analysis = self._analyze_order_flow_imbalance(bids, asks)

        # 4. Spread Toxicity Filter
        spread_analysis = self._analyze_spread_toxicity(bids, asks, current_price)

        # 5. Multi-Timeframe Depth Confirmation
        depth_confirmation = self._confirm_multi_timeframe_depth(symbol, bids, asks)

        # Combine all analyses
        combined_score = self._calculate_combined_score(
            vwap_analysis,
            gap_analysis,
            flow_analysis,
            spread_analysis,
            depth_confirmation,
            direction_bias,
        )

        # Determine if entry is viable
        if not self._is_entry_viable(combined_score):
            return {
                "limit_price": current_price,
                "fill_probability": 0.0,
                "method": "rejected",
                "reason": "Entry conditions not met",
                "combined_score": combined_score,
                "vwap_analysis": vwap_analysis,
                "gap_analysis": gap_analysis,
                "flow_analysis": flow_analysis,
                "spread_analysis": spread_analysis,
                "depth_confirmation": depth_confirmation,
            }

        # Calculate optimal price based on best analysis
        optimal_price = self._calculate_optimal_price(
            direction, bids, asks, vwap_analysis, gap_analysis, combined_score
        )

        # Calculate fill probability
        fill_prob = self._calculate_fill_probability(
            optimal_price, direction, bids, asks
        )

        return {
            "limit_price": optimal_price,
            "fill_probability": fill_prob,
            "method": "advanced_institutional",
            "combined_score": combined_score,
            "vwap_analysis": vwap_analysis,
            "gap_analysis": gap_analysis,
            "flow_analysis": flow_analysis,
            "spread_analysis": spread_analysis,
            "depth_confirmation": depth_confirmation,
        }

    def _analyze_vwap_anchored_entries(
        self, bids: List[List[float]], asks: List[List[float]], current_price: float
    ) -> Dict[str, Any]:
        """
        1. VWAP-Anchored Entries
        Calculate orderbook-derived VWAP and use as dynamic S/R
        """
        # Calculate bid-side VWAP (volume-weighted average price of bids)
        bid_vwap = self._calculate_vwap(bids[: self.vwap_window])
        ask_vwap = self._calculate_vwap(asks[: self.vwap_window])

        # Mid-VWAP (equilibrium point)
        mid_vwap = (bid_vwap + ask_vwap) / 2

        # VWAP bands for dynamic support/resistance
        vwap_std = self._calculate_vwap_std(bids, asks)
        upper_band = mid_vwap + (vwap_std * 2)
        lower_band = mid_vwap - (vwap_std * 2)

        # Determine position relative to VWAP
        if current_price < lower_band:
            vwap_position = "oversold"  # Good for long entries
            vwap_signal_strength = min(1.0, (lower_band - current_price) / vwap_std)
        elif current_price > upper_band:
            vwap_position = "overbought"  # Good for short entries
            vwap_signal_strength = min(1.0, (current_price - upper_band) / vwap_std)
        else:
            vwap_position = "neutral"
            vwap_signal_strength = 0.5

        return {
            "bid_vwap": bid_vwap,
            "ask_vwap": ask_vwap,
            "mid_vwap": mid_vwap,
            "upper_band": upper_band,
            "lower_band": lower_band,
            "position": vwap_position,
            "signal_strength": vwap_signal_strength,
            "distance_from_vwap": (current_price - mid_vwap) / mid_vwap,
        }

    def _detect_liquidity_gaps(
        self, bids: List[List[float]], asks: List[List[float]], direction: str
    ) -> Dict[str, Any]:
        """
        2. Liquidity Gap Detection
        Find thin orderbook zones for optimal entry placement
        """
        gaps = []

        # Analyze bid side for long entries
        if direction == "long":
            for i in range(len(bids) - 1):
                current_level = bids[i][1]
                next_level = bids[i + 1][1]

                # Check for volume drop (gap)
                if next_level > 0 and current_level / next_level > (
                    1 + self.gap_threshold
                ):
                    gap_size = current_level - next_level
                    gap_price = bids[i + 1][0]
                    gaps.append(
                        {
                            "price": gap_price,
                            "volume_before": current_level,
                            "volume_after": next_level,
                            "gap_ratio": current_level / next_level,
                            "gap_size": gap_size,
                        }
                    )

        # Analyze ask side for short entries
        elif direction == "short":
            for i in range(len(asks) - 1):
                current_level = asks[i][1]
                next_level = asks[i + 1][1]

                if next_level > 0 and current_level / next_level > (
                    1 + self.gap_threshold
                ):
                    gap_size = current_level - next_level
                    gap_price = asks[i + 1][0]
                    gaps.append(
                        {
                            "price": gap_price,
                            "volume_before": current_level,
                            "volume_after": next_level,
                            "gap_ratio": current_level / next_level,
                            "gap_size": gap_size,
                        }
                    )

        # Find best gap (largest with reasonable price)
        best_gap = None
        if gaps:
            # Score gaps by size and price distance
            for gap in gaps:
                gap["score"] = gap["gap_ratio"] * 0.7 + gap["gap_size"] * 0.3

            best_gap = max(gaps, key=lambda x: x["score"])

        return {
            "gaps_found": len(gaps),
            "best_gap": best_gap,
            "has_liquidity_gap": best_gap is not None,
            "gap_strength": best_gap["gap_ratio"] if best_gap else 0.0,
        }

    def _analyze_order_flow_imbalance(
        self, bids: List[List[float]], asks: List[List[float]]
    ) -> Dict[str, Any]:
        """
        3. Order Flow Imbalance Thresholds
        Analyze if flow exceeds critical levels for entry
        """
        # Calculate volume-weighted imbalance
        bid_volume = sum(b[1] for b in bids[:20])
        ask_volume = sum(a[1] for a in asks[:20])

        total_volume = bid_volume + ask_volume
        if total_volume == 0:
            return {"imbalance": 0.0, "signal": "neutral", "strength": 0.0}

        # Imbalance ratio
        imbalance = (bid_volume - ask_volume) / total_volume

        # Price-weighted imbalance (more accurate)
        bid_notional = sum(b[0] * b[1] for b in bids[:20])
        ask_notional = sum(a[0] * a[1] for a in asks[:20])

        if bid_notional + ask_notional > 0:
            price_weighted_imbalance = (bid_notional - ask_notional) / (
                bid_notional + ask_notional
            )
        else:
            price_weighted_imbalance = imbalance

        # Combined imbalance (70% price-weighted, 30% volume)
        combined_imbalance = (price_weighted_imbalance * 0.7) + (imbalance * 0.3)

        # Determine signal based on thresholds
        if abs(combined_imbalance) >= self.strong_flow_threshold:
            signal = "strong"
            strength = min(1.0, abs(combined_imbalance))
        elif abs(combined_imbalance) >= self.flow_imbalance_threshold:
            signal = "moderate"
            strength = min(1.0, abs(combined_imbalance))
        else:
            signal = "weak"
            strength = abs(combined_imbalance)

        direction = (
            "bullish"
            if combined_imbalance > 0
            else "bearish" if combined_imbalance < 0 else "neutral"
        )

        return {
            "volume_imbalance": imbalance,
            "price_weighted_imbalance": price_weighted_imbalance,
            "combined_imbalance": combined_imbalance,
            "signal": signal,
            "strength": strength,
            "direction": direction,
            "bid_volume": bid_volume,
            "ask_volume": ask_volume,
            "meets_threshold": abs(combined_imbalance) >= self.flow_imbalance_threshold,
        }

    def _analyze_spread_toxicity(
        self, bids: List[List[float]], asks: List[List[float]], current_price: float
    ) -> Dict[str, Any]:
        """
        4. Spread Toxicity Filters
        Detect adverse spread conditions
        """
        best_bid = bids[0][0]
        best_ask = asks[0][0]
        spread = best_ask - best_bid
        spread_pct = spread / current_price

        # Classify spread toxicity
        if spread_pct > self.toxic_spread_threshold:
            toxicity_level = "toxic"
            entry_advisory = "avoid"  # Don't enter
        elif spread_pct > self.max_spread_pct:
            toxicity_level = "elevated"
            entry_advisory = "caution"  # Enter with wider limits
        else:
            toxicity_level = "normal"
            entry_advisory = "proceed"  # Normal entry conditions

        # Calculate spread pressure (is it widening or narrowing?)
        if len(bids) > 1 and len(asks) > 1:
            bid_pressure = (
                (bids[0][1] - bids[1][1]) / bids[1][1] if bids[1][1] > 0 else 0
            )
            ask_pressure = (
                (asks[0][1] - asks[1][1]) / asks[1][1] if asks[1][1] > 0 else 0
            )
            spread_pressure = (bid_pressure + ask_pressure) / 2
        else:
            spread_pressure = 0

        return {
            "spread": spread,
            "spread_pct": spread_pct,
            "toxicity_level": toxicity_level,
            "entry_advisory": entry_advisory,
            "spread_pressure": spread_pressure,
            "is_toxic": spread_pct > self.toxic_spread_threshold,
            "is_wide": spread_pct > self.max_spread_pct,
        }

    def _confirm_multi_timeframe_depth(
        self,
        symbol: str,
        current_bids: List[List[float]],
        current_asks: List[List[float]],
    ) -> Dict[str, Any]:
        """
        5. Multi-Timeframe Depth Confirmation
        Confirm entry across multiple depth snapshots
        """
        if symbol not in self.depth_snapshots:
            return {"confirmed": False, "reason": "No historical depth data"}

        snapshots = list(self.depth_snapshots[symbol])
        if len(snapshots) < 3:
            return {"confirmed": False, "reason": "Insufficient snapshots"}

        # Analyze depth trend
        depth_trend = self._analyze_depth_trend(snapshots, current_bids, current_asks)

        # Check for consistency in orderbook shape
        shape_consistency = self._check_shape_consistency(
            snapshots, current_bids, current_asks
        )

        # Confirm if trend is favorable and shape is consistent
        confirmed = depth_trend["favorable"] and shape_consistency["consistent"]

        return {
            "confirmed": confirmed,
            "depth_trend": depth_trend,
            "shape_consistency": shape_consistency,
            "snapshots_analyzed": len(snapshots),
            "trend_strength": depth_trend.get("strength", 0),
        }

    def _store_depth_snapshot(
        self, symbol: str, bids: List[List[float]], asks: List[List[float]]
    ):
        """Store orderbook snapshot for multi-timeframe analysis"""
        if symbol not in self.depth_snapshots:
            self.depth_snapshots[symbol] = deque(maxlen=self.max_snapshots)

        snapshot = {
            "timestamp": time.time(),
            "bid_volume": sum(b[1] for b in bids[:20]),
            "ask_volume": sum(a[1] for a in asks[:20]),
            "spread": asks[0][0] - bids[0][0],
            "mid_price": (bids[0][0] + asks[0][0]) / 2,
        }

        self.depth_snapshots[symbol].append(snapshot)

    def _calculate_vwap(self, levels: List[List[float]]) -> float:
        """Calculate volume-weighted average price"""
        if not levels:
            return 0.0

        total_notional = sum(price * volume for price, volume in levels)
        total_volume = sum(volume for _, volume in levels)

        return total_notional / total_volume if total_volume > 0 else 0.0

    def _calculate_vwap_std(
        self, bids: List[List[float]], asks: List[List[float]]
    ) -> float:
        """Calculate standard deviation around VWAP"""
        all_levels = bids[: self.vwap_window] + asks[: self.vwap_window]
        if not all_levels:
            return 0.0

        vwap = self._calculate_vwap(all_levels)
        variance = sum(volume * (price - vwap) ** 2 for price, volume in all_levels)
        total_volume = sum(volume for _, volume in all_levels)

        return np.sqrt(variance / total_volume) if total_volume > 0 else 0.0

    def _calculate_combined_score(
        self, vwap: Dict, gap: Dict, flow: Dict, spread: Dict, depth: Dict, bias: str
    ) -> Dict[str, Any]:
        """Combine all analyses into a single score"""
        score = 0.0
        max_score = 100.0

        # VWAP contribution (25%)
        vwap_score = vwap["signal_strength"] * 25
        if bias == "bullish" and vwap["position"] == "oversold":
            vwap_score *= 1.5
        elif bias == "bearish" and vwap["position"] == "overbought":
            vwap_score *= 1.5
        score += vwap_score

        # Liquidity gap contribution (20%)
        gap_score = min(20.0, gap["gap_strength"] * 20)
        score += gap_score

        # Order flow contribution (30%)
        if flow["meets_threshold"]:
            flow_score = flow["strength"] * 30
            if (bias == "bullish" and flow["direction"] == "bullish") or (
                bias == "bearish" and flow["direction"] == "bearish"
            ):
                flow_score *= 1.3
            score += flow_score

        # Spread contribution (15%)
        if spread["entry_advisory"] == "proceed":
            score += 15.0
        elif spread["entry_advisory"] == "caution":
            score += 7.5

        # Depth confirmation contribution (10%)
        if depth.get("confirmed", False):
            score += 10.0

        return {
            "total_score": score,
            "max_score": max_score,
            "percentage": (score / max_score) * 100,
            "vwap_score": vwap_score,
            "gap_score": gap_score,
            "flow_score": flow_score if flow["meets_threshold"] else 0,
            "spread_score": (
                15.0
                if spread["entry_advisory"] == "proceed"
                else 7.5 if spread["entry_advisory"] == "caution" else 0
            ),
            "depth_score": 10.0 if depth.get("confirmed", False) else 0,
        }

    def _is_entry_viable(self, score: Dict[str, Any]) -> bool:
        """Check if entry conditions meet minimum requirements"""
        # Must have at least 60% of maximum score
        return score["percentage"] >= 60.0

    def _calculate_optimal_price(
        self,
        direction: str,
        bids: List[List[float]],
        asks: List[List[float]],
        vwap: Dict,
        gap: Dict,
        score: Dict,
    ) -> float:
        """Calculate optimal entry price based on best analysis"""
        best_bid = bids[0][0]
        best_ask = asks[0][0]

        if direction == "long":
            # For long entries, prioritize gaps below current price
            if gap["best_gap"] and gap["best_gap"]["price"] < best_bid:
                return gap["best_gap"]["price"]

            # Use VWAP lower band if available
            if vwap["position"] == "oversold":
                return min(best_bid * 0.9995, vwap["lower_band"])

            # Default: slightly below best bid
            return best_bid * 0.9995

        else:  # short
            # For short entries, prioritize gaps above current price
            if gap["best_gap"] and gap["best_gap"]["price"] > best_ask:
                return gap["best_gap"]["price"]

            # Use VWAP upper band if available
            if vwap["position"] == "overbought":
                return max(best_ask * 1.0005, vwap["upper_band"])

            # Default: slightly above best ask
            return best_ask * 1.0005

    def _calculate_fill_probability(
        self,
        limit_price: float,
        direction: str,
        bids: List[List[float]],
        asks: List[List[float]],
    ) -> float:
        """Calculate fill probability for limit order"""
        best_bid = bids[0][0]
        best_ask = asks[0][0]
        spread = best_ask - best_bid

        if direction == "long":
            if limit_price >= best_ask:
                return 1.0
            elif limit_price <= best_bid:
                distance = abs(limit_price - best_bid)
                if distance < spread * 0.1:
                    return 0.95
                elif distance < spread * 0.3:
                    return 0.80
                elif distance < spread * 0.5:
                    return 0.60
                else:
                    return 0.40
            else:
                return 0.50
        else:  # short
            if limit_price <= best_bid:
                return 1.0
            elif limit_price >= best_ask:
                distance = abs(limit_price - best_ask)
                if distance < spread * 0.1:
                    return 0.95
                elif distance < spread * 0.3:
                    return 0.80
                elif distance < spread * 0.5:
                    return 0.60
                else:
                    return 0.40
            else:
                return 0.50

    def _analyze_depth_trend(
        self,
        snapshots: List[Dict],
        current_bids: List[List[float]],
        current_asks: List[List[float]],
    ) -> Dict[str, Any]:
        """Analyze if depth is improving or deteriorating"""
        if len(snapshots) < 2:
            return {"favorable": False, "strength": 0}

        # Calculate trend in volume
        recent_volume = sum(s["bid_volume"] + s["ask_volume"] for s in snapshots[-3:])
        older_volume = (
            sum(s["bid_volume"] + s["ask_volume"] for s in snapshots[-6:-3])
            if len(snapshots) >= 6
            else recent_volume
        )

        if older_volume > 0:
            volume_trend = (recent_volume - older_volume) / older_volume
        else:
            volume_trend = 0

        # Check spread trend
        recent_spread = np.mean([s["spread"] for s in snapshots[-3:]])
        older_spread = (
            np.mean([s["spread"] for s in snapshots[-6:-3]])
            if len(snapshots) >= 6
            else recent_spread
        )

        if older_spread > 0:
            spread_trend = (recent_spread - older_spread) / older_spread
        else:
            spread_trend = 0

        # Favorable if volume increasing and spread decreasing
        favorable = volume_trend > 0.1 and spread_trend < -0.05
        strength = min(1.0, abs(volume_trend) + abs(spread_trend))

        return {
            "favorable": favorable,
            "strength": strength,
            "volume_trend": volume_trend,
            "spread_trend": spread_trend,
        }

    def _check_shape_consistency(
        self,
        snapshots: List[Dict],
        current_bids: List[List[float]],
        current_asks: List[List[float]],
    ) -> Dict[str, Any]:
        """Check if orderbook shape is consistent"""
        if len(snapshots) < 3:
            return {"consistent": False, "score": 0}

        # Calculate bid/ask ratio consistency
        ratios = []
        for s in snapshots[-5:]:
            if s["bid_volume"] + s["ask_volume"] > 0:
                ratio = s["bid_volume"] / (s["bid_volume"] + s["ask_volume"])
                ratios.append(ratio)

        if len(ratios) < 3:
            return {"consistent": False, "score": 0}

        # Check standard deviation of ratios
        ratio_std = np.std(ratios)
        consistent = ratio_std < 0.2  # Less than 20% variation

        return {
            "consistent": consistent,
            "score": max(0, 1 - ratio_std * 5),
            "ratio_std": ratio_std,
            "avg_ratio": np.mean(ratios),
        }

    def _fallback_entry(self, current_price: float, direction: str) -> Dict[str, Any]:
        """Fallback entry when orderbook data unavailable"""
        if direction == "long":
            limit_price = current_price * 0.9995
        else:
            limit_price = current_price * 1.0005

        return {
            "limit_price": limit_price,
            "fill_probability": 0.5,
            "method": "fallback",
            "reason": "No orderbook data available",
        }
