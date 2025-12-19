"""
Modular UltraTrader - Institutional Trading System

Clean, modular architecture with features separated into individual modules.
Each module is under 500 lines and focused on a single responsibility.
"""

import asyncio
import logging
from typing import Dict, Optional, Any

from ..core.engine import TradingEngine, Signal
from ..features.kelly import KellySizing
from ..features.funding_arbitrage import FundingArbitrage
from ..features.orderbook_analysis import OrderbookAnalyzer
from ..features.grid_trading import GridTrader
from ..features.position_management import PositionManager
from ..features.execution import OrderExecutor

logger = logging.getLogger(__name__)


class UltraTrader:
    """
    Modular institutional trading system.

    Composes individual feature modules to create a cohesive trading system.
    Each feature is isolated, testable, and independently maintainable.
    """

    def __init__(self, config: Dict, exchange: Any = None, executor: Any = None):
        """Initialize UltraTrader with modular features."""
        self.config = config
        self.symbol = config.get("symbol", None)
        self.running = False
        self.healthy = True

        if exchange is None or executor is None:
            exchange, executor = self._build_default_exchange_and_executor(config)

        self.exchange = exchange
        self.executor = executor

        # Core engine coordinates all features
        self.engine = TradingEngine(config, exchange, executor)

        # Ensure engine uses the same symbol setting as the trader
        try:
            self.engine.symbol = (
                self.symbol if isinstance(self.symbol, str) and self.symbol else None
            )
        except Exception:
            pass

        # Direct access to features for advanced usage
        self.kelly = self.engine.kelly
        self.funding_arb = self.engine.funding_arb
        self.orderbook = self.engine.orderbook
        self.grid = self.engine.grid
        self.positions = self.engine.positions
        self.execution = self.engine.execution

        # Legacy compatibility
        self.last_trade_time = {}
        self.pending_orders = set()
        self.positions_dict = {}

    def _build_default_exchange_and_executor(self, config: Dict):
        api_key = config.get("api_key")
        secret_key = config.get("secret") or config.get("secret_key")
        passphrase = config.get("password") or config.get("passphrase")

        if not (api_key and secret_key and passphrase):
            raise ValueError(
                "Missing API credentials in config: require api_key, secret/secret_key, password/passphrase"
            )

        from src.ultra.worker.trade_executor.executor import BitgetTradeExecutor

        paper_trading = bool(config.get("paper_trading", False))
        executor = BitgetTradeExecutor(
            api_key=api_key,
            secret_key=secret_key,
            passphrase=passphrase,
            paper_trading=paper_trading,
        )

        # REST-only exchange client (no ccxt.pro websockets)
        import ccxt.async_support as ccxt

        exchange = ccxt.bitget(
            {
                "apiKey": api_key,
                "secret": secret_key,
                "password": passphrase,
                "enableRateLimit": True,
            }
        )

        return exchange, executor

    async def start(self):
        """Backwards-compatible start() used by existing launchers."""
        self.running = True
        await self.engine.start()

    async def stop(self):
        """Backwards-compatible stop() used by existing launchers."""
        self.running = False
        try:
            await self.engine.stop()
        finally:
            if getattr(self, "executor", None) is not None:
                close_session = getattr(self.executor, "close_session", None)
                if callable(close_session):
                    await close_session()
                close = getattr(self.executor, "close", None)
                if callable(close):
                    await close()
            if getattr(self, "exchange", None) is not None:
                close = getattr(self.exchange, "close", None)
                if callable(close):
                    await close()

    async def self_check(self) -> bool:
        """Compatibility wrapper expected by FATDOG.py."""
        ok = await self_check()
        self.healthy = bool(ok)
        return bool(ok)

    async def run(self):
        """Main entry point for running the trading system."""
        logger.info("🎯 Starting modular UltraTrader")

        try:
            await self.engine.start()
        except KeyboardInterrupt:
            logger.info("Shutdown requested by user")
        except Exception as e:
            logger.error(f"Fatal error: {e}")
            raise
        finally:
            await self.stop()

    # Legacy compatibility methods
    async def _get_orderbook(self):
        """Legacy compatibility wrapper."""
        return await self.engine._get_orderbook()

    def _calculate_inventory_skew(self, direction: str) -> float:
        """Legacy compatibility wrapper."""
        return self.positions.calculate_inventory_skew(direction)

    async def _calculate_kelly_size(self, price: float, margin: float):
        """Legacy compatibility wrapper."""
        return await self.kelly.calculate_kelly_size(price, margin, 75)

    def _record_trade_for_kelly(self, pnl: float, pnl_pct: float):
        """Legacy compatibility wrapper."""
        self.kelly.record_trade(pnl, pnl_pct)

    async def _check_funding_arbitrage(self):
        """Legacy compatibility wrapper."""
        return await self.funding_arb.check_funding_arbitrage(
            self.symbol, lambda s: self.funding_arb.get_funding_rate(s, self.exchange)
        )

    async def _should_use_limit_order(self, side: str) -> bool:
        """Legacy compatibility wrapper."""
        return self.execution.should_use_limit_order(side)

    async def _get_optimal_limit_price(self, side: str, orderbook: Dict):
        """Legacy compatibility wrapper."""
        return self.execution.get_optimal_limit_price(side, orderbook)

    async def _calculate_dynamic_grid_spacing(self) -> float:
        """Legacy compatibility wrapper."""
        orderbook = await self._get_orderbook()
        return await self.grid.calculate_dynamic_spacing(orderbook)

    @property
    def trade_history(self):
        """Legacy compatibility property."""
        return self.kelly.trade_history

    @trade_history.setter
    def trade_history(self, value):
        """Legacy compatibility setter."""
        self.kelly.trade_history = value

    @property
    def top_coins(self):
        """Expose current scanner top coins for status display."""
        try:
            if hasattr(self.engine, "scanner") and self.engine.scanner:
                return self.engine.scanner.get_top_coins()
        except Exception:
            return []
        return []

    @property
    def positions_map(self):
        """Expose underlying positions dict for legacy code paths."""
        try:
            if hasattr(self.engine, "positions") and hasattr(
                self.engine.positions, "get_all_positions"
            ):
                return self.engine.positions.get_all_positions()
        except Exception:
            return {}
        return {}


# Factory function for easy instantiation
def create_ultra_trader(config: Dict, exchange, executor) -> UltraTrader:
    """
    Factory function to create UltraTrader instance.

    Args:
        config: Trading configuration
        exchange: Exchange instance
        executor: Trade executor instance

    Returns:
        UltraTrader instance
    """
    return UltraTrader(config, exchange, executor)


# Self-check function
async def self_check() -> bool:
    """
    Verify all modules are properly loaded and functional.

    Returns:
        True if all checks pass
    """
    try:
        # Test module imports
        from ..core.engine import TradingEngine
        from ..features.kelly import KellySizing
        from ..features.funding_arbitrage import FundingArbitrage
        from ..features.orderbook_analysis import OrderbookAnalyzer
        from ..features.grid_trading import GridTrader
        from ..features.position_management import PositionManager
        from ..features.execution import OrderExecutor

        # Test basic instantiation
        test_config = {
            "use_kelly_sizing": False,
            "funding_arbitrage": False,
            "grid_enabled": False,
            "inventory_skew": False,
            "prefer_maker_orders": False,
        }

        kelly = KellySizing(test_config)
        funding = FundingArbitrage(test_config)
        analyzer = OrderbookAnalyzer(test_config)
        grid = GridTrader(test_config)
        positions = PositionManager(test_config)
        executor = OrderExecutor(test_config)

        logger.info("✅ All modules loaded successfully")
        return True

    except Exception as e:
        logger.error(f"❌ Self-check failed: {e}")
        return False


if __name__ == "__main__":
    # Run self-check
    result = asyncio.run(self_check())
    if result:
        logger.info("✅ Modular UltraTrader is ready")
    else:
        logger.info("❌ Modular UltraTrader has issues")
