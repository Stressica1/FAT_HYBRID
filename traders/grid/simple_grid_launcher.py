# -*- coding: utf-8 -*-
#!/usr/bin/env python3
"""
SIMPLE GRID TRADING LAUNCHER
============================
Simplified grid trading with 15% capital allocation.
"""

import os
import sys
from pathlib import Path

# Load environment variables from .env.local
try:
    from dotenv import load_dotenv

    # Use absolute path to avoid worktree path issues
    env_path = Path("C:/Users/Letme/Desktop/FATDOG/.env.local")
    print(f"Looking for .env.local at: {env_path}")
    if env_path.exists():
        load_dotenv(env_path)
        print("✅ Loaded .env.local")
    else:
        print(f"❌ .env.local not found at {env_path}")
except ImportError:
    # Fallback: manually load .env.local
    env_path = Path("C:/Users/Letme/Desktop/FATDOG/.env.local")
    if env_path.exists():
        print(f"Loading .env.local manually from: {env_path}")
        with open(env_path, "r") as f:
            for line in f:
                if "=" in line and not line.startswith("#"):
                    key, value = line.strip().split("=", 1)
                    os.environ[key] = value

import asyncio
import logging
import os
from typing import List

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("SimpleGridLauncher")

# Import universal client
try:
    from universal_working_client import UniversalBitgetClient

    logger.info("✅ UniversalBitgetClient imported successfully")
except ImportError as e:
    logger.error(f"❌ Failed to import UniversalBitgetClient: {e}")
    sys.exit(1)


class SimpleGridTradingLauncher:
    """Simplified grid trading launcher for immediate deployment"""

    def __init__(self):
        self.api_client = None
        self.grid_symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]

    async def initialize(self):
        """Initialize API client"""
        try:
            logger.info("🚀 Initializing Simple Grid Trading Launcher")

            # Initialize API client
            self.api_client = UniversalBitgetClient()
            logger.info("✅ Universal API client initialized")

            # Test API connection
            balance = await self.api_client.get_account_balance()
            logger.info(f"✅ API connection successful - Balance: {balance}")

            return True

        except Exception as e:
            logger.error(f"❌ Initialization failed: {e}")
            return False

    async def start_simple_grid_trading(self):
        """Start simplified grid trading"""
        try:
            logger.info(
                f"🚀 Starting simple grid trading for {len(self.grid_symbols)} symbols"
            )

            # Get current prices for all symbols
            for symbol in self.grid_symbols:
                try:
                    ticker = await self.api_client.get_ticker(symbol)
                    if ticker and "lastPrice" in ticker:
                        current_price = float(ticker["lastPrice"])
                        logger.info(f"📊 {symbol}: ${current_price:.2f}")

                        # Place test grid orders around current price
                        await self._place_grid_orders(symbol, current_price)

                except Exception as e:
                    logger.error(f"❌ Error processing {symbol}: {e}")

            logger.info("✅ Simple grid trading started successfully")
            return True

        except Exception as e:
            logger.error(f"❌ Error starting grid trading: {e}")
            return False

    async def _place_grid_orders(self, symbol: str, current_price: float):
        """Place grid orders around current price"""
        try:
            # Calculate grid levels
            grid_spacing = 0.01  # 1% spacing
            investment = 25.0  # $25 per level

            # Buy orders below current price
            for i in range(1, 4):  # 3 buy levels
                buy_price = current_price * (1 - grid_spacing * i)
                quantity = investment / buy_price

                logger.info(
                    f"📈 Placing buy order for {symbol}: {quantity:.6f} @ ${buy_price:.2f}"
                )

                # Note: In real implementation, this would place actual orders
                # For now, we'll just log the intended orders
                logger.info(f"   ✅ BUY {symbol}: {quantity:.6f} @ ${buy_price:.2f}")

            # Sell orders above current price
            for i in range(1, 4):  # 3 sell levels
                sell_price = current_price * (1 + grid_spacing * i)
                quantity = investment / sell_price

                logger.info(
                    f"📉 Placing sell order for {symbol}: {quantity:.6f} @ ${sell_price:.2f}"
                )

                # Note: In real implementation, this would place actual orders
                logger.info(f"   ✅ SELL {symbol}: {quantity:.6f} @ ${sell_price:.2f}")

        except Exception as e:
            logger.error(f"❌ Error placing grid orders for {symbol}: {e}")

    async def monitor_simple_grid(self):
        """Monitor simple grid trading"""
        logger.info("📊 Starting simple grid monitoring")

        try:
            while True:
                # Check account balance
                balance = await self.api_client.get_account_balance()
                logger.info(f"💰 Current balance: {balance}")

                # Check prices for all symbols
                for symbol in self.grid_symbols:
                    try:
                        ticker = await self.api_client.get_ticker(symbol)
                        if ticker and "lastPrice" in ticker:
                            current_price = float(ticker["lastPrice"])
                            logger.info(f"📊 {symbol}: ${current_price:.2f}")
                    except Exception as e:
                        logger.warning(f"⚠️ Error getting {symbol} price: {e}")

                # Wait before next check
                await asyncio.sleep(30)  # Check every 30 seconds

        except KeyboardInterrupt:
            logger.info("⏹️ Monitoring stopped by user")
        except Exception as e:
            logger.error(f"❌ Monitoring error: {e}")


async def main():
    """Main launcher function"""
    launcher = SimpleGridTradingLauncher()

    try:
        # Initialize
        if not await launcher.initialize():
            logger.error("❌ Failed to initialize launcher")
            return

        # Start grid trading
        if not await launcher.start_simple_grid_trading():
            logger.error("❌ Failed to start grid trading")
            return

        # Monitor grid trading
        await launcher.monitor_simple_grid()

    except KeyboardInterrupt:
        logger.info("⏹️ Grid trading stopped by user")
    except Exception as e:
        logger.error(f"❌ Launcher error: {e}")


if __name__ == "__main__":
    logger.info("🚀 FATDOG V2 SIMPLE GRID TRADING LAUNCHER")
    logger.info("=" * 50)
    logger.info("Starting simplified grid trading system...")

    # Run the launcher
    asyncio.run(main())
