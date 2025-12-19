#!/usr/bin/env python3
"""
Regular Trading ML Integration
==============================

Integrates ML optimization into regular (non-grid) trading system.
Enhances entry/exit decisions with ML recommendations.

Usage:
    from src.ultra.ml.regular_ml_integration import RegularMLIntegration

    integration = RegularMLIntegration(trader)
    integration.apply_ml_optimization()
"""

import logging
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime

from .ml_trading_enhancer import get_ml_enhancer

logger = logging.getLogger(__name__)


class RegularMLIntegration:
    """
    Integrates ML optimization into regular trading

    Enhances regular trading with:
    - ML-optimized TP/SL parameters
    - Market regime detection
    - Dynamic position sizing
    - Entry/exit scoring
    - Risk warnings
    """

    def __init__(self, trader_instance):
        """Initialize with trader instance"""
        self.trader = trader_instance
        self.ml_enhancer = get_ml_enhancer()
        self.last_optimization = {}
        self.optimization_interval = 600  # 10 minutes for regular trading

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
                trades = self.trader.trade_history.get(symbol, [])[-100:]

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
                mode="regular",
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
            "take_profit": 0.025,  # 2.5%
            "stop_loss": 0.015,  # 1.5%
            "trailing_stop": 0.025,  # 2.5%
            "position_multiplier": 1.2,
            "regime": "unknown",
            "confidence": 0.5,
            "warnings": ["Using fallback parameters - ML optimization failed"],
        }

    def apply_ml_optimization(self, symbol: Optional[str] = None):
        """
        Apply ML optimization to regular trading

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
                        "base_tp_pct": ml_params["take_profit"],
                        "base_sl_pct": ml_params["stop_loss"],
                        "trailing_stop_pct": ml_params["trailing_stop"],
                        "position_multiplier": ml_params["position_multiplier"],
                        "market_regime": ml_params["regime"],
                        "ml_confidence": ml_params["confidence"],
                        "ml_optimized": True,
                        "ml_optimized_at": datetime.now().isoformat(),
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

                    # Apply regime-specific adjustments for regular trading
                    regime = ml_params.get("regime", "unknown")
                    if regime == "trending":
                        new_base_tp *= 1.2  # Wider targets in trending markets
                        new_base_sl *= 1.1  # Wider stops to let trends run
                    elif regime == "volatile":
                        new_base_tp *= 0.9  # Tighter targets in volatile markets
                        new_base_sl *= 0.8  # Tighter stops for risk management
                    elif regime == "quiet":
                        new_base_tp *= 1.1  # Slightly wider targets in quiet markets
                        new_base_sl *= 1.2  # Much wider stops to avoid noise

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

            # Update strategy parameters if they exist
            if hasattr(self.trader, "strategy_params"):
                self.trader.strategy_params.update(
                    {
                        "tp_pct": ml_params["take_profit"],
                        "sl_pct": ml_params["stop_loss"],
                        "position_mult": ml_params["position_multiplier"],
                        "regime": ml_params["regime"],
                    }
                )

        except Exception as e:
            logger.error(f"Failed to apply ML optimization: {e}")

    def score_entry_signal(
        self, symbol: str, base_signal: float, orderbook: Optional[Dict] = None
    ) -> Tuple[float, str]:
        """
        Score entry signal with ML enhancement

        Args:
            symbol: Trading symbol
            base_signal: Base signal strength (-1 to 1)
            orderbook: Current orderbook data

        Returns:
            Tuple of (enhanced_signal, reasoning)
        """
        try:
            # Get ML parameters
            ml_params = self.optimize_for_symbol(symbol)

            # Adjust signal based on ML confidence
            confidence = ml_params.get("confidence", 0.5)
            regime = ml_params.get("regime", "unknown")

            # Base enhancement from confidence
            enhanced_signal = base_signal * (0.5 + confidence * 0.5)

            # Regime adjustments
            reasoning = f"Base: {base_signal:.2f}"

            if regime == "trending":
                # Amplify signals in trending markets
                enhanced_signal *= 1.3
                reasoning += " + Trending regime boost"
            elif regime == "volatile":
                # Reduce signals in volatile markets (higher risk)
                enhanced_signal *= 0.7
                reasoning += " - Volatile regime reduction"
            elif regime == "quiet":
                # Slightly reduce in quiet markets
                enhanced_signal *= 0.9
                reasoning += " - Quiet regime adjustment"

            # Orderbook imbalance adjustment
            if orderbook:
                bid_volume = sum(bid[1] for bid in orderbook.get("bids", [])[:5])
                ask_volume = sum(ask[1] for ask in orderbook.get("asks", [])[:5])

                if bid_volume > ask_volume * 1.5 and enhanced_signal > 0:
                    # Strong buy pressure, enhance long signal
                    enhanced_signal *= 1.2
                    reasoning += " + Strong bid volume"
                elif ask_volume > bid_volume * 1.5 and enhanced_signal < 0:
                    # Strong sell pressure, enhance short signal
                    enhanced_signal *= 1.2
                    reasoning += " + Strong ask volume"

            # Clamp to valid range
            enhanced_signal = max(-1, min(1, enhanced_signal))

            reasoning += f" = {enhanced_signal:.2f} (ML confidence: {confidence:.0%})"

            return enhanced_signal, reasoning

        except Exception as e:
            logger.error(f"Error scoring entry signal: {e}")
            return base_signal, "ML scoring failed, using base signal"

    def get_ml_adjusted_position_size(
        self, symbol: str, base_size: float, account_balance: float
    ) -> float:
        """
        Get ML-adjusted position size

        Args:
            symbol: Trading symbol
            base_size: Base position size
            account_balance: Account balance

        Returns:
            Adjusted position size
        """
        try:
            # Get ML parameters
            ml_params = self.optimize_for_symbol(symbol)

            # Get position multiplier from ML
            multiplier = ml_params.get("position_multiplier", 1.0)
            confidence = ml_params.get("confidence", 0.5)

            # Adjust based on confidence
            adjusted_multiplier = 1.0 + (multiplier - 1.0) * confidence

            # Apply regime-specific adjustments
            regime = ml_params.get("regime", "unknown")
            if regime == "volatile":
                # Reduce size in volatile markets
                adjusted_multiplier *= 0.8
            elif regime == "trending":
                # Increase size in trending markets
                adjusted_multiplier *= 1.2

            # Calculate final size
            adjusted_size = base_size * adjusted_multiplier

            # Ensure we don't exceed risk limits
            max_size = account_balance * 0.1  # Max 10% of account per trade
            adjusted_size = min(adjusted_size, max_size)

            logger.debug(
                f"ML adjusted position size for {symbol}: "
                f"{base_size} -> {adjusted_size:.2f} (mult: {adjusted_multiplier:.2f})"
            )

            return adjusted_size

        except Exception as e:
            logger.error(f"Error adjusting position size: {e}")
            return base_size

    def should_exit_position(
        self, symbol: str, current_pnl: float, entry_price: float, current_price: float
    ) -> Tuple[bool, str]:
        """
        Check if ML recommends exiting a position

        Args:
            symbol: Trading symbol
            current_pnl: Current PnL percentage
            entry_price: Entry price
            current_price: Current price

        Returns:
            Tuple of (should_exit, reason)
        """
        try:
            # Get ML parameters
            ml_params = self.optimize_for_symbol(symbol)

            # Get ML-optimized TP/SL
            ml_tp = ml_params.get("take_profit", 0.025)
            ml_sl = ml_params.get("stop_loss", 0.015)

            # Check if hit ML targets
            if current_pnl >= ml_tp:
                return True, f"ML take profit reached: {current_pnl:.2%} >= {ml_tp:.2%}"

            if current_pnl <= -ml_sl:
                return True, f"ML stop loss reached: {current_pnl:.2%} <= -{ml_sl:.2%}"

            # Regime-specific exits
            regime = ml_params.get("regime", "unknown")
            if regime == "volatile" and current_pnl < 0:
                # Exit losers quickly in volatile markets
                if current_pnl <= -ml_sl * 0.5:
                    return True, f"Early exit in volatile market: {current_pnl:.2%}"

            # Warning-based exits
            warnings = ml_params.get("warnings", [])
            for warning in warnings:
                if "liquidity crisis" in warning.lower() and current_pnl < 0:
                    return True, f"Exit due to: {warning}"

            return False, ""

        except Exception as e:
            logger.error(f"Error checking exit condition: {e}")
            return False, ""

    def get_market_regime(self, symbol: str) -> str:
        """
        Get current market regime for a symbol

        Args:
            symbol: Trading symbol

        Returns:
            Market regime string
        """
        try:
            ml_params = self.optimize_for_symbol(symbol)
            return ml_params.get("regime", "unknown")
        except Exception as e:
            logger.error(f"Error getting market regime: {e}")
            return "unknown"


# Integration helper function
def integrate_ml_into_regular_trader(trader_instance):
    """
    One-line integration function for regular traders

    Usage:
        from src.ultra.ml.regular_ml_integration import integrate_ml_into_regular_trader

        # In your trader's __init__ or setup:
        self.ml_integration = integrate_ml_into_regular_trader(self)

        # Before placing trades:
        self.ml_integration.apply_ml_optimization()
    """
    return RegularMLIntegration(trader_instance)
