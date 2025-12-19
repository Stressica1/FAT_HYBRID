# -*- coding: utf-8 -*-
#!/usr/bin/env python3
"""
LIVE ADAPTIVE GRID TRADING LAUNCHER - POPULAR SYMBOLS
====================================================
Deploy adaptive grid trading with 15% capital allocation on popular symbols.
Features exponential sizing, dynamic geo spacing, and trend adaptation.
"""

import asyncio
import logging
import os
import sys
from typing import List, Dict, Any

# Add src to path
sys.path.append(os.path.join(os.path.dirname(__file__), "src"))

from src.ultra.strategies.adaptive_grid_engine import create_adaptive_grid_engine
from universal_working_client import UniversalBitgetClient

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("LiveAdaptiveGridLauncher")


class LiveAdaptiveGridLauncher:
    """Live adaptive grid trading launcher for BASUSDT & NIGHT tokens"""

    def __init__(self):
        self.api_client = None
        self.grid_engines: Dict[str, Any] = {}
        # Use popular available symbols instead of BAS/NIGHT tokens
        self.trading_symbols = [
            "BTCUSDT",
            "ETHUSDT",
            "SOLUSDT",
            "BNBUSDT",
        ]  # Popular symbols
        self.capital_allocation = 0.15  # 15% of total capital per symbol

    async def initialize(self):
        """Initialize all components"""
        try:
            logger.info("🚀 Initializing Live Adaptive Grid Trading Launcher")

            # Initialize API client
            self.api_client = UniversalBitgetClient()
            logger.info("✅ Universal API client initialized")

            # Test API connection and get balance
            balance = await self.api_client.get_account_balance()
            logger.info(f"✅ API connection successful - Balance: {balance}")

            # Calculate capital allocation
            total_balance = float(balance.get("USDT", 0))
            per_symbol_capital = total_balance * self.capital_allocation

            logger.info(f"💰 Total balance: ${total_balance:.2f} USDT")
            logger.info(
                f"💰 Per symbol allocation: ${per_symbol_capital:.2f} USDT ({self.capital_allocation:.1%})"
            )

            return True

        except Exception as e:
            logger.error(f"❌ Initialization failed: {e}")
            return False

    async def deploy_adaptive_grids(self):
        """Deploy adaptive grid trading for all symbols"""
        try:
            logger.info(
                f"🚀 Deploying adaptive grids for {len(self.trading_symbols)} symbols"
            )

            for symbol in self.trading_symbols:
                try:
                    logger.info(f"📊 Deploying grid for {symbol}")

                    # Create adaptive grid engine
                    engine = create_adaptive_grid_engine(
                        symbol=symbol,
                        api_client=self.api_client,
                        capital_allocation=self.capital_allocation,
                    )

                    # Initialize grid
                    success = await engine.initialize_grid()
                    if success:
                        self.grid_engines[symbol] = engine

                        # Start monitoring in background
                        asyncio.create_task(engine.monitor_and_adapt())

                        logger.info(f"✅ Adaptive grid deployed for {symbol}")

                        # Get initial status
                        status = engine.get_status()
                        logger.info(f"📊 {symbol} Status: {status}")
                    else:
                        logger.error(f"❌ Failed to deploy grid for {symbol}")

                except Exception as e:
                    logger.error(f"❌ Error deploying grid for {symbol}: {e}")

            logger.info(
                f"✅ Adaptive grids deployed for {len(self.grid_engines)} symbols"
            )
            return len(self.grid_engines) > 0

        except Exception as e:
            logger.error(f"❌ Error deploying adaptive grids: {e}")
            return False

    async def monitor_live_trading(self):
        """Monitor live grid trading performance"""
        logger.info("📊 Starting live grid trading monitoring")

        try:
            while True:
                # Get account balance
                balance = await self.api_client.get_account_balance()
                current_balance = float(balance.get("USDT", 0))

                logger.info(f"💰 Current balance: ${current_balance:.2f} USDT")

                # Monitor each grid engine
                total_trades = 0
                total_efficiency = 0.0

                for symbol, engine in self.grid_engines.items():
                    try:
                        status = engine.get_status()

                        logger.info(f"📊 {symbol}:")
                        logger.info(f"   Price: ${status['current_price']:.6f}")
                        logger.info(f"   Trend: {status['trend_direction']}")
                        logger.info(
                            f"   Levels: {status['active_levels']}/{status['total_levels']}"
                        )
                        logger.info(f"   Trades: {status['total_trades']}")
                        logger.info(f"   Efficiency: {status['grid_efficiency']:.1f}%")
                        logger.info(f"   Adaptations: {status['adaptation_count']}")

                        total_trades += status["total_trades"]
                        total_efficiency += status["grid_efficiency"]

                    except Exception as e:
                        logger.error(f"❌ Error monitoring {symbol}: {e}")

                # Summary
                if self.grid_engines:
                    avg_efficiency = total_efficiency / len(self.grid_engines)
                    logger.info(
                        f"📈 SUMMARY - Total Trades: {total_trades} | Avg Efficiency: {avg_efficiency:.1f}%"
                    )

                # Wait before next check
                await asyncio.sleep(60)  # Check every minute

        except KeyboardInterrupt:
            logger.info("⏹️ Monitoring stopped by user")
        except Exception as e:
            logger.error(f"❌ Monitoring error: {e}")

    async def verify_symbol_availability(self):
        """Verify that trading symbols are available"""
        try:
            logger.info("🔍 Verifying symbol availability...")

            for symbol in self.trading_symbols:
                try:
                    # Try to get ticker for symbol
                    ticker = await self.api_client.get_ticker(symbol)
                    if ticker and "lastPrice" in ticker:
                        price = float(ticker["lastPrice"])
                        logger.info(f"✅ {symbol}: ${price:.6f}")
                    else:
                        logger.warning(f"⚠️ {symbol}: No price data available")

                except Exception as e:
                    logger.error(f"❌ {symbol}: Error - {e}")

        except Exception as e:
            logger.error(f"❌ Error verifying symbols: {e}")

    async def demonstrate_grid_levels(self):
        """Demonstrate the adaptive grid levels for each symbol"""
        try:
            logger.info("🎯 Demonstrating adaptive grid levels...")

            for symbol in self.trading_symbols:
                if symbol in self.grid_engines:
                    engine = self.grid_engines[symbol]

                    logger.info(f"📊 {symbol} Grid Levels:")
                    logger.info(f"   Current Price: ${engine.current_price:.6f}")
                    logger.info(f"   Trend: {engine.trend_direction.value}")
                    logger.info(f"   Volatility: {engine.volatility:.2%}")

                    for i, level in enumerate(
                        engine.grid_levels[:5]
                    ):  # Show first 5 levels
                        side = "BUY" if level.price < engine.current_price else "SELL"
                        logger.info(
                            f"   Level {i+1}: {side} {level.quantity:.6f} @ ${level.price:.6f} ({level.distance_percentage:.2%})"
                        )

                    if len(engine.grid_levels) > 5:
                        logger.info(
                            f"   ... and {len(engine.grid_levels) - 5} more levels"
                        )

        except Exception as e:
            logger.error(f"❌ Error demonstrating grid levels: {e}")


async def main():
    """Main launcher function"""
    launcher = LiveAdaptiveGridLauncher()

    try:
        # Initialize
        if not await launcher.initialize():
            logger.error("❌ Failed to initialize launcher")
            return

        # Verify symbols
        await launcher.verify_symbol_availability()

        # Deploy adaptive grids
        if not await launcher.deploy_adaptive_grids():
            logger.error("❌ Failed to deploy adaptive grids")
            return

        # Demonstrate grid levels
        await launcher.demonstrate_grid_levels()

        # Start live monitoring
        await launcher.monitor_live_trading()

    except KeyboardInterrupt:
        logger.info("⏹️ Live grid trading stopped by user")
    except Exception as e:
        logger.error(f"❌ Launcher error: {e}")


if __name__ == "__main__":
    logger.info("🚀 FATDOG V2 LIVE ADAPTIVE GRID TRADING")
    logger.info("=" * 60)
    logger.info("Deploying adaptive grid trading on popular symbols")
    logger.info("Symbols: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT")
    logger.info("Features:")
    logger.info("- 15% capital allocation per symbol")
    logger.info("- 8-10 dynamic grid levels")
    logger.info("- Exponential sizing & geo spacing")
    logger.info("- Trend adaptation & optimization")
    logger.info("- Real-time level adjustment")

    # Run the launcher
    asyncio.run(main())
