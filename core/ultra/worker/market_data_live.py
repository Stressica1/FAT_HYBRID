"""
Live market data provider using REST API as WebSocket fallback
Ensures continuous market data flow for profitability testing
"""

import aiohttp
import asyncio
import time
from typing import Dict, List
from src.ultra.utils.lightweight_debug_suite import DebugSuite


class LiveMarketDataProvider:
    """REST API market data provider for live trading"""

    def __init__(self):
        self.session = None
        self.base_url = "https://api.bitget.com"
        self.last_update = 0
        self.update_interval = 5  # Update every 5 seconds
        self.debug = DebugSuite()
        self.debug.start_logging()

    async def initialize(self):
        """Initialize HTTP session"""
        self.session = aiohttp.ClientSession()
        self.debug.info("📡 Live market data provider initialized")

    async def shutdown(self):
        """Cleanup HTTP session"""
        if self.session:
            await self.session.close()

    async def get_ticker_data(self, symbols: List[str]) -> Dict[str, Dict]:
        """Fetch real ticker data from Bitget API"""
        try:
            if not self.session:
                await self.initialize()

            # Rate limiting - don't update too frequently
            if time.time() - self.last_update < self.update_interval:
                return {}

            market_data = {}

            for symbol in symbols:
                try:
                    # Convert symbol format for API
                    api_symbol = symbol.replace("/", "")
                    url = f"{self.base_url}/api/v2/mix/market/tickers?productType=usdt-futures&symbol={api_symbol}"

                    async with self.session.get(url, timeout=10) as response:
                        response.raise_for_status()
                        data = await response.json()

                        if data.get("code") == "00000" and data.get("data"):
                            ticker = data["data"][0]
                            market_data[symbol] = {
                                "symbol": ticker["symbol"],
                                "price": float(ticker["lastPr"]),
                                "volume": float(ticker["baseVolume24h"]),
                                "change_24h": float(ticker["priceChange24hPercent"]),
                                "timestamp": datetime.now().isoformat(),
                            }

                except Exception as e:
                    self.debug.error(f"Failed to fetch ticker for {symbol}: {e}")
                    continue

            self.last_update = time.time()
            return market_data

        except Exception as e:
            self.debug.error(f"Ticker data fetch failed: {e}")
            return {}

    async def get_orderbook(self, symbol: str, depth: int = 20) -> Dict:
        """Fetch real orderbook data from Bitget API"""
        try:
            if not self.session:
                await self.initialize()

            # Convert symbol format for API - use same format as working executor
            api_symbol = symbol.replace("/", "")
            url = f"{self.base_url}/api/v2/mix/market/orderbook?productType=usdt-futures&symbol={api_symbol}&limit={depth}"

            async with self.session.get(url, timeout=10) as response:
                response.raise_for_status()
                data = await response.json()

                if data.get("code") == "00000" and data.get("data"):
                    # Handle case where data is a list
                    book = data["data"]
                    if isinstance(book, list):
                        if not book:
                            return {"bids": [], "asks": []}
                        book = book[0]

                    # Convert to standard format
                    orderbook = {
                        "bids": [
                            [float(bid[0]), float(bid[1])]
                            for bid in book.get("bids", [])
                        ],
                        "asks": [
                            [float(ask[0]), float(ask[1])]
                            for ask in book.get("asks", [])
                        ],
                        "timestamp": book.get("ts", time.time()),
                    }
                    return orderbook
                else:
                    self.debug.error(f"Invalid orderbook response for {symbol}")
                    return {"bids": [], "asks": []}

        except Exception as e:
            self.debug.error(f"Orderbook fetch failed for {symbol}: {e}")
            return {"bids": [], "asks": []}

    async def get_recent_trades(self, symbol: str, limit: int = 50) -> List[Dict]:
        """Fetch recent trades from Bitget API"""
        try:
            if not self.session:
                await self.initialize()

            # Convert symbol format for API
            api_symbol = symbol.replace("/", "")
            url = f"{self.base_url}/api/v2/mix/market/fills?productType=usdt-futures&symbol={api_symbol}&limit={limit}"

            async with self.session.get(url, timeout=10) as response:
                response.raise_for_status()
                data = await response.json()

                if data.get("code") == "00000" and data.get("data"):
                    trades = []
                    for trade in data["data"]:
                        trades.append(
                            {
                                "timestamp": int(trade.get("ts", 0)),
                                "price": float(trade.get("price", 0)),
                                "size": float(trade.get("size", 0)),
                                "side": trade.get("side", "buy").lower(),
                            }
                        )
                    return trades
                else:
                    self.debug.error(f"Invalid trades response for {symbol}")
                    return []

        except Exception as e:
            self.debug.error(f"Trades fetch failed for {symbol}: {e}")
            return []
