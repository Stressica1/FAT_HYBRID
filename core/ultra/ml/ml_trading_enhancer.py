#!/usr/bin/env python3
"""
ML Trading Enhancer - Integrates ML Optimization with Trading Bots
================================================================

Provides a unified interface for all trading bots (grid and regular) to use
ML optimization for TP/SL, position sizing, and market regime detection.

Usage:
    from src.ultra.ml.ml_trading_enhancer import MLTradingEnhancer

    enhancer = MLTradingEnhancer()
    params = enhancer.get_optimal_params(symbol="BTCUSDT", mode="grid")

    # Apply to trading config
    config.update({
        "grid_base_tp_pct": params["take_profit"],
        "grid_base_sl_pct": params["stop_loss"],
        "position_multiplier": params["position_multiplier"],
        "trailing_stop_pct": params["trailing_stop"]
    })
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import numpy as np

# Import ML optimizers
import sys

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

try:
    from ml_optimizer_ultra import UltraMLOptimizer

    ULTRA_OPTIMIZER_AVAILABLE = True
except ImportError:
    ULTRA_OPTIMIZER_AVAILABLE = False
    logging.warning("Ultra ML optimizer not available, using fallback")

logger = logging.getLogger(__name__)


class MLTradingEnhancer:
    """
    Enhanced ML Trading Optimizer for Grid and Regular Trading

    Wraps the ultra ML optimizer to provide:
    - Optimal TP/SL parameters for specific symbols
    - Position sizing recommendations
    - Market regime detection
    - Risk metrics and warnings
    """

    def __init__(self, cache_file: str = "ml_params_cache.json"):
        """Initialize ML Trading Enhancer"""
        self.cache_file = PROJECT_ROOT / cache_file
        self.cache = self._load_cache()

        # Initialize optimizer if available
        if ULTRA_OPTIMIZER_AVAILABLE:
            self.optimizer = UltraMLOptimizer()
            logger.info("✅ Ultra ML Optimizer loaded")
        else:
            self.optimizer = None
            logger.warning("⚠️ Using fallback parameters (no ML)")

        # Default fallback parameters
        self.default_params = {
            "grid": {
                "take_profit": 0.03,  # 3%
                "stop_loss": 0.01,  # 1%
                "trailing_stop": 0.02,  # 2%
                "position_multiplier": 1.0,
                "regime": "unknown",
            },
            "regular": {
                "take_profit": 0.025,  # 2.5%
                "stop_loss": 0.015,  # 1.5%
                "trailing_stop": 0.025,  # 2.5%
                "position_multiplier": 1.2,
                "regime": "unknown",
            },
        }

    def _load_cache(self) -> Dict:
        """Load cached parameters"""
        if self.cache_file.exists():
            try:
                with open(self.cache_file, "r") as f:
                    cache = json.load(f)
                # Clean old entries (older than 1 hour)
                current_time = datetime.now().timestamp()
                cache = {
                    k: v
                    for k, v in cache.items()
                    if current_time - v.get("timestamp", 0) < 3600
                }
                return cache
            except Exception as e:
                logger.error(f"Error loading cache: {e}")
        return {}

    def _save_cache(self, symbol: str, mode: str, params: Dict):
        """Save parameters to cache"""
        try:
            if symbol not in self.cache:
                self.cache[symbol] = {}
            self.cache[symbol][mode] = {
                "params": params,
                "timestamp": datetime.now().timestamp(),
            }
            with open(self.cache_file, "w") as f:
                json.dump(self.cache, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving cache: {e}")

    def _get_cached_params(self, symbol: str, mode: str) -> Optional[Dict]:
        """Get cached parameters if available"""
        if symbol in self.cache and mode in self.cache[symbol]:
            return self.cache[symbol][mode]["params"]
        return None

    def get_optimal_params(
        self,
        symbol: str,
        mode: str = "grid",
        account_balance: float = 1000,
        trades: Optional[List] = None,
        orderbook: Optional[Dict] = None,
        prices: Optional[List] = None,
        volumes: Optional[List] = None,
    ) -> Dict[str, Any]:
        """
        Get optimal trading parameters for a symbol and mode

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            mode: Trading mode ("grid" or "regular")
            account_balance: Account balance in USD
            trades: List of recent trades (optional)
            orderbook: Current orderbook (optional)
            prices: Price history (optional)
            volumes: Volume history (optional)

        Returns:
            Dictionary with optimal parameters:
            {
                "take_profit": float (0.01 = 1%),
                "stop_loss": float (0.01 = 1%),
                "trailing_stop": float (0.01 = 1%),
                "position_multiplier": float,
                "regime": str ("trending", "volatile", "quiet", "unknown"),
                "confidence": float (0-1),
                "warnings": List[str]
            }
        """
        # Check cache first
        cache_key = f"{symbol}_{mode}"
        cached = self._get_cached_params(symbol, mode)
        if cached:
            logger.info(f"Using cached ML params for {symbol} {mode}")
            return cached

        # Use ML optimizer if available
        if self.optimizer:
            try:
                # Generate or use provided data
                if not all([trades, orderbook, prices, volumes]):
                    raise ValueError(
                        f"Insufficient real data for ML optimization on {symbol}. "
                        f"Required: trades, orderbook, prices, volumes. "
                        f"Mock data is not allowed per system rules."
                    )

                # Run optimization
                results = self.optimizer.run_ultra_optimization(
                    account_balance, trades, orderbook, prices, volumes
                )

                # Extract parameters
                params = {
                    "take_profit": results.optimal_tp,
                    "stop_loss": results.optimal_sl,
                    "trailing_stop": results.optimal_trailing_stop,
                    "position_multiplier": results.position_multiplier,
                    "regime": results.regime_detection.lower(),
                    "confidence": results.model_confidence / 100,
                    "warnings": results.risk_warnings,
                    "expected_win_rate": results.expected_win_rate,
                    "profit_factor": results.profit_factor,
                    "sharpe_ratio": results.sharpe_ratio,
                }

                # Adjust for mode
                if mode == "grid":
                    # Grid trading typically uses tighter stops
                    params["stop_loss"] *= 0.8
                    params["trailing_stop"] *= 0.9
                else:  # regular
                    # Regular trading can use wider targets
                    params["take_profit"] *= 1.2
                    params["position_multiplier"] *= 1.1

                # Save to cache
                self._save_cache(symbol, mode, params)

                logger.info(
                    f"Generated ML params for {symbol} {mode}: TP={params['take_profit']:.2%}, SL={params['stop_loss']:.2%}"
                )
                return params

            except Exception as e:
                logger.error(f"ML optimization failed for {symbol}: {e}")
                logger.info("Using fallback parameters")

        # Fallback to defaults
        params = self.default_params.get(mode, self.default_params["grid"]).copy()
        params.update(
            {
                "confidence": 0.5,
                "warnings": ["Using default parameters - ML optimization unavailable"],
                "expected_win_rate": 0.6,
                "profit_factor": 1.5,
                "sharpe_ratio": 0.5,
            }
        )

        logger.info(f"Using default params for {symbol} {mode}")
        return params

    def update_config_with_ml(
        self,
        config: Dict,
        symbol: str,
        mode: str = "grid",
        account_balance: float = 1000,
    ) -> Dict:
        """
        Update trading config with ML-optimized parameters

        Args:
            config: Existing trading configuration
            symbol: Trading symbol
            mode: Trading mode
            account_balance: Account balance

        Returns:
            Updated configuration dictionary
        """
        # Get ML parameters
        ml_params = self.get_optimal_params(symbol, mode, account_balance)

        # Create new config with ML parameters
        updated_config = config.copy()

        # Update grid-specific parameters
        if mode == "grid":
            updated_config.update(
                {
                    "grid_base_tp_pct": ml_params["take_profit"],
                    "grid_base_sl_pct": ml_params["stop_loss"],
                    "grid_trailing_stop_pct": ml_params["trailing_stop"],
                    "grid_position_multiplier": ml_params["position_multiplier"],
                    "grid_regime": ml_params["regime"],
                    "grid_ml_confidence": ml_params["confidence"],
                }
            )
        else:  # regular
            updated_config.update(
                {
                    "base_tp_pct": ml_params["take_profit"],
                    "base_sl_pct": ml_params["stop_loss"],
                    "trailing_stop_pct": ml_params["trailing_stop"],
                    "position_multiplier": ml_params["position_multiplier"],
                    "market_regime": ml_params["regime"],
                    "ml_confidence": ml_params["confidence"],
                }
            )

        # Add common ML parameters
        updated_config.update(
            {
                "ml_warnings": ml_params["warnings"],
                "ml_expected_win_rate": ml_params["expected_win_rate"],
                "ml_profit_factor": ml_params["profit_factor"],
                "ml_sharpe_ratio": ml_params["sharpe_ratio"],
                "ml_optimized": True,
                "ml_optimized_at": datetime.now().isoformat(),
            }
        )

        # Log warnings if any
        if ml_params["warnings"]:
            logger.warning(
                f"ML warnings for {symbol}: {', '.join(ml_params['warnings'])}"
            )

        return updated_config

    def batch_optimize_symbols(
        self, symbols: List[str], mode: str = "grid", account_balance: float = 1000
    ) -> Dict[str, Dict]:
        """
        Optimize parameters for multiple symbols

        Args:
            symbols: List of symbols to optimize
            mode: Trading mode
            account_balance: Account balance

        Returns:
            Dictionary mapping symbols to their optimized parameters
        """
        results = {}
        for symbol in symbols:
            try:
                results[symbol] = self.get_optimal_params(symbol, mode, account_balance)
                logger.info(
                    f"Optimized {symbol}: {results[symbol]['confidence']:.0%} confidence"
                )
            except Exception as e:
                logger.error(f"Failed to optimize {symbol}: {e}")
                results[symbol] = self.default_params.get(
                    mode, self.default_params["grid"]
                )

        return results

    def clear_cache(self):
        """Clear the parameter cache"""
        self.cache = {}
        if self.cache_file.exists():
            self.cache_file.unlink()
        logger.info("ML parameter cache cleared")


# Singleton instance for easy access
_ml_enhancer = None


def get_ml_enhancer() -> MLTradingEnhancer:
    """Get singleton ML Trading Enhancer instance"""
    global _ml_enhancer
    if _ml_enhancer is None:
        _ml_enhancer = MLTradingEnhancer()
    return _ml_enhancer


# Convenience function for quick optimization
def optimize_trading_params(
    symbol: str, mode: str = "grid", account_balance: float = 1000
) -> Dict[str, Any]:
    """
    Quick optimization function for trading parameters

    Args:
        symbol: Trading symbol
        mode: Trading mode
        account_balance: Account balance

    Returns:
        Optimized parameters dictionary
    """
    enhancer = get_ml_enhancer()
    return enhancer.get_optimal_params(symbol, mode, account_balance)
