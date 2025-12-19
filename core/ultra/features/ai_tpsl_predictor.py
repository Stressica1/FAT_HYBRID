"""
AI-Powered TP/SL Predictor using Orderbook Microstructure

Uses L2 orderbook features to predict optimal support/resistance levels
instead of arbitrary fixed percentages.
"""

import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class TPSLPrediction:
    """AI-predicted TP/SL levels with confidence."""

    tp_price: float
    sl_price: float
    tp_confidence: float  # 0-1, how confident we are in TP level
    sl_confidence: float  # 0-1, how confident we are in SL level
    tp_reason: str  # "wall", "liquidity_gap", "absorption"
    sl_reason: str  # "wall", "liquidity_gap", "absorption"


class AITPSLPredictor:
    """
    Predicts optimal TP/SL levels using orderbook microstructure analysis.

    Instead of fixed percentages, uses:
    - Support/Resistance from significant walls
    - Liquidity gaps for stop levels
    - Absorption zones for profit targets
    """

    def __init__(self):
        self.min_tp_distance = 0.002  # 0.2% minimum TP distance
        self.min_sl_distance = 0.001  # 0.1% minimum SL distance
        self.max_levels = 200  # Use full L2 orderbook for maximum accuracy
        self.tp_buffer = 0.0005  # 0.05% buffer to prevent missing TP by tiny margins
        self.sl_buffer = 0.0003  # 0.03% buffer for SL safety
        self.leverage = 35  # Default leverage for SL risk calculation

    def predict_tpsl(
        self,
        side: str,
        entry_price: float,
        orderbook: Dict,
        signal_strength: float = 0.8,
    ) -> TPSLPrediction:
        """
        Predict optimal TP/SL levels for a position.

        Args:
            side: "long" or "short"
            entry_price: Current entry price
            orderbook: Full orderbook with bids/asks
            signal_strength: Signal strength (0-1) for risk adjustment

        Returns:
            TPSLPrediction with predicted levels and confidence
        """
        bids = orderbook.get("bids", [])[: self.max_levels]
        asks = orderbook.get("asks", [])[: self.max_levels]

        if not bids or not asks:
            return self._fallback_prediction(side, entry_price)

        if side.lower() == "long":
            return self._predict_long_tpsl(entry_price, bids, asks, signal_strength)
        else:
            return self._predict_short_tpsl(entry_price, bids, asks, signal_strength)

    def _predict_long_tpsl(
        self,
        entry_price: float,
        bids: List[List],
        asks: List[List],
        signal_strength: float,
    ) -> TPSLPrediction:
        """Predict TP/SL for long position."""

        # TP: Look for resistance levels above entry
        tp_price, tp_confidence, tp_reason = self._find_resistance_level(
            entry_price, asks, signal_strength
        )

        # SL: Look for support levels below entry
        sl_price, sl_confidence, sl_reason = self._find_support_level(
            entry_price, bids, signal_strength
        )

        # Ensure minimum distances and leverage-based maximum SL
        tp_price = max(tp_price, entry_price * (1 + self.min_tp_distance))
        sl_price = min(sl_price, entry_price * (1 - 0.015))  # Minimum 1.5% SL for longs

        # CRITICAL: Cap TP to ensure 3-level profit ladder works
        max_tp_pct = 0.015  # Maximum 1.5% TP for longs (matches final profit tier)
        max_tp_price = entry_price * (1 + max_tp_pct)
        tp_price = min(tp_price, max_tp_price)  # TP cannot exceed this

        # CRITICAL: Cap SL to prevent liquidation at high leverage
        max_sl_pct = 1.0 / self.leverage * 0.5  # Max 50% of margin at risk
        max_sl_price = entry_price * (1 - max_sl_pct)
        sl_price = max(sl_price, max_sl_price)  # SL cannot be below this

        logger.warning(
            f"Leverage {self.leverage}x: TP capped at {max_tp_pct*100:.0f}%, SL capped at {max_sl_pct*100:.2f}%"
        )

        return TPSLPrediction(
            tp_price=tp_price,
            sl_price=sl_price,
            tp_confidence=tp_confidence,
            sl_confidence=sl_confidence,
            tp_reason=tp_reason,
            sl_reason=sl_reason,
        )

    def _predict_short_tpsl(
        self,
        entry_price: float,
        bids: List[List],
        asks: List[List],
        signal_strength: float,
    ) -> TPSLPrediction:
        """Predict TP/SL for short position."""

        # TP: Look for support levels below entry
        tp_price, tp_confidence, tp_reason = self._find_support_level(
            entry_price, bids, signal_strength
        )

        # SL: Look for resistance levels above entry
        sl_price, sl_confidence, sl_reason = self._find_resistance_level(
            entry_price, asks, signal_strength
        )

        # Ensure minimum distances and leverage-based maximum SL
        tp_price = min(tp_price, entry_price * (1 - self.min_tp_distance))
        sl_price = max(
            sl_price, entry_price * (1 + 0.015)
        )  # Minimum 1.5% SL for shorts

        # CRITICAL: Cap TP to ensure 3-level profit ladder works for shorts
        max_tp_pct = 0.015  # Maximum 1.5% TP for shorts (matches final profit tier)
        min_tp_price = entry_price * (1 - max_tp_pct)
        tp_price = max(tp_price, min_tp_price)  # TP cannot go below this

        # CRITICAL: Cap SL to prevent liquidation at high leverage
        max_sl_pct = 1.0 / self.leverage * 0.5  # Max 50% of margin at risk
        max_sl_price = entry_price * (1 + max_sl_pct)
        sl_price = min(sl_price, max_sl_price)  # SL cannot be above this

        logger.warning(
            f"Leverage {self.leverage}x: TP capped at {max_tp_pct*100:.0f}%, SL capped at {max_sl_pct*100:.2f}%"
        )

        return TPSLPrediction(
            tp_price=tp_price,
            sl_price=sl_price,
            tp_confidence=tp_confidence,
            sl_confidence=sl_confidence,
            tp_reason=tp_reason,
            sl_reason=sl_reason,
        )

    def _find_resistance_level(
        self, entry_price: float, asks: List[List], signal_strength: float
    ) -> Tuple[float, float, str]:
        """Find resistance level for TP/SL using ask side analysis."""

        if not asks:
            return entry_price * 1.01, 0.3, "fallback"

        # Calculate wall sizes relative to average
        avg_size = np.mean([a[1] for a in asks[:50]])  # Sample first 50 for average
        significant_walls = []

        for i, (price, size) in enumerate(asks[: self.max_levels]):
            if price <= entry_price:
                continue  # Only look above entry

            wall_strength = size / (avg_size + 1e-6)

            # Check if this is a significant wall
            if wall_strength > 2.0:  # 2x average size
                # Calculate distance from entry
                distance = (price - entry_price) / entry_price

                # Score based on wall strength and distance
                score = wall_strength * np.exp(-distance * 50)  # Prefer closer walls

                significant_walls.append((price, score, wall_strength, "wall"))

        # Check for liquidity gaps (large price jumps)
        for i in range(len(asks) - 1):
            if asks[i][0] <= entry_price:
                continue

            gap_size = (asks[i + 1][0] - asks[i][0]) / asks[i][0]
            if gap_size > 0.002:  # 0.2% gap
                gap_price = asks[i + 1][0]
                # Sanity check: skip absurd prices
                if gap_price > entry_price * 1.5:
                    continue  # Skip this gap, price is too high
                gap_score = gap_size * 1000  # Larger gaps = stronger resistance
                significant_walls.append(
                    (gap_price, gap_score, gap_size, "liquidity_gap")
                )

        if not significant_walls:
            # Fallback: use first ask with minimum distance
            for price, _ in asks:
                if price > entry_price:
                    return price, 0.3, "minimum_level"

        # Select best resistance level
        significant_walls.sort(key=lambda x: x[1], reverse=True)
        best_price, best_score, strength, reason = significant_walls[0]

        # For TP, set just BEFORE the wall with buffer
        # Walls act as resistance - price reverses before hitting them
        if reason == "wall":
            # Find the price just before this wall
            wall_index = next(
                (i for i, (p, _) in enumerate(asks) if abs(p - best_price) < 1e-8), None
            )
            if wall_index and wall_index > 0:
                # Set TP at the level before the wall, then add buffer
                best_price = asks[wall_index - 1][0]
            # Add buffer to ensure TP is hit before wall
            best_price = best_price * (1 - self.tp_buffer)
        elif reason == "liquidity_gap":
            # For gaps, set TP at the start of the gap with buffer
            best_price = best_price * (1 - self.tp_buffer)
        else:
            # For minimum levels, add buffer
            best_price = best_price * (1 - self.tp_buffer)

        # Adjust confidence based on strength and signal
        confidence = min(0.9, 0.3 + (strength / 10) + (signal_strength * 0.2))

        return best_price, confidence, reason

    def _find_support_level(
        self, entry_price: float, bids: List[List], signal_strength: float
    ) -> Tuple[float, float, str]:
        """Find support level for TP/SL using bid side analysis."""

        if not bids:
            return entry_price * 0.99, 0.3, "fallback"

        # Calculate wall sizes relative to average
        avg_size = np.mean([b[1] for b in bids[:50]])  # Sample first 50 for average
        significant_walls = []

        for i, (price, size) in enumerate(bids[: self.max_levels]):
            if price >= entry_price:
                continue  # Only look below entry

            wall_strength = size / (avg_size + 1e-6)

            # Check if this is a significant wall
            if wall_strength > 2.0:  # 2x average size
                # Calculate distance from entry
                distance = (entry_price - price) / entry_price

                # Score based on wall strength and distance
                score = wall_strength * np.exp(-distance * 50)  # Prefer closer walls

                significant_walls.append((price, score, wall_strength, "wall"))

        # Check for liquidity gaps (large price jumps)
        for i in range(len(bids) - 1):
            if bids[i][0] >= entry_price:
                continue

            gap_size = (bids[i][0] - bids[i + 1][0]) / bids[i + 1][0]
            if gap_size > 0.002:  # 0.2% gap
                gap_price = bids[i + 1][0]
                # Sanity check: skip absurd prices
                if gap_price < entry_price * 0.5:
                    continue  # Skip this gap, price is too low
                gap_score = gap_size * 1000  # Larger gaps = stronger support
                significant_walls.append(
                    (gap_price, gap_score, gap_size, "liquidity_gap")
                )

        if not significant_walls:
            # Fallback: use first bid with minimum distance
            for price, _ in bids:
                if price < entry_price:
                    return price, 0.3, "minimum_level"

        # Select best support level
        significant_walls.sort(key=lambda x: x[1], reverse=True)
        best_price, best_score, strength, reason = significant_walls[0]

        # For TP (short positions), set just ABOVE the support wall with buffer
        # Support walls act as floor - price reverses before breaking through
        if reason == "wall":
            # Find the price just above this wall
            wall_index = next(
                (i for i, (p, _) in enumerate(bids) if abs(p - best_price) < 1e-8), None
            )
            if wall_index and wall_index > 0:
                # Set TP at the level above the wall, then add buffer
                best_price = bids[wall_index - 1][0]
            # Add buffer to ensure TP is hit before reaching wall
            best_price = best_price * (1 + self.tp_buffer)
        elif reason == "liquidity_gap":
            # For gaps, set TP at the start of the gap with buffer
            best_price = best_price * (1 + self.tp_buffer)
        else:
            # For minimum levels, add buffer
            best_price = best_price * (1 + self.tp_buffer)

        # Adjust confidence based on strength and signal
        confidence = min(0.9, 0.3 + (strength / 10) + (signal_strength * 0.2))

        return best_price, confidence, reason

    def _fallback_prediction(self, side: str, entry_price: float) -> TPSLPrediction:
        """Fallback prediction when orderbook data is insufficient."""
        if side.lower() == "long":
            return TPSLPrediction(
                tp_price=entry_price * 1.03,
                sl_price=entry_price * 0.99,
                tp_confidence=0.2,
                sl_confidence=0.2,
                tp_reason="fallback",
                sl_reason="fallback",
            )
        else:
            return TPSLPrediction(
                tp_price=entry_price * 0.97,
                sl_price=entry_price * 1.01,
                tp_confidence=0.2,
                sl_confidence=0.2,
                tp_reason="fallback",
                sl_reason="fallback",
            )
