#!/usr/bin/env python3
"""
WebSocket-First Market Data Manager
===================================

Prioritizes WebSocket connections for all Bitget processes and price-related activities.
Falls back to REST API only when WebSocket connections fail.

Features:
- WebSocket-First approach for all price data
- Batch subscription support for 900+ symbols
- Automatic REST fallback on WebSocket failures
- Connection pooling and rate limiting
- Real-time data caching with TTL
- Support for tickers, orderbooks, trades, and OHLCV
"""

import asyncio
import json
import time
import logging
from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass
from decimal import Decimal
import websockets
from websockets.exceptions import ConnectionClosed, ConnectionClosedError

from src.ultra.utils.lightweight_debug_suite import DebugSuite
from src.ultra.worker.trade_executor.websocket_client import BitgetWebSocketClient

# Initialize debug suite
debug = DebugSuite(
    log_file="websocket_first_market_data.log",
    log_level="INFO",
    enable_console=True,
    enable_file=True,
)
debug.start_logging()

logger = logging.getLogger(__name__)


@dataclass
class WebSocketData:
    """Real-time WebSocket data structure"""

    symbol: str
    data_type: str  # 'ticker', 'orderbook', 'trade', 'ohlcv'
    data: Dict[str, Any]
    timestamp: float
    source: str = "websocket"


class WebSocketFirstMarketDataManager:
    """
    WebSocket-First Market Data Manager

    Prioritizes WebSocket connections for all price-related activities
    with automatic REST fallback for reliability.
    """

    def __init__(self, ccxt_exchange=None, max_websocket_connections: int = 5):
        """Initialize WebSocket-First market data manager"""
        self.ccxt_exchange = ccxt_exchange
        self.max_websocket_connections = max_websocket_connections

        # WebSocket clients for connection pooling
        self.websocket_clients: List[BitgetWebSocketClient] = []
        self.active_connections: int = 0

        # Real-time data storage
        self.websocket_data: Dict[str, WebSocketData] = {}
        self.data_cache: Dict[str, Dict] = {}
        self.cache_ttl = {
            "ticker": 1.0,  # 1 second for tickers
            "orderbook": 0.5,  # 0.5 seconds for orderbooks
            "trade": 2.0,  # 2 seconds for trades
            "ohlcv": 5.0,  # 5 seconds for OHLCV
        }

        # Subscription management
        self.subscribed_symbols: Dict[str, Set[str]] = {
            "ticker": set(),
            "orderbook": set(),
            "trade": set(),
            "ohlcv": set(),
        }

        # Connection and performance metrics
        self.connection_attempts = 0
        self.websocket_success_rate = 0.0
        self.rest_fallback_count = 0
        self.last_connection_time = 0.0

        # WebSocket configuration
        self.ws_config = {
            "public_url": "wss://ws.bitget.com/v2/ws/public",
            "private_url": "wss://ws.bitget.com/v2/ws/private",
            "max_symbols_per_connection": 100,  # Bitget limit
            "reconnect_delay": 5.0,
            "heartbeat_interval": 30.0,
        }

        debug.info("🚀 WebSocket-First Market Data Manager initialized")
        debug.info(f"   ├─ Max WebSocket connections: {max_websocket_connections}")
        debug.info(
            f"   ├─ Symbols per connection: {self.ws_config['max_symbols_per_connection']}"
        )
        debug.info(f"   └─ Cache TTLs: {self.cache_ttl}")

    async def initialize_websockets(self) -> bool:
        """
        Initialize WebSocket connection pool
        Returns True if at least one WebSocket connection is successful
        """
        try:
            debug.info("🔌 Initializing WebSocket connection pool...")

            # Create multiple WebSocket clients for connection pooling
            for i in range(self.max_websocket_connections):
                try:
                    client = BitgetWebSocketClient()
                    await client.connect_public()
                    self.websocket_clients.append(client)
                    self.active_connections += 1
                    debug.success(
                        f"✅ WebSocket connection {i+1}/{self.max_websocket_connections} established"
                    )

                    # Start listening in background
                    asyncio.create_task(self._listen_websocket(client, f"pool_{i}"))

                except Exception as e:
                    debug.warning(f"⚠️ WebSocket connection {i+1} failed: {e}")
                    continue

            if self.active_connections > 0:
                debug.success(
                    f"✅ WebSocket pool initialized: {self.active_connections}/{self.max_websocket_connections} connections active"
                )
                self.connection_attempts += 1
                return True
            else:
                debug.error(
                    "❌ All WebSocket connections failed - will use REST fallback"
                )
                return False

        except Exception as e:
            debug.error(f"❌ WebSocket initialization failed: {e}")
            return False

    async def _listen_websocket(
        self, client: BitgetWebSocketClient, connection_id: str
    ):
        """Listen for WebSocket messages from a specific connection"""
        try:
            debug.info(f"📡 Starting WebSocket listener for {connection_id}")

            # Register message handler with existing client
            # This integrates with the existing _handle_public_message flow
            original_handler = client._handle_public_message

            async def wrapped_message_handler(message: str):
                """Wrapper to intercept and process messages for our cache"""
                try:
                    await self._process_websocket_message(message, connection_id)
                except Exception as e:
                    debug.error(
                        f"❌ Error processing WebSocket message from {connection_id}: {e}"
                    )

                # Call original handler to maintain existing functionality
                await original_handler(message)

            # Replace the handler temporarily
            client._handle_public_message = wrapped_message_handler

            # The existing client handles the actual listening in its own methods
            # We just need to ensure it stays connected
            while client.running:
                await asyncio.sleep(1)

        except Exception as e:
            debug.error(f"❌ WebSocket listener error for {connection_id}: {e}")
        finally:
            # Restore original handler
            if hasattr(client, "_handle_public_message"):
                client._handle_public_message = original_handler

    async def _process_websocket_message(self, message: str, connection_id: str):
        """Process incoming WebSocket message"""
        try:
            data = json.loads(message)

            if data.get("event") == "subscribe":
                debug.info(
                    f"📡 WebSocket subscription confirmed: {data.get('arg', {})}"
                )
                return

            if data.get("event") == "error":
                debug.error(f"📡 WebSocket error: {data}")
                return

            # Handle different data types
            if "data" in data:
                arg = data.get("arg", {})
                channel = arg.get("channel")
                symbol = arg.get("instId")

                if channel and symbol:
                    ws_data = WebSocketData(
                        symbol=symbol,
                        data_type=channel,
                        data=data["data"],
                        timestamp=time.time(),
                        source=f"websocket_{connection_id}",
                    )

                    # Store real-time data
                    cache_key = f"{channel}_{symbol}"
                    self.websocket_data[cache_key] = ws_data

                    # Update performance metrics
                    self._update_websocket_metrics()

                    debug.debug(
                        f"📡 Received {channel} data for {symbol} via {connection_id}"
                    )

        except json.JSONDecodeError as e:
            debug.error(f"❌ JSON decode error from WebSocket {connection_id}: {e}")
        except Exception as e:
            debug.error(f"❌ Error processing WebSocket message: {e}")

    async def subscribe_to_symbols(
        self, symbols: List[str], data_types: List[str]
    ) -> bool:
        """
        Subscribe to multiple symbols and data types using WebSocket batch subscriptions

        Args:
            symbols: List of symbols to subscribe to
            data_types: List of data types ('ticker', 'orderbook', 'trade', 'ohlcv')

        Returns:
            True if WebSocket subscription successful, False if REST fallback needed
        """
        if not self.active_connections:
            debug.warning("⚠️ No active WebSocket connections, will use REST fallback")
            return False

        try:
            debug.info(
                f"📡 Subscribing to {len(symbols)} symbols for {data_types} via WebSocket"
            )

            # Batch symbols by connection limit
            symbols_per_connection = self.ws_config["max_symbols_per_connection"]
            symbol_batches = [
                symbols[i : i + symbols_per_connection]
                for i in range(0, len(symbols), symbols_per_connection)
            ]

            success_count = 0
            total_subscriptions = len(symbol_batches) * len(data_types)

            for batch_idx, symbol_batch in enumerate(symbol_batches):
                if batch_idx >= len(self.websocket_clients):
                    break  # Not enough connections for this batch

                client = self.websocket_clients[batch_idx]

                for data_type in data_types:
                    try:
                        # Create subscription message
                        subscription = {
                            "op": "subscribe",
                            "args": [
                                {
                                    "instType": "USDT-FUTURES",
                                    "channel": data_type,
                                    "instId": symbol,
                                }
                                for symbol in symbol_batch
                            ],
                        }

                        # Send subscription using correct client method
                        subscription_msg = json.dumps(subscription)
                        await client._send_with_rate_limit(
                            client.public_ws, subscription_msg
                        )

                        # Track subscription
                        self.subscribed_symbols[data_type].update(symbol_batch)
                        success_count += 1

                        debug.info(
                            f"📡 Batch {batch_idx+1}: Subscribed {len(symbol_batch)} symbols to {data_type}"
                        )

                        # Small delay to avoid rate limiting
                        await asyncio.sleep(0.1)

                    except Exception as e:
                        debug.error(
                            f"❌ Failed to subscribe {data_type} for batch {batch_idx+1}: {e}"
                        )
                        continue

            success_rate = (
                success_count / total_subscriptions if total_subscriptions > 0 else 0
            )
            debug.info(
                f"📡 WebSocket subscription complete: {success_count}/{total_subscriptions} successful ({success_rate:.1%})"
            )

            return success_rate > 0.5  # Consider successful if >50% subscriptions work

        except Exception as e:
            debug.error(f"❌ WebSocket subscription failed: {e}")
            return False

    async def get_ticker_websocket_first(self, symbol: str) -> Optional[Dict]:
        """
        Get ticker data using WebSocket-First approach with REST fallback
        """
        cache_key = f"ticker_{symbol}"

        # Try WebSocket first
        if cache_key in self.websocket_data:
            ws_data = self.websocket_data[cache_key]
            if time.time() - ws_data.timestamp < self.cache_ttl["ticker"]:
                debug.debug(
                    f"📡 Ticker for {symbol} from WebSocket (age: {time.time() - ws_data.timestamp:.1f}s)"
                )
                return ws_data.data

        # WebSocket data not available or stale, try REST fallback
        debug.debug(f"🔄 Using REST fallback for ticker {symbol}")
        self.rest_fallback_count += 1

        try:
            if self.ccxt_exchange:
                ticker = await self.ccxt_exchange.fetch_ticker(symbol)

                # Cache REST data temporarily
                temp_ws_data = WebSocketData(
                    symbol=symbol,
                    data_type="ticker",
                    data=ticker,
                    timestamp=time.time(),
                    source="rest_fallback",
                )
                self.websocket_data[cache_key] = temp_ws_data

                return ticker
        except Exception as e:
            debug.error(f"❌ REST fallback failed for ticker {symbol}: {e}")

        return None

    async def get_orderbook_websocket_first(
        self, symbol: str, limit: int = 20
    ) -> Optional[Dict]:
        """
        Get orderbook data using WebSocket-First approach with REST fallback
        """
        cache_key = f"orderbook_{symbol}"

        # Try WebSocket first
        if cache_key in self.websocket_data:
            ws_data = self.websocket_data[cache_key]
            if time.time() - ws_data.timestamp < self.cache_ttl["orderbook"]:
                debug.debug(
                    f"📡 Orderbook for {symbol} from WebSocket (age: {time.time() - ws_data.timestamp:.1f}s)"
                )
                return ws_data.data

        # REST fallback
        debug.debug(f"🔄 Using REST fallback for orderbook {symbol}")
        self.rest_fallback_count += 1

        try:
            if self.ccxt_exchange:
                orderbook = await self.ccxt_exchange.fetch_order_book(symbol, limit)

                # Cache REST data temporarily
                temp_ws_data = WebSocketData(
                    symbol=symbol,
                    data_type="orderbook",
                    data=orderbook,
                    timestamp=time.time(),
                    source="rest_fallback",
                )
                self.websocket_data[cache_key] = temp_ws_data

                return orderbook
        except Exception as e:
            debug.error(f"❌ REST fallback failed for orderbook {symbol}: {e}")

        return None

    async def get_trades_websocket_first(
        self, symbol: str, limit: int = 50
    ) -> Optional[List]:
        """
        Get recent trades using WebSocket-First approach with REST fallback
        """
        cache_key = f"trade_{symbol}"

        # Try WebSocket first
        if cache_key in self.websocket_data:
            ws_data = self.websocket_data[cache_key]
            if time.time() - ws_data.timestamp < self.cache_ttl["trade"]:
                debug.debug(
                    f"📡 Trades for {symbol} from WebSocket (age: {time.time() - ws_data.timestamp:.1f}s)"
                )
                return ws_data.data

        # REST fallback
        debug.debug(f"🔄 Using REST fallback for trades {symbol}")
        self.rest_fallback_count += 1

        try:
            if self.ccxt_exchange:
                trades = await self.ccxt_exchange.fetch_trades(symbol, limit=limit)

                # Cache REST data temporarily
                temp_ws_data = WebSocketData(
                    symbol=symbol,
                    data_type="trade",
                    data=trades,
                    timestamp=time.time(),
                    source="rest_fallback",
                )
                self.websocket_data[cache_key] = temp_ws_data

                return trades
        except Exception as e:
            debug.error(f"❌ REST fallback failed for trades {symbol}: {e}")

        return None

    async def get_ohlcv_websocket_first(
        self, symbol: str, timeframe: str = "1m", limit: int = 100
    ) -> Optional[List]:
        """
        Get OHLCV data using WebSocket-First approach with REST fallback
        """
        cache_key = f"ohlcv_{symbol}_{timeframe}"

        # Try WebSocket first
        if cache_key in self.websocket_data:
            ws_data = self.websocket_data[cache_key]
            if time.time() - ws_data.timestamp < self.cache_ttl["ohlcv"]:
                debug.debug(
                    f"📡 OHLCV for {symbol} from WebSocket (age: {time.time() - ws_data.timestamp:.1f}s)"
                )
                return ws_data.data

        # REST fallback
        debug.debug(f"🔄 Using REST fallback for OHLCV {symbol}")
        self.rest_fallback_count += 1

        try:
            if self.ccxt_exchange:
                ohlcv = await self.ccxt_exchange.fetch_ohlcv(
                    symbol, timeframe=timeframe, limit=limit
                )

                # Cache REST data temporarily
                temp_ws_data = WebSocketData(
                    symbol=symbol,
                    data_type="ohlcv",
                    data=ohlcv,
                    timestamp=time.time(),
                    source="rest_fallback",
                )
                self.websocket_data[cache_key] = temp_ws_data

                return ohlcv
        except Exception as e:
            debug.error(f"❌ REST fallback failed for OHLCV {symbol}: {e}")

        return None

    async def batch_get_data_websocket_first(
        self, symbols: List[str], data_type: str
    ) -> Dict[str, Any]:
        """
        Batch get data for multiple symbols using WebSocket-First approach

        Args:
            symbols: List of symbols to fetch
            data_type: Type of data ('ticker', 'orderbook', 'trade', 'ohlcv')

        Returns:
            Dictionary mapping symbols to their data
        """
        results = {}

        # First, try to get from WebSocket cache
        for symbol in symbols:
            cache_key = f"{data_type}_{symbol}"
            if cache_key in self.websocket_data:
                ws_data = self.websocket_data[cache_key]
                if time.time() - ws_data.timestamp < self.cache_ttl[data_type]:
                    results[symbol] = ws_data.data

        # For missing symbols, use REST fallback
        missing_symbols = [s for s in symbols if s not in results]
        if missing_symbols:
            debug.debug(
                f"🔄 Using REST fallback for {len(missing_symbols)} missing {data_type} symbols"
            )

            # Fetch missing data in parallel
            tasks = []
            for symbol in missing_symbols:
                if data_type == "ticker":
                    tasks.append(self.get_ticker_websocket_first(symbol))
                elif data_type == "orderbook":
                    tasks.append(self.get_orderbook_websocket_first(symbol))
                elif data_type == "trade":
                    tasks.append(self.get_trades_websocket_first(symbol))
                elif data_type == "ohlcv":
                    tasks.append(self.get_ohlcv_websocket_first(symbol))

            # Execute in parallel
            if tasks:
                rest_results = await asyncio.gather(*tasks, return_exceptions=True)

                for symbol, result in zip(missing_symbols, rest_results):
                    if isinstance(result, Exception):
                        debug.error(f"❌ REST fallback failed for {symbol}: {result}")
                    elif result is not None:
                        results[symbol] = result

        debug.info(
            f"📊 Batch {data_type} complete: {len(results)}/{len(symbols)} symbols retrieved"
        )
        return results

    def _update_websocket_metrics(self):
        """Update WebSocket performance metrics"""
        total_requests = self.connection_attempts + self.rest_fallback_count
        if total_requests > 0:
            self.websocket_success_rate = (
                total_requests - self.rest_fallback_count
            ) / total_requests

    async def _handle_websocket_disconnect(
        self, client: BitgetWebSocketClient, connection_id: str
    ):
        """Handle WebSocket disconnection and attempt reconnection"""
        debug.warning(f"🔄 Handling WebSocket disconnect for {connection_id}")

        try:
            # Attempt reconnection with exponential backoff
            await asyncio.sleep(self.ws_config["reconnect_delay"])

            await client.connect_public()
            debug.success(f"✅ WebSocket {connection_id} reconnected successfully")

            # Restart listening
            asyncio.create_task(self._listen_websocket(client, connection_id))

        except Exception as e:
            debug.error(f"❌ WebSocket reconnection failed for {connection_id}: {e}")

    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get WebSocket performance metrics"""
        return {
            "active_websocket_connections": self.active_connections,
            "total_websocket_clients": len(self.websocket_clients),
            "websocket_success_rate": f"{self.websocket_success_rate:.1%}",
            "rest_fallback_count": self.rest_fallback_count,
            "connection_attempts": self.connection_attempts,
            "subscribed_symbols": {
                data_type: len(symbols)
                for data_type, symbols in self.subscribed_symbols.items()
            },
            "cached_data_points": len(self.websocket_data),
            "last_connection_time": self.last_connection_time,
        }

    async def cleanup(self):
        """Cleanup WebSocket connections and resources"""
        debug.info("🧹 Cleaning up WebSocket-First Market Data Manager...")

        for i, client in enumerate(self.websocket_clients):
            try:
                await client.close()
                debug.info(f"🔌 WebSocket connection {i+1} closed")
            except Exception as e:
                debug.warning(f"⚠️ Error closing WebSocket connection {i+1}: {e}")

        self.websocket_clients.clear()
        self.active_connections = 0
        debug.info("✅ WebSocket-First Market Data Manager cleanup complete")
