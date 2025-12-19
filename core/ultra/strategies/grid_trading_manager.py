#!/usr/bin/env python3
"""
GRID TRADING MANAGER - FATDOG V2 INTEGRATION
============================================
Integrates advanced grid trading with the main FATDOG V2 system.
"""

import asyncio
import logging
import os
from typing import Dict, List, Optional, Any
from decimal import Decimal

from .fatdog_grid_engine import (
    FatdogGridEngine,
    GridConfig,
    GridMode,
    GridDirection,
    create_grid_engine,
)

logger = logging.getLogger("GridTradingManager")


class GridTradingManager:
    """
    Manages multiple grid trading strategies within FATDOG V2
    """

    def __init__(self, api_client, config_manager):
        self.api_client = api_client
        self.config_manager = config_manager
        self.grid_engines: Dict[str, FatdogGridEngine] = {}
        self.is_running = False

        # Load grid configuration
        self.grid_config = self._load_grid_config()

        logger.info("🚀 Grid Trading Manager initialized")
        logger.info(f"   Grid Trading Enabled: {self.grid_config['enabled']}")
        logger.info(f"   Grid Mode: {self.grid_config['mode']}")
        logger.info(f"   Grid Count: {self.grid_config['count']}")

    def _load_grid_config(self) -> Dict[str, Any]:
        """Load grid trading configuration from environment"""
        return {
            "enabled": os.getenv("GRID_TRADING_ENABLED", "true").lower() == "true",
            "mode": os.getenv("GRID_MODE", "AGGRESSIVE"),
            "count": int(os.getenv("GRID_COUNT", "20")),
            "spacing": Decimal(os.getenv("GRID_SPACING", "0.01")),
            "investment": Decimal(os.getenv("GRID_INVESTMENT", "100")),
            "direction": os.getenv("GRID_DIRECTION", "NEUTRAL"),
            "compound": os.getenv("GRID_COMPOUND", "true").lower() == "true",
            "funding_arbitrage": os.getenv("GRID_FUNDING_ARBITRAGE", "true").lower()
            == "true",
        }

    async def start_grid_trading(self, symbols: List[str]) -> bool:
        """Start grid trading for specified symbols"""
        if not self.grid_config["enabled"]:
            logger.info("⚠️ Grid trading is disabled in configuration")
            return False

        logger.info(f"🚀 Starting grid trading for {len(symbols)} symbols")

        try:
            for symbol in symbols:
                if symbol not in self.grid_engines:
                    # Create grid engine for symbol
                    engine = create_grid_engine(
                        symbol=symbol,
                        api_client=self.api_client,
                        mode=self.grid_config["mode"],
                    )

                    # Configure engine
                    engine.config.grid_count = self.grid_config["count"]
                    engine.config.grid_spacing = self.grid_config["spacing"]
                    engine.config.total_investment = self.grid_config["investment"]
                    engine.config.compound_mode = self.grid_config["compound"]

                    # Start grid trading
                    success = await engine.initialize_grid()
                    if success:
                        self.grid_engines[symbol] = engine
                        # Start trading in background
                        asyncio.create_task(engine.start_grid_trading())
                        logger.info(f"✅ Grid trading started for {symbol}")
                    else:
                        logger.error(f"❌ Failed to start grid trading for {symbol}")

            self.is_running = len(self.grid_engines) > 0
            return self.is_running

        except Exception as e:
            logger.error(f"❌ Error starting grid trading: {e}")
            return False

    async def stop_grid_trading(self):
        """Stop all grid trading"""
        logger.info("🛑 Stopping all grid trading")

        for symbol, engine in self.grid_engines.items():
            try:
                await engine.stop_grid_trading()
                logger.info(f"✅ Grid trading stopped for {symbol}")
            except Exception as e:
                logger.error(f"❌ Error stopping grid trading for {symbol}: {e}")

        self.grid_engines.clear()
        self.is_running = False
        logger.info("✅ All grid trading stopped")

    async def add_symbol(self, symbol: str) -> bool:
        """Add a new symbol to grid trading"""
        if symbol in self.grid_engines:
            logger.warning(f"⚠️ Symbol {symbol} already in grid trading")
            return False

        try:
            engine = create_grid_engine(
                symbol=symbol, api_client=self.api_client, mode=self.grid_config["mode"]
            )

            success = await engine.initialize_grid()
            if success:
                self.grid_engines[symbol] = engine
                asyncio.create_task(engine.start_grid_trading())
                logger.info(f"✅ Added {symbol} to grid trading")
                return True
            else:
                logger.error(f"❌ Failed to add {symbol} to grid trading")
                return False

        except Exception as e:
            logger.error(f"❌ Error adding {symbol} to grid trading: {e}")
            return False

    async def remove_symbol(self, symbol: str) -> bool:
        """Remove a symbol from grid trading"""
        if symbol not in self.grid_engines:
            logger.warning(f"⚠️ Symbol {symbol} not in grid trading")
            return False

        try:
            engine = self.grid_engines[symbol]
            await engine.stop_grid_trading()
            del self.grid_engines[symbol]
            logger.info(f"✅ Removed {symbol} from grid trading")
            return True

        except Exception as e:
            logger.error(f"❌ Error removing {symbol} from grid trading: {e}")
            return False

    def get_grid_status(self) -> Dict[str, Any]:
        """Get status of all grid trading operations"""
        status = {
            "is_running": self.is_running,
            "total_symbols": len(self.grid_engines),
            "config": self.grid_config,
            "engines": {},
        }

        for symbol, engine in self.grid_engines.items():
            status["engines"][symbol] = engine.get_status()

        return status

    async def get_grid_metrics(self) -> Dict[str, Any]:
        """Get aggregated metrics for all grid trading"""
        total_trades = 0
        total_profit = Decimal("0")
        total_fees = Decimal("0")
        total_win_rate = 0.0
        total_efficiency = 0.0

        for engine in self.grid_engines.values():
            metrics = engine.metrics
            total_trades += metrics.total_trades
            total_profit += metrics.total_profit
            total_fees += metrics.total_fees
            total_win_rate += metrics.win_rate
            total_efficiency += metrics.grid_efficiency

        engine_count = len(self.grid_engines)

        return {
            "total_engines": engine_count,
            "total_trades": total_trades,
            "total_profit": float(total_profit),
            "total_fees": float(total_fees),
            "net_profit": float(total_profit - total_fees),
            "average_win_rate": (
                total_win_rate / engine_count if engine_count > 0 else 0.0
            ),
            "average_efficiency": (
                total_efficiency / engine_count if engine_count > 0 else 0.0
            ),
        }

    async def rebalance_all_grids(self):
        """Rebalance all active grids"""
        logger.info("⚖️ Rebalancing all grids")

        for symbol, engine in self.grid_engines.items():
            try:
                await engine._rebalance_grid()
                logger.info(f"✅ Rebalanced grid for {symbol}")
            except Exception as e:
                logger.error(f"❌ Error rebalancing grid for {symbol}: {e}")

    def get_best_performing_grids(self, top_n: int = 5) -> List[Dict[str, Any]]:
        """Get top performing grid engines"""
        performances = []

        for symbol, engine in self.grid_engines.items():
            metrics = engine.metrics
            performance = {
                "symbol": symbol,
                "total_trades": metrics.total_trades,
                "total_profit": float(metrics.total_profit),
                "win_rate": metrics.win_rate,
                "efficiency": metrics.grid_efficiency,
            }
            performances.append(performance)

        # Sort by total profit
        performances.sort(key=lambda x: x["total_profit"], reverse=True)
        return performances[:top_n]


# Global grid trading manager instance
_grid_manager: Optional[GridTradingManager] = None


def get_grid_manager() -> Optional[GridTradingManager]:
    """Get the global grid trading manager"""
    return _grid_manager


def initialize_grid_manager(api_client, config_manager) -> GridTradingManager:
    """Initialize the global grid trading manager"""
    global _grid_manager
    _grid_manager = GridTradingManager(api_client, config_manager)
    return _grid_manager


async def start_grid_trading_for_symbols(symbols: List[str]) -> bool:
    """Start grid trading for specified symbols"""
    manager = get_grid_manager()
    if manager:
        return await manager.start_grid_trading(symbols)
    return False


async def stop_all_grid_trading():
    """Stop all grid trading"""
    manager = get_grid_manager()
    if manager:
        await manager.stop_grid_trading()
