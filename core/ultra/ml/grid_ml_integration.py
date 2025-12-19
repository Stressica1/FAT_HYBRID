#!/usr/bin/env python3
"""
Grid Trading ML Integration
===========================

Integrates ML optimization into the grid trading system.
Updates TP/SL parameters based on ML recommendations.

Usage:
    from src.ultra.ml.grid_ml_integration import GridMLIntegration

    integration = GridMLIntegration(trader)
    integration.apply_ml_optimization()
"""

import logging
from typing import Dict, List, Optional, Any
from datetime import datetime

from .ml_trading_enhancer import get_ml_enhancer

logger = logging.getLogger(__name__)


class GridMLIntegration:
    """
    Integrates ML optimization into grid trading

    Enhances grid trading with:
    - ML-optimized TP/SL parameters
    - Market regime detection
    - Dynamic position sizing
    - Risk warnings
    """

    def __init__(self, trader_instance):
        """Initialize with trader instance"""
        self.trader = trader_instance
        self.ml_enhancer = get_ml_enhancer()
        self.last_optimization = {}
        self.optimization_interval = 300  # 5 minutes

    def should_reoptimize(self, symbol: str) -> bool:
        """Check if we should re-optimize parameters"""
        if symbol not in self.last_optimization:
            return True

        elapsed = datetime.now().timestamp() - self.last_optimization[symbol]
        return elapsed > self.optimization_interval

    def optimize_for_symbol(self, symbol: str) -> Dict[str, Any]:
        """Get ML-optimized parameters for a symbol"""
        try:
            # Get account balance
            account_balance = getattr(self.trader, "account_balance", 1000)

            # Get recent trades if available
            trades = []
            if hasattr(self.trader, "trade_history"):
                # trade_history is a list, not a dict
                if isinstance(self.trader.trade_history, list):
                    trades = self.trader.trade_history[-50:]
                elif isinstance(self.trader.trade_history, dict):
                    trades = self.trader.trade_history.get(symbol, [])[-50:]

            # Get current orderbook if available
            orderbook = None
            if (
                hasattr(self.trader, "orderbook_cache")
                and symbol in self.trader.orderbook_cache
            ):
                orderbook = self.trader.orderbook_cache[symbol]

            # Get ML parameters
            ml_params = self.ml_enhancer.get_optimal_params(
                symbol=symbol,
                mode="grid",
                account_balance=account_balance,
                trades=trades,
                orderbook=orderbook,
            )

            # Update last optimization time
            self.last_optimization[symbol] = datetime.now().timestamp()

            return ml_params

        except Exception as e:
            logger.error(f"Error optimizing for {symbol}: {e}")
            return self.get_fallback_params()

    def get_fallback_params(self) -> Dict[str, Any]:
        """Get fallback parameters when ML fails"""
        return {
            "take_profit": 0.03,  # 3%
            "stop_loss": 0.01,  # 1%
            "trailing_stop": 0.02,  # 2%
            "position_multiplier": 1.0,
            "regime": "unknown",
            "confidence": 0.5,
            "warnings": ["Using fallback parameters - ML optimization failed"],
        }

    def apply_ml_optimization(self, symbol: Optional[str] = None):
        """
        Apply ML optimization to grid trading

        Args:
            symbol: Specific symbol to optimize, or None for current symbol
        """
        try:
            # Get symbol to optimize
            target_symbol = symbol or getattr(self.trader, "symbol", None)
            if not target_symbol:
                logger.warning("No symbol specified for ML optimization")
                return

            # Check if we need to re-optimize
            if not self.should_reoptimize(target_symbol):
                logger.debug(
                    f"Skipping ML optimization for {target_symbol} (recently optimized)"
                )
                return

            # Get ML parameters
            ml_params = self.optimize_for_symbol(target_symbol)

            # Update trader config with ML parameters
            if hasattr(self.trader, "config"):
                self.trader.config.update(
                    {
                        "grid_base_tp_pct": ml_params["take_profit"],
                        "grid_base_sl_pct": ml_params["stop_loss"],
                        "grid_trailing_stop_pct": ml_params["trailing_stop"],
                        "grid_position_multiplier": ml_params["position_multiplier"],
                        "grid_regime": ml_params["regime"],
                        "grid_ml_confidence": ml_params["confidence"],
                        "grid_ml_optimized": True,
                        "grid_ml_optimized_at": datetime.now().isoformat(),
                    }
                )

                # IMPORTANT: Update the actual MLTPSLManager base values
                if hasattr(self.trader, "ml_tpsl") and self.trader.ml_tpsl:
                    # Apply ML adjustments based on confidence
                    confidence = ml_params.get("confidence", 0.5)

                    # Blend existing base values with ML recommendations
                    new_base_tp = (
                        self.trader.ml_tpsl.base_tp * (1 - confidence)
                        + ml_params["take_profit"] * confidence
                    )
                    new_base_sl = (
                        self.trader.ml_tpsl.base_sl * (1 - confidence)
                        + ml_params["stop_loss"] * confidence
                    )

                    # Apply regime-specific adjustments for grid
                    regime = ml_params.get("regime", "unknown")
                    if regime == "volatile":
                        new_base_tp *= 1.1  # Slightly wider targets in volatile markets
                        new_base_sl *= 0.9  # Tighter stops for grid
                    elif regime == "quiet":
                        new_base_tp *= 0.9  # Tighter targets in quiet markets
                        new_base_sl *= 1.1  # Slightly wider stops

                    # Update the MLTPSLManager
                    self.trader.ml_tpsl.base_tp = new_base_tp
                    self.trader.ml_tpsl.base_sl = new_base_sl

                    logger.info(
                        f"Applied ML optimization to {target_symbol}: "
                        f"TP {self.trader.ml_tpsl.base_tp:.2%}, "
                        f"SL {self.trader.ml_tpsl.base_sl:.2%}, "
                        f"Confidence {ml_params['confidence']:.0%}"
                    )

                # Log warnings
                if ml_params.get("warnings"):
                    for warning in ml_params["warnings"]:
                        logger.warning(f"ML Warning [{target_symbol}]: {warning}")

            # Update grid-specific parameters if they exist
            if hasattr(self.trader, "grid_params"):
                self.trader.grid_params.update(
                    {
                        "base_tp": ml_params["take_profit"],
                        "base_sl": ml_params["stop_loss"],
                        "position_mult": ml_params["position_multiplier"],
                        "regime": ml_params["regime"],
                    }
                )

        except Exception as e:
            logger.error(f"Failed to apply ML optimization: {e}")

    def get_ml_adjusted_tp_sl(
        self, symbol: str, base_tp: float, base_sl: float
    ) -> tuple:
        """
        Get ML-adjusted TP/SL values

        Args:
            symbol: Trading symbol
            base_tp: Base take profit percentage
            base_sl: Base stop loss percentage

        Returns:
            Tuple of (adjusted_tp, adjusted_sl)
        """
        try:
            # Get ML parameters
            ml_params = self.optimize_for_symbol(symbol)

            # Apply ML adjustments based on confidence
            confidence = ml_params.get("confidence", 0.5)

            # Blend base parameters with ML recommendations
            adjusted_tp = (
                base_tp * (1 - confidence) + ml_params["take_profit"] * confidence
            )
            adjusted_sl = (
                base_sl * (1 - confidence) + ml_params["stop_loss"] * confidence
            )

            # Apply regime-specific adjustments
            regime = ml_params.get("regime", "unknown")
            if regime == "volatile":
                adjusted_tp *= 1.2  # Wider targets in volatile markets
                adjusted_sl *= 0.8  # Tighter stops
            elif regime == "quiet":
                adjusted_tp *= 0.8  # Tighter targets in quiet markets
                adjusted_sl *= 1.2  # Wider stops

            logger.debug(
                f"ML adjusted {symbol}: TP {base_tp:.2%} -> {adjusted_tp:.2%}, "
                f"SL {base_sl:.2%} -> {adjusted_sl:.2%} (regime: {regime})"
            )

            return adjusted_tp, adjusted_sl

        except Exception as e:
            logger.error(f"Error getting ML adjusted TP/SL: {e}")
            return base_tp, base_sl

    def should_skip_trade(self, symbol: str) -> tuple[bool, str]:
        """
        Check if ML recommends skipping a trade based on risk

        Args:
            symbol: Trading symbol

        Returns:
            Tuple of (should_skip, reason)
        """
        try:
            ml_params = self.optimize_for_symbol(symbol)

            # Skip if confidence is too low
            if ml_params.get("confidence", 1.0) < 0.3:
                return True, "Low ML confidence"

            # Skip if warnings indicate high risk
            warnings = ml_params.get("warnings", [])
            high_risk_warnings = [
                "extreme volatility",
                "liquidity crisis",
                "market manipulation detected",
            ]

            for warning in warnings:
                for risk in high_risk_warnings:
                    if risk in warning.lower():
                        return True, f"High risk warning: {warning}"

            return False, ""

        except Exception as e:
            logger.error(f"Error checking trade skip condition: {e}")
            return False, ""


# Integration helper function
def integrate_ml_into_grid_trader(trader_instance):
    """
    One-line integration function for grid traders

    Usage:
        from src.ultra.ml.grid_ml_integration import integrate_ml_into_grid_trader

        # In your trader's __init__ or setup:
        self.ml_integration = integrate_ml_into_grid_trader(self)

        # Before placing trades:
        self.ml_integration.apply_ml_optimization()
    """
    return GridMLIntegration(trader_instance)
