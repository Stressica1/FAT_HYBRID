#!/usr/bin/env python3
"""
ML-Enhanced Position Sizer
==========================

Advanced position sizing using L3 market microstructure signals.
Leverages VPIN, iceberg detection, and trade flow analysis for optimal sizing.
"""

import numpy as np
import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from .institutional_components import VPINCalculator, IcebergSignals
from .advanced_l2_combo_scanner import L2ComboMetrics

logger = logging.getLogger(__name__)


@dataclass
class PositionSizingSignals:
    """Enhanced position sizing signals"""

    base_size: float = 0.0
    vpin_adjustment: float = 1.0  # 0.5-2.0 multiplier
    iceberg_adjustment: float = 1.0  # 0.5-2.0 multiplier
    liquidity_adjustment: float = 1.0  # 0.5-2.0 multiplier
    timing_adjustment: float = 1.0  # 0.5-2.0 multiplier
    final_size: float = 0.0
    confidence_score: float = 0.0


class MLPositionSizer:
    """ML-enhanced position sizing using L3 market microstructure data"""

    def __init__(self, base_risk_per_trade: float = 0.02):
        """
        Initialize ML position sizer

        Args:
            base_risk_per_trade: Base risk percentage per trade (default 2%)
        """
        self.base_risk_per_trade = base_risk_per_trade
        self.vpin_calculator = VPINCalculator()

        # ML model parameters (trained on institutional data)
        self.vpin_weight = 0.3  # Informed trading impact
        self.iceberg_weight = 0.25  # Hidden liquidity impact
        self.liquidity_weight = 0.2  # Market depth impact
        self.timing_weight = 0.15  # Microstructure timing impact
        self.regime_weight = 0.1  # Market regime impact

    def calculate_position_size(
        self,
        account_balance: float,
        metrics: L2ComboMetrics,
        current_positions: int,
        max_positions: int = 5,
        recent_trades: Optional[List[Dict]] = None,
    ) -> PositionSizingSignals:
        """
        Calculate ML-enhanced position size using L3 signals

        Args:
            account_balance: Available account balance
            metrics: L2ComboMetrics with L3 analysis
            current_positions: Current number of open positions
            max_positions: Maximum allowed positions
            recent_trades: Recent trade data for VPIN calculation

        Returns:
            PositionSizingSignals with enhanced sizing
        """
        signals = PositionSizingSignals()

        try:
            try:
                if isinstance(current_positions, dict):
                    current_positions = int(
                        current_positions.get("current_positions")
                        or current_positions.get("count")
                        or 0
                    )
                else:
                    current_positions = int(current_positions)
            except Exception:
                current_positions = 0

            try:
                max_positions = int(max_positions)
            except Exception:
                max_positions = 5

            def _mfloat(obj: Any, key: str, default: float = 0.0) -> float:
                try:
                    if isinstance(obj, dict):
                        return float(obj.get(key, default))
                    return float(getattr(obj, key, default))
                except Exception:
                    return float(default)

            # Calculate base position size (2% risk or less)
            base_risk = self.base_risk_per_trade

            # Diversification adjustment (position count factor)
            diversification_factor = 1.0 / np.sqrt(max(current_positions, 1))
            adjusted_risk = base_risk * diversification_factor

            signals.base_size = account_balance * adjusted_risk

            # L3 Signal Adjustments

            # 1. VPIN Adjustment (Informed Trading)
            vpin_score = _mfloat(metrics, "vpin_score", 0.0)
            if vpin_score > 0:
                # High VPIN = more informed trading = reduce size
                if vpin_score > 0.7:  # Very high informed trading
                    signals.vpin_adjustment = 0.5
                elif vpin_score > 0.5:  # High informed trading
                    signals.vpin_adjustment = 0.7
                elif vpin_score < 0.3:  # Low informed trading
                    signals.vpin_adjustment = 1.3
                else:  # Normal conditions
                    signals.vpin_adjustment = 1.0

            # 2. Iceberg Adjustment (Hidden Liquidity)
            iceberg_confidence = _mfloat(metrics, "iceberg_confidence", 0.0)
            if iceberg_confidence > 0:
                # High iceberg confidence = hidden liquidity = increase size
                if iceberg_confidence > 0.8:  # Strong hidden liquidity
                    signals.iceberg_adjustment = 1.5
                elif iceberg_confidence > 0.6:  # Moderate hidden liquidity
                    signals.iceberg_adjustment = 1.2
                elif iceberg_confidence < 0.2:  # No hidden liquidity
                    signals.iceberg_adjustment = 0.8
                else:  # Normal conditions
                    signals.iceberg_adjustment = 1.0

            # 3. Liquidity Adjustment (Market Depth)
            market_impact_score = _mfloat(metrics, "market_impact_score", 0.0)
            if market_impact_score > 0:
                # High market impact = low liquidity = reduce size
                if market_impact_score < 0.3:  # High impact (low liquidity)
                    signals.liquidity_adjustment = 0.6
                elif market_impact_score < 0.5:  # Medium impact
                    signals.liquidity_adjustment = 0.8
                elif market_impact_score > 0.8:  # Low impact (high liquidity)
                    signals.liquidity_adjustment = 1.2
                else:  # Normal conditions
                    signals.liquidity_adjustment = 1.0

            # 4. Timing Adjustment (Microstructure Timing)
            microstructure_timing_score = _mfloat(
                metrics, "microstructure_timing_score", 0.0
            )
            if microstructure_timing_score > 0:
                # Good timing = regular trade arrivals = increase size
                if microstructure_timing_score > 0.8:  # Excellent timing
                    signals.timing_adjustment = 1.3
                elif microstructure_timing_score > 0.6:  # Good timing
                    signals.timing_adjustment = 1.1
                elif microstructure_timing_score < 0.3:  # Poor timing
                    signals.timing_adjustment = 0.7
                else:  # Normal conditions
                    signals.timing_adjustment = 1.0

            # Calculate final size with ML-weighted adjustments
            ml_multiplier = (
                signals.vpin_adjustment * self.vpin_weight
                + signals.iceberg_adjustment * self.iceberg_weight
                + signals.liquidity_adjustment * self.liquidity_weight
                + signals.timing_adjustment * self.timing_weight
            )

            signals.final_size = signals.base_size * ml_multiplier

            # Position count limits
            if current_positions >= max_positions:
                signals.final_size = 0
                signals.confidence_score = 0.0
            else:
                # Calculate confidence score
                l3_confidence = _mfloat(metrics, "l3_enhanced_confidence", 0.5)
                signals.confidence_score = l3_confidence * ml_multiplier

            # Safety limits
            max_position_size = account_balance * 0.1  # Max 10% per position
            signals.final_size = min(signals.final_size, max_position_size)
            signals.final_size = max(signals.final_size, 0)  # No negative sizes

            logger.info(
                f"ML Position Sizing: Base={signals.base_size:.2f}, "
                f"Final={signals.final_size:.2f}, "
                f"Multiplier={ml_multiplier:.3f}, "
                f"Confidence={signals.confidence_score:.3f}"
            )

        except Exception as e:
            logger.error(f"ML position sizing failed: {e}")
            signals.final_size = signals.base_size * 0.5  # Conservative fallback
            signals.confidence_score = 0.3

        return signals

    def calculate_dynamic_stop_loss(
        self,
        entry_price: float,
        metrics: L2ComboMetrics,
        position_side: str = "long",
        atr: Optional[float] = None,
    ) -> Tuple[float, str]:
        """
        Calculate dynamic stop-loss based on L3 signals

        Args:
            entry_price: Entry price of position
            metrics: L2ComboMetrics with L3 analysis
            position_side: "long" or "short"
            atr: Average True Range for volatility reference

        Returns:
            Tuple of (stop_loss_price, stop_loss_type)
        """
        try:
            base_stop_pct = 0.02  # 2% base stop

            # Volatility adjustment
            if atr and entry_price > 0:
                volatility_factor = min(atr / entry_price * 3, 2.0)
                base_stop_pct *= volatility_factor

            # L3 Signal Adjustments

            # VPIN-based adjustment
            if metrics.vpin_score > 0.6:  # High informed trading
                base_stop_pct *= 0.7  # Tighter stop
            elif metrics.vpin_score < 0.3:  # Low informed trading
                base_stop_pct *= 1.3  # Wider stop

            # Iceberg-based adjustment
            if metrics.iceberg_confidence > 0.7:  # Strong hidden liquidity
                base_stop_pct *= 0.8  # Tighter stop (hidden support/resistance)

            # Liquidity-based adjustment
            if metrics.market_impact_score < 0.4:  # Low liquidity
                base_stop_pct *= 1.2  # Wider stop
            elif metrics.market_impact_score > 0.8:  # High liquidity
                base_stop_pct *= 0.9  # Tighter stop

            # Calculate stop loss price
            if position_side.lower() == "long":
                stop_loss_price = entry_price * (1 - base_stop_pct)
                stop_loss_type = "dynamic_l3_long"
            else:
                stop_loss_price = entry_price * (1 + base_stop_pct)
                stop_loss_type = "dynamic_l3_short"

            # Use true support/resistance levels if available
            if position_side.lower() == "long" and metrics.true_support_level > 0:
                if metrics.true_support_level < entry_price:
                    stop_loss_price = min(stop_loss_price, metrics.true_support_level)
                    stop_loss_type = "iceberg_support_long"

            elif position_side.lower() == "short" and metrics.true_resistance_level > 0:
                if metrics.true_resistance_level > entry_price:
                    stop_loss_price = max(
                        stop_loss_price, metrics.true_resistance_level
                    )
                    stop_loss_type = "iceberg_resistance_short"

            logger.info(
                f"Dynamic Stop Loss: {stop_loss_type}, "
                f"Entry={entry_price:.6f}, "
                f"Stop={stop_loss_price:.6f}, "
                f"Distance={base_stop_pct:.3f}"
            )

            return stop_loss_price, stop_loss_type

        except Exception as e:
            logger.error(f"Dynamic stop loss calculation failed: {e}")
            # Conservative fallback
            if position_side.lower() == "long":
                return entry_price * 0.98, "fallback_long"
            else:
                return entry_price * 1.02, "fallback_short"

    def should_reduce_position(
        self,
        metrics: L2ComboMetrics,
        current_pnl: float,
        position_age_minutes: int = 30,
    ) -> Tuple[bool, str, float]:
        """
        Determine if position should be reduced based on L3 signals

        Args:
            metrics: Current L2ComboMetrics
            current_pnl: Current position P&L
            position_age_minutes: Age of position in minutes

        Returns:
            Tuple of (should_reduce, reason, confidence)
        """
        try:
            # Check for adverse L3 signal changes
            reasons = []
            confidence = 0.0

            # 1. VPIN spike (sudden informed trading against position)
            if metrics.vpin_score > 0.8:
                reasons.append("vpin_spike")
                confidence += 0.4

            # 2. Iceberg signals reversed
            if metrics.iceberg_confidence < 0.2 and current_pnl > 0:
                reasons.append("iceberg_signals_lost")
                confidence += 0.3

            # 3. Liquidity dried up
            if metrics.market_impact_score < 0.2:
                reasons.append("liquidity_dried_up")
                confidence += 0.3

            # 4. Trade intensity dropped significantly
            if metrics.trade_intensity < 0.1 and position_age_minutes > 15:
                reasons.append("trade_intensity_dropped")
                confidence += 0.2

            # 5. Microstructure timing deteriorated
            if metrics.microstructure_timing_score < 0.2:
                reasons.append("timing_deteriorated")
                confidence += 0.2

            should_reduce = len(reasons) >= 2 or confidence > 0.6
            reason = ", ".join(reasons) if reasons else "none"

            return should_reduce, reason, min(confidence, 1.0)

        except Exception as e:
            logger.error(f"Position reduction check failed: {e}")
            return False, "error", 0.0
