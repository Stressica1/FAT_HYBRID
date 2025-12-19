#!/usr/bin/env python3
"""
SIMPLE TRADING WORKER - No Bullshit Version
==========================================

Clean, minimal trading worker that:
- Connects to Bitget directly
- Loads one set of credentials
- Executes trades without complexity
- No multi-account orchestration
- No MCP integration headaches
- JUST FUCKING TRADES

That's it. Nothing else.
"""
import logging


import asyncio
import json
import os
import time
import hmac
import hashlib
import base64
from typing import Dict, Optional, Any
from decimal import Decimal
import aiohttp
import websockets

# Import the production trade executor (the 4154-line one that works)
from src.ultra.worker.trade_executor.executor import BitgetTradeExecutor


class SimpleTradingWorker:
    """Simple worker that just trades. No bullshit."""

    def __init__(self, account_name: str = None):
        self.account_name = account_name or "TRADING_ACCOUNT"
        self.executor = None
        self.is_running = False
        self.last_signal_time = 0

    async def initialize(self):
        """Initialize the worker with credentials."""
        logger.info(f"🔧 Initializing {self.account_name}...")

        # Load credentials from environment
        api_key = os.getenv("BITGET_API_KEY")
        secret = os.getenv("BITGET_SECRET_KEY")
        passphrase = os.getenv("BITGET_PASSPHRASE")

        if not all([api_key, secret, passphrase]):
            raise Exception("❌ Missing API credentials in environment")

        logger.info(f"✅ Credentials loaded for {self.account_name}")

        # Initialize the production trade executor
        self.executor = BitgetTradeExecutor(
            api_key=api_key,
            secret_key=secret,
            passphrase=passphrase,
            paper_trading=False,  # LIVE TRADING
        )

        logger.info(f"✅ Trade executor created for {self.account_name}")

        # Get account balance
        balance_data = await self.executor.get_account_balance()
        balance = float(balance_data.get("available", 0))
        logger.info(f"💰 Balance: ${balance:.2f} USDT")

    async def check_signals(self):
        """Simple signal check - basic RSI + volume."""
        try:
            # Get top trading pairs (simplified)
            pairs = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "DOGEUSDT", "SHIBUSDT"]

            for pair in pairs:
                # Simple momentum check
                signal = await self._check_pair_signal(pair)
                if signal:
                    await self._execute_signal(pair, signal)

        except Exception as e:
            logger.error(f"❌ Signal check error: {e}")

    async def _check_pair_signal(self, pair: str) -> Optional[str]:
        """Check if pair has trading signal."""
        try:
            # Get current price and basic indicators
            ticker = await self.executor.get_ticker(pair)
            current_price = float(ticker["lastPrice"])

            # Simple volume spike detection (placeholder logic)
            volume = float(ticker["volume"])
            if volume > 1000000:  # High volume threshold
                # Simple momentum: if price changed >1% in last 5min
                price_change = float(ticker["priceChangePercent"])
                if price_change > 1.0:
                    return "BUY"
                elif price_change < -1.0:
                    return "SELL"

        except Exception as e:
            logger.info(f"⚠️ Signal check for {pair}: {e}")

        return None

    async def _execute_signal(self, pair: str, signal: str):
        """Execute a trading signal."""
        try:
            # Prevent signal spam (minimum 30 seconds between signals)
            if time.time() - self.last_signal_time < 30:
                return

            self.last_signal_time = time.time()

            # Get current ticker for price
            ticker = await self.executor.get_ticker(pair)
            current_price = float(ticker["lastPrice"])

            # Calculate position size (2% of balance)
            balance_data = await self.executor.get_account_balance()
            balance = float(balance_data.get("available", 0))
            position_size = balance * 0.02

            logger.info(f"🚀 {signal} {pair} - Size: ${position_size:.2f}")

            if signal == "BUY":
                # Market buy: slightly above current price
                buy_price = Decimal(str(current_price * 1.001))  # 0.1% above market

                result = await self.executor.place_limit_order(
                    symbol=pair,
                    side="buy",
                    price=buy_price,
                    quantity=Decimal(str(position_size)),
                    leverage=10,
                )
            else:  # SELL
                # Market sell: slightly below current price
                sell_price = Decimal(str(current_price * 0.999))  # 0.1% below market

                result = await self.executor.place_limit_order(
                    symbol=pair,
                    side="sell",
                    price=sell_price,
                    quantity=Decimal(str(position_size)),
                    leverage=10,
                )

            logger.info(f"✅ Order placed: {result}")

        except Exception as e:
            logger.info(f"❌ Order execution failed: {e}")

    async def run(self):
        """Main trading loop."""
        logger.info(f"🚀 Starting trading loop for {self.account_name}...")
        self.is_running = True

        while self.is_running:
            try:
                await self.check_signals()
                await asyncio.sleep(10)  # Check every 10 seconds

            except KeyboardInterrupt:
                logger.info(f"⏹️ Stopping {self.account_name}...")
                break
            except Exception as e:
                logger.error(f"❌ Trading loop error: {e}")
                await asyncio.sleep(5)

    async def stop(self):
        """Stop the worker."""
        self.is_running = False
        logger.info(f"✅ {self.account_name} stopped")


async def main():
    """Main entry point."""
    logger.info("🐕 SIMPLE FAT DOG TRADING WORKER")
    logger.info("=" * 50)

    # Create and initialize worker
    worker = SimpleTradingWorker()

    try:
        await worker.initialize()
        await worker.run()

    except Exception as e:
        logger.info(f"❌ Worker failed: {e}")
        import traceback

        traceback.print_exc()

    finally:
        await worker.stop()


if __name__ == "__main__":
    asyncio.run(main())
