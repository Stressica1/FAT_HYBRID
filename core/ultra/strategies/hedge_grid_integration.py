#!/usr/bin/env python3
"""
Hedge Grid Integration - Connects Hedge Trading Manager with Grid Reversal Engine
==============================================================================

This module provides the integration layer between the hedge trading manager
and the existing grid reversal engine to enable hedge mode trading with
pullback detection and dynamic position sizing.
"""

import asyncio
import logging
from decimal import Decimal
from typing import Dict, List, Optional, Tuple, Any
import time

from .hedge_trading_manager import HedgeTradingManager, PullbackSignal, PullbackType
from ..core.grid_reversal_engine import GridReversalEngine, ZoneType

logger = logging.getLogger(__name__)

class HedgeGridIntegration:
    """
    Integrates hedge trading with grid reversal engine
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize hedge grid integration

        Args:
            config: Configuration dictionary
        """
        self.config = config

        # Initialize components
        self.hedge_manager = HedgeTradingManager(config.get("hedge", {}))
        self.grid_engine = GridReversalEngine(config.get("grid", {}))

        # Integration settings
        self.hedge_in_grid_zones = config.get("hedge_in_grid_zones", True)
        self.min_hedge_score = config.get("min_hedge_score", 0.6)
        self.max_concurrent_hedges = config.get("max_concurrent_hedges", 5)

        # State tracking
        self.active_integrations: Dict[str, Dict] = {}
        self.last_signals: Dict[str, PullbackSignal] = {}

        logger.info("🔄 Hedge Grid Integration initialized")
        logger.info(f"⚙️ Hedge in grid zones: {self.hedge_in_grid_zones}")
        logger.info(f"🎯 Minimum hedge score: {self.min_hedge_score}")
        logger.info(f"📊 Max concurrent hedges: {self.max_concurrent_hedges}")

    async def analyze_and_execute(self, symbol: str, market_data: Dict[str, Any]) -> Optional[Dict]:
        """
        Analyze market conditions and execute hedge/grid strategy

        Args:
            symbol: Trading symbol
            market_data: Market data including price, volume, indicators

        Returns:
            Execution result dictionary
        """
        try:
            # Extract market data
            current_price = Decimal(str(market_data.get("price", 0)))
            current_volume = market_data.get("volume", 0)
            rsi = market_data.get("rsi", 50)
            orderbook = market_data.get("orderbook", {})

            # Update market data history
            self.hedge_manager.update_market_data(symbol, current_price, current_volume)

            # Detect pullback
            pullback_signal = self.hedge_manager.detect_pullback(
                symbol, current_price, current_volume, rsi
            )
            self.last_signals[symbol] = pullback_signal

            # Analyze grid position
            grid_zone, should_reverse = await self.grid_engine.analyze_price_position(
                symbol, float(current_price), orderbook
            )

            # Determine if hedge should be executed
            hedge_decision = self._evaluate_hedge_opportunity(
                symbol, grid_zone, pullback_signal, market_data
            )

            if hedge_decision["should_hedge"]:
                # Calculate hedge sizes
                base_size = self._calculate_base_position_size(
                    symbol, market_data, hedge_decision
                )

                long_size, short_size = self.hedge_manager.calculate_hedge_sizes(
                    symbol, base_size, pullback_signal
                )

                # Execute hedge position
                hedge_position = await self.hedge_manager.execute_hedge_position(
                    symbol, long_size, short_size, current_price, current_price
                )

                # Track integration
                self.active_integrations[symbol] = {
                    "hedge_position": hedge_position,
                    "grid_zone": grid_zone,
                    "pullback_signal": pullback_signal,
                    "timestamp": time.time()
                }

                return {
                    "action": "hedge_executed",
                    "symbol": symbol,
                    "hedge_position": hedge_position,
                    "grid_zone": grid_zone,
                    "pullback_type": pullback_signal.type.value,
                    "pullback_strength": pullback_signal.strength
                }

            elif should_reverse and symbol in self.active_integrations:
                # Close existing hedge on grid reversal
                pnl = await self.hedge_manager.close_hedge_position(symbol)
                del self.active_integrations[symbol]

                return {
                    "action": "hedge_closed",
                    "symbol": symbol,
                    "pnl": float(pnl) if pnl else 0,
                    "reason": "grid_reversal"
                }

            return {
                "action": "no_action",
                "symbol": symbol,
                "grid_zone": grid_zone,
                "pullback_type": pullback_signal.type.value
            }

        except Exception as e:
            logger.error(f"❌ Hedge grid analysis error for {symbol}: {e}")
            return {
                "action": "error",
                "symbol": symbol,
                "error": str(e)
            }

    def _evaluate_hedge_opportunity(self, symbol: str, grid_zone: ZoneType,
                                  pullback_signal: PullbackSignal,
                                  market_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Evaluate whether to execute hedge position

        Args:
            symbol: Trading symbol
            grid_zone: Current grid zone
            pullback_signal: Detected pullback signal
            market_data: Market data

        Returns:
            Decision dictionary
        """
        logger.debug(f"Evaluating hedge opportunity for {symbol}")
        logger.debug(f"  Grid zone: {grid_zone}")
        logger.debug(f"  Pullback type: {pullback_signal.type}")
        logger.debug(f"  Pullback strength: {pullback_signal.strength}")
        logger.debug(f"  Pullback confidence: {pullback_signal.confidence}")

        # Check if already at max hedges
        if len(self.hedge_manager.active_hedges) >= self.max_concurrent_hedges:
            logger.debug("  Rejected: Max hedges reached")
            return {"should_hedge": False, "reason": "max_hedges_reached"}

        # Check if already have hedge for this symbol
        if symbol in self.hedge_manager.active_hedges:
            logger.debug("  Rejected: Hedge already active")
            return {"should_hedge": False, "reason": "hedge_already_active"}

        # Check pullback strength
        if pullback_signal.type == PullbackType.NONE:
            logger.debug("  Rejected: No pullback detected")
            return {"should_hedge": False, "reason": "no_pullback"}

        # Check grid zone compatibility
        if self.hedge_in_grid_zones:
            if grid_zone == ZoneType.NEUTRAL:
                logger.debug("  Rejected: Neutral grid zone")
                return {"should_hedge": False, "reason": "neutral_grid_zone"}

        # Check pullback confidence
        if pullback_signal.confidence < 0.6:
            logger.debug("  Rejected: Low confidence")
            return {"should_hedge": False, "reason": "low_confidence"}

        # Check market score if available
        market_score = market_data.get("score", 0)
        if market_score < self.min_hedge_score:
            logger.debug(f"  Rejected: Low market score {market_score}")
            return {"should_hedge": False, "reason": "low_market_score"}

        # All checks passed - should hedge
        logger.info("  ✅ All checks passed - should hedge!")
        return {
            "should_hedge": True,
            "confidence": pullback_signal.confidence,
            "strength": pullback_signal.strength,
            "grid_zone": grid_zone
        }

    def _calculate_base_position_size(self, symbol: str, market_data: Dict[str, Any],
                                    hedge_decision: Dict[str, Any]) -> Decimal:
        """
        Calculate base position size for hedge

        Args:
            symbol: Trading symbol
            market_data: Market data
            hedge_decision: Hedge decision dictionary

        Returns:
            Base position size
        """
        # Get base size from config or calculate based on account balance
        default_size = self.config.get("default_position_size", 1000)

        # Adjust based on confidence
        confidence_multiplier = hedge_decision.get("confidence", 0.5)
        adjusted_size = default_size * (0.5 + confidence_multiplier * 0.5)

        # Adjust based on market score
        market_score = market_data.get("score", 0.5)
        score_multiplier = 0.5 + market_score * 0.5

        final_size = adjusted_size * score_multiplier

        return Decimal(str(final_size))

    async def manage_active_hedges(self) -> List[Dict]:
        """
        Manage and monitor active hedge positions

        Returns:
            List of management actions taken
        """
        actions = []

        for symbol, integration in list(self.active_integrations.items()):
            try:
                # Check if hedge should be closed
                if self._should_close_hedge(symbol, integration):
                    pnl = await self.hedge_manager.close_hedge_position(symbol)
                    del self.active_integrations[symbol]

                    actions.append({
                        "action": "hedge_closed",
                        "symbol": symbol,
                        "pnl": float(pnl) if pnl else 0,
                        "reason": "management_close"
                    })

            except Exception as e:
                logger.error(f"❌ Error managing hedge for {symbol}: {e}")

        return actions

    def _should_close_hedge(self, symbol: str, integration: Dict) -> bool:
        """
        Determine if hedge should be closed

        Args:
            symbol: Trading symbol
            integration: Integration data

        Returns:
            True if hedge should be closed
        """
        # Check age
        age = time.time() - integration["timestamp"]
        max_age = self.config.get("max_hedge_age", 3600)  # 1 hour default

        if age > max_age:
            return True

        # Check for signal reversal
        if symbol in self.last_signals:
            current_signal = self.last_signals[symbol]
            original_signal = integration["pullback_signal"]

            # If signal type changed significantly
            if current_signal.type != original_signal.type:
                return True

        return False

    def get_integration_status(self) -> Dict[str, Any]:
        """
        Get overall integration status

        Returns:
            Status dictionary
        """
        active_hedges = len(self.hedge_manager.active_hedges)
        active_integrations = len(self.active_integrations)

        # Get performance from hedge manager
        hedge_performance = self.hedge_manager.get_performance_summary()

        # Get grid engine status
        grid_status = {
            "active_positions": len(self.grid_engine.position_history)
        }

        return {
            "active_hedges": active_hedges,
            "active_integrations": active_integrations,
            "max_concurrent_hedges": self.max_concurrent_hedges,
            "hedge_performance": hedge_performance,
            "grid_status": grid_status,
            "last_signals": {
                symbol: {
                    "type": signal.type.value,
                    "strength": signal.strength,
                    "confidence": signal.confidence
                }
                for symbol, signal in self.last_signals.items()
            }
        }

    async def shutdown(self):
        """
        Shutdown integration and close all positions
        """
        logger.info("🔄 Shutting down Hedge Grid Integration...")

        # Close all active hedges
        for symbol in list(self.hedge_manager.active_hedges.keys()):
            await self.hedge_manager.close_hedge_position(symbol)

        # Clear tracking
        self.active_integrations.clear()
        self.last_signals.clear()

        logger.info("✅ Hedge Grid Integration shutdown complete")
