#!/usr/bin/env python3
"""
REST API MARKET DATA PROVIDER
=============================

Fallback market data provider using REST API when WebSocket fails.
Provides reliable futures market data for trading signals.

Features:
- Fetches futures ticker data from Bitget REST API
- Updates every 5 seconds (configurable)
- No authentication required for public market data
- Compatible with existing trading system
"""

import asyncio
import json
import time
import aiohttp
from typing import Dict, List, Optional
from dataclasses import dataclass

from ..utils.lightweight_debug_suite import DebugSuite

# Initialize debug suite
debug = DebugSuite(
    log_file="market_data_rest_debug.log",
    log_level="INFO",
    enable_console=True,
    enable_file=True,
)
debug.start_logging()


@dataclass
class TickerData:
    """Futures ticker data structure"""

    symbol: str
    price: float
    volume: float
    change_24h: float
    timestamp: float


class RestMarketDataProvider:
    """REST API market data provider for futures"""

    def __init__(self, update_interval: float = 5.0):
        self.base_url = "https://api.bitget.com"
        self.update_interval = update_interval
        self.session: Optional[aiohttp.ClientSession] = None
        self.is_running = False
        self.market_data: Dict[str, Dict] = {}
        self.last_update = 0

        # Default symbols to track (USDT perpetual futures)
        self.symbols = [
            "BTCUSDT",
            "ETHUSDT",
            "SOLUSDT",
            "ADAUSDT",
            "DOTUSDT",
            "LINKUSDT",
            "AVAXUSDT",
            "MATICUSDT",
            "UNIUSDT",
            "ATOMUSDT",
        ]

        debug.info("📊 REST Market Data Provider initialized")
        debug.info(f"   ├─ Update interval: {self.update_interval}s")
        debug.info(f"   ├─ Symbols tracked: {len(self.symbols)}")
        debug.info(f"   └─ Endpoint: {self.base_url}/api/v2/mix/market/tickers")

    async def initialize(self) -> bool:
        """Initialize HTTP session"""
        try:
            self.session = aiohttp.ClientSession()
            debug.info("✅ REST market data provider initialized")
            return True
        except Exception as e:
            debug.error(f"❌ REST provider initialization failed: {e}")
            return False

    async def start_updates(self):
        """Start continuous market data updates"""
        if not self.session:
            debug.error("❌ Session not initialized")
            return

        self.is_running = True
        debug.info("🚀 Starting REST market data updates...")

        try:
            while self.is_running:
                await self._update_market_data()
                await asyncio.sleep(self.update_interval)
        except Exception as e:
            debug.error(f"❌ Market data update loop failed: {e}")
        finally:
            await self.stop()

    async def _update_market_data(self):
        """Fetch latest market data from REST API"""
        try:
            # Fetch futures ticker data
            url = f"{self.base_url}/api/v2/mix/market/tickers"
            params = {"productType": "USDT-FUTURES", "symbol": ",".join(self.symbols)}

            async with self.session.get(url, params=params, timeout=10) as response:
                if response.status == 200:
                    data = await response.json()

                    if data.get("code") == "00000" and "data" in data:
                        self._parse_ticker_data(data["data"])
                        self.last_update = time.time()
                        debug.info(f"📊 Updated {len(self.market_data)} symbols")
                    else:
                        debug.warning(f"⚠️ API error: {data.get('msg', 'Unknown')}")
                else:
                    debug.warning(f"⚠️ HTTP error: {response.status}")

        except asyncio.TimeoutError:
            debug.warning("⚠️ Market data fetch timeout")
        except Exception as e:
            debug.error(f"❌ Market data fetch failed: {e}")

    def _parse_ticker_data(self, tickers: List[Dict]):
        """Parse ticker data from API response"""
        try:
            for ticker in tickers:
                symbol = ticker.get("symbol", "")
                if symbol in self.symbols:
                    # Calculate 24h change
                    last_price = float(ticker.get("lastPr", 0))
                    open_price = float(ticker.get("open24hPr", 0))
                    change_24h = (
                        ((last_price - open_price) / open_price * 100)
                        if open_price > 0
                        else 0.0
                    )

                    self.market_data[symbol] = {
                        "price": last_price,
                        "volume": float(ticker.get("baseVol24h", 0)),
                        "change_24h": change_24h / 100,  # Convert to decimal
                        "timestamp": time.time(),
                    }

        except Exception as e:
            debug.error(f"❌ Ticker data parsing failed: {e}")

    def get_market_data(self) -> Dict[str, Dict]:
        """Get current market data"""
        return self.market_data.copy()

    def get_symbol_data(self, symbol: str) -> Optional[Dict]:
        """Get data for specific symbol"""
        return self.market_data.get(symbol)

    async def stop(self):
        """Stop market data updates"""
        debug.info("⏹️ Stopping REST market data provider...")
        self.is_running = False

        if self.session:
            await self.session.close()

        debug.info("✅ REST market data provider stopped")


# Backward compatibility
MarketDataProvider = RestMarketDataProvider
