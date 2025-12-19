#!/usr/bin/env python3
"""
WebSocket Manager for Real-Time Market Data - Bitget Version
===========================================================

Provides real-time price feeds, orderbook updates, and trade execution
for the ML coin assessment system. Eliminates stale data from REST polling.
"""

import asyncio
import websockets
import json
import logging
import threading
from typing import Dict, Callable, Any, Optional, List
from datetime import datetime
from collections import defaultdict, deque

logger = logging.getLogger(__name__)


# Inline safe async decorator (bypassing import issues)
import functools


def safe_async_trade(default_return=None):
    """Decorator for trading functions with error handling"""

    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                logger.error(f"❌ {func.__name__} failed: {str(e)}")
                return default_return

        return wrapper

    return decorator


def safe_async_market_data(default_return=None):
    """Decorator for market data functions with timeout"""

    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                logger.warning(f"⚠️ {func.__name__} failed: {str(e)}")
                return default_return

        return wrapper

    return decorator


class BitgetWebSocketManager:
    """
    Real-time WebSocket manager for Bitget futures market data.

    Features:
    - Real-time price updates (tick data)
    - Live orderbook depth
    - Trade stream for volume analysis
    - Automatic reconnection
    - Data buffering for ML feature extraction
    - Connection pooling for 100+ symbols
    """

    def __init__(
        self, api_key: str = None, secret_key: str = None, passphrase: str = None
    ):
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase

        # Connection management
        self.ws_connections = {}  # connection_id -> websocket
        self.message_handler_tasks = {}  # connection_id -> task handle
        self.callbacks = defaultdict(list)  # symbol -> [callbacks]
        self.running = False
        self.data_buffers = {}
        self.last_update = {}

        # Pending subscriptions for batching
        self._pending_subscriptions = set()
        self._batch_task = None

        # Reconnection locks to prevent concurrent reconnects
        self.reconnecting = {}  # connection_id -> bool

        # Retry tracking
        self.connection_retries = {}  # connection_id -> retry count
        self.max_retries = 5  # Maximum retry attempts
        self.base_retry_delay = 1  # Base delay in seconds
        self.max_retry_delay = 30  # Maximum delay in seconds

        # Bitget WebSocket configuration
        self.public_ws_url = "wss://ws.bitget.com/v2/ws/public"
        self.max_symbols_per_connection = 30
        self.connection_subscriptions = defaultdict(
            set
        )  # connection_id -> set of symbols
        self.symbol_to_connection = {}  # symbol -> connection_id

        # Data storage
        self.orderbook_data = {}  # symbol -> orderbook
        self.trade_data = deque(maxlen=1000)  # Recent trades
        self.ticker_data = {}  # symbol -> ticker info

        logger.info("[WS] Bitget WebSocket Manager initialized")

    async def start(self):
        """Start WebSocket connections."""
        if self.running:
            return

        self.running = True
        logger.info("[WS] Starting Bitget WebSocket connections...")

        # Create initial connection
        await self._create_connection(0)

        # Start batch subscription task
        self._batch_task = asyncio.create_task(self._batch_subscribe())

        # Temporarily disable connection monitoring to isolate reconnect issues
        # asyncio.create_task(self._monitor_connections())

    async def stop(self):
        """Stop all WebSocket connections."""
        self.running = False

        for conn_id, ws in list(self.ws_connections.items()):
            try:
                if ws and ws.state != 1:  # state 1 = OPEN
                    await ws.close()
            except Exception as e:
                logger.error(f"Error closing WebSocket connection {conn_id}: {e}")

        self.ws_connections.clear()
        logger.info("[WS] WebSocket connections stopped")

    def subscribe_to_symbol(
        self, symbol: str, callback: Callable[[Dict[str, Any]], None]
    ):
        """
        Subscribe to real-time data for a symbol.

        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            callback: Function to call with market data updates
        """
        # Add callback
        self.callbacks[symbol].append(callback)

        # Initialize data buffer if needed
        if symbol not in self.data_buffers:
            self.data_buffers[symbol] = {
                "price": None,
                "orderbook": {"bids": [], "asks": []},
                "trades": [],
                "volume": 0.0,
                "last_update": None,
            }

        # Add to pending subscriptions
        if symbol not in self.symbol_to_connection:
            self._pending_subscriptions.add(symbol)

        logger.info(f"[WS] Queued subscription for {symbol}")

    async def _batch_subscribe(self):
        """Batch process pending subscriptions"""
        while self.running:
            try:
                if self._pending_subscriptions:
                    # Get a copy of pending subscriptions
                    symbols = list(self._pending_subscriptions)
                    self._pending_subscriptions.clear()

                    logger.info(f"[WS] Batch subscribing to {len(symbols)} symbols")

                    # Process symbols in batches
                    for symbol in symbols:
                        try:
                            await self._subscribe_symbol(symbol)
                            # Small delay between subscriptions
                            await asyncio.sleep(0.2)
                        except Exception as e:
                            logger.error(
                                f"[ERROR] Failed to subscribe to {symbol}: {e}"
                            )

                # Wait before checking again
                await asyncio.sleep(1)

            except Exception as e:
                logger.error(f"[ERROR] Batch subscription error: {e}")
                await asyncio.sleep(5)

    async def _subscribe_symbol(self, symbol: str):
        """Subscribe to a symbol on available connection"""
        # Find connection with space
        conn_id = self._find_available_connection()
        if conn_id is None:
            # Create new connection
            conn_id = len(self.ws_connections)
            await self._create_connection(conn_id)

        # Subscribe to symbol
        await self._send_subscription(conn_id, symbol)
        self.symbol_to_connection[symbol] = conn_id
        self.connection_subscriptions[conn_id].add(symbol)

        logger.info(f"[WS] Subscribed to {symbol} WebSocket feed")

    async def _create_connection(self, conn_id: int):
        """Create a new WebSocket connection"""
        try:
            # Cancel existing message handler if any
            if conn_id in self.message_handler_tasks:
                task = self.message_handler_tasks[conn_id]
                if not task.done():
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass

            ws = await websockets.connect(
                self.public_ws_url, ping_interval=20, ping_timeout=10
            )
            self.ws_connections[conn_id] = ws
            self.connection_subscriptions[conn_id] = set()

            # Start message handler and track it
            task = asyncio.create_task(self._handle_messages(conn_id))
            self.message_handler_tasks[conn_id] = task

            # Wait a moment for handler to start
            await asyncio.sleep(0.5)

            logger.info(f"[OK] Created WebSocket connection {conn_id}")
        except Exception as e:
            logger.error(f"[ERROR] Failed to create connection {conn_id}: {e}")
            raise

    def _find_available_connection(self) -> Optional[int]:
        """Find connection with available subscription slots"""
        for conn_id, symbols in self.connection_subscriptions.items():
            if len(symbols) < self.max_symbols_per_connection:
                return conn_id
        return None

    async def _send_subscription(self, conn_id: int, symbol: str):
        """Send subscription message for symbol"""
        if conn_id not in self.ws_connections:
            return

        ws = self.ws_connections[conn_id]

        # Bitget v2 public WS expects instId like BTCUSDT (no _UMCBL suffix)
        ws_symbol = (
            symbol.upper()
            .replace("_UMCBL", "")
            .replace("_CMCBL", "")
            .replace("_DMCBL", "")
        )

        # Subscribe to orderbook (books) channel
        books_msg = {
            "op": "subscribe",
            "args": [
                {
                    "instType": "USDT-FUTURES",
                    "channel": "books",
                    "instId": ws_symbol,
                }
            ],
        }

        # Subscribe to ticker channel for price data
        ticker_msg = {
            "op": "subscribe",
            "args": [
                {
                    "instType": "USDT-FUTURES",
                    "channel": "ticker",
                    "instId": ws_symbol,
                }
            ],
        }

        # Subscribe to trades channel for trade data
        trades_msg = {
            "op": "subscribe",
            "args": [
                # Bitget v2 uses "trade" channel name
                {
                    "instType": "USDT-FUTURES",
                    "channel": "trade",
                    "instId": ws_symbol,
                }
            ],
        }

        try:
            await ws.send(json.dumps(books_msg))
            await asyncio.sleep(0.05)
            await ws.send(json.dumps(ticker_msg))
            await asyncio.sleep(0.05)
            await ws.send(json.dumps(trades_msg))
            logger.info(f"[WS] Subscribed to {ws_symbol} orderbook + ticker + trade")
            await asyncio.sleep(0.1)
        except Exception as e:
            logger.error(f"[ERROR] Failed to subscribe to {symbol}: {e}")

    async def _handle_messages(self, conn_id: int):
        """Handle incoming messages from connection"""
        if conn_id not in self.ws_connections:
            return

        ws = self.ws_connections[conn_id]

        try:
            async for message in ws:
                try:
                    data = json.loads(message)
                    await self._process_message(data)
                except json.JSONDecodeError:
                    logger.warning(f"[WARN] Invalid JSON from connection {conn_id}")
                except Exception as e:
                    logger.error(f"[ERROR] Error processing message: {e}")
        except websockets.exceptions.ConnectionClosed:
            logger.warning(f"[WARN] Connection {conn_id} closed")
            await self._reconnect_connection(conn_id)
        except Exception as e:
            logger.error(f"[ERROR] Connection {conn_id} error: {e}")
            await self._reconnect_connection(conn_id)

    async def _process_message(self, data: Dict):
        """Process incoming WebSocket message"""
        if "event" in data:
            # System message
            return

        if "data" not in data:
            return

        # Extract channel and symbol
        arg = data.get("arg", {})
        channel = arg.get("channel")
        symbol = arg.get("instId")

        if not symbol:
            return

        # Update data buffer
        if symbol not in self.data_buffers:
            self.data_buffers[symbol] = {
                "price": None,
                "orderbook": {"bids": [], "asks": []},
                "trades": [],
                "volume": 0.0,
                "last_update": None,
            }

        buffer = self.data_buffers[symbol]
        buffer["last_update"] = datetime.now()

        # Process based on channel
        if channel == "books":
            # Orderbook data - Bitget returns list, extract first item
            raw_book = data["data"]
            if isinstance(raw_book, list) and raw_book:
                book_data = raw_book[0] if len(raw_book) == 1 else raw_book
                # Parse bids/asks - Bitget format: [[price, size], ...]
                parsed_book = {
                    "bids": [
                        [float(b[0]), float(b[1])] for b in book_data.get("bids", [])
                    ],
                    "asks": [
                        [float(a[0]), float(a[1])] for a in book_data.get("asks", [])
                    ],
                    "ts": book_data.get("ts", 0),
                }
                buffer["orderbook"] = parsed_book
                self.orderbook_data[symbol] = parsed_book
            else:
                buffer["orderbook"] = raw_book
                self.orderbook_data[symbol] = raw_book
        elif channel in ("trades", "trade"):
            # Trade data - Bitget format: [trade_id, price, size, side, timestamp]
            for trade_data in data["data"]:
                # Parse Bitget trade format
                if isinstance(trade_data, list) and len(trade_data) >= 5:
                    trade = {
                        "symbol": symbol,
                        "trade_id": trade_data[0],
                        "price": float(trade_data[1]),
                        "amount": float(trade_data[2]),
                        "side": trade_data[3].lower(),  # buy/sell
                        "timestamp": int(trade_data[4]),
                    }
                else:
                    # Fallback for different format
                    trade = trade_data
                    trade["symbol"] = symbol

                buffer["trades"].append(trade)
                self.trade_data.append(trade)
        elif channel in ("ticker", "tickers"):
            # Ticker data - handle both channel names
            ticker_data = data["data"]
            if isinstance(ticker_data, list) and ticker_data:
                ticker_data = ticker_data[0]
            buffer["price"] = float(ticker_data.get("lastPr", 0))
            self.ticker_data[symbol] = ticker_data

        # Call callbacks (handle both sync and async)
        for callback in self.callbacks[symbol]:
            try:
                import inspect

                if inspect.iscoroutinefunction(callback):
                    # Async callback - schedule it
                    asyncio.create_task(callback(buffer))
                else:
                    # Sync callback - call directly
                    callback(buffer)
            except Exception as e:
                logger.error(f"[ERROR] Callback error for {symbol}: {e}")

    async def _reconnect_connection(self, conn_id: int):
        """Reconnect a failed connection with exponential backoff"""
        if not self.running:
            return

        # Check if already reconnecting
        if self.reconnecting.get(conn_id, False):
            logger.debug(f"[WS] Connection {conn_id} already reconnecting, skipping")
            return

        # Check retry count
        retry_count = self.connection_retries.get(conn_id, 0)
        if retry_count >= self.max_retries:
            logger.error(
                f"[ERROR] Max retries ({self.max_retries}) exceeded for connection {conn_id}"
            )
            return

        # Set reconnecting flag
        self.reconnecting[conn_id] = True

        try:
            # Calculate delay with exponential backoff
            delay = min(self.base_retry_delay * (2**retry_count), self.max_retry_delay)

            logger.warning(
                f"[RETRY] Reconnecting connection {conn_id} (attempt {retry_count + 1}/{self.max_retries}) after {delay}s delay"
            )

            # Wait before retrying
            await asyncio.sleep(delay)

            # Store old subscriptions
            old_subscriptions = self.connection_subscriptions[conn_id].copy()

            # Close and recreate
            if conn_id in self.ws_connections:
                try:
                    await self.ws_connections[conn_id].close()
                except:
                    pass

            await self._create_connection(conn_id)

            # Reset retry count on successful connection
            self.connection_retries[conn_id] = 0

            # Resubscribe to symbols
            for symbol in old_subscriptions:
                await self._send_subscription(conn_id, symbol)
                self.symbol_to_connection[symbol] = conn_id

            self.connection_subscriptions[conn_id] = old_subscriptions
            logger.info(f"[OK] Reconnected connection {conn_id}")
        except Exception as e:
            # Increment retry count
            self.connection_retries[conn_id] = retry_count + 1
            logger.error(f"[ERROR] Failed to reconnect connection {conn_id}: {e}")

            # Schedule another retry if we haven't exceeded max retries
            if self.connection_retries[conn_id] < self.max_retries:
                asyncio.create_task(self._reconnect_connection(conn_id))
        finally:
            # Clear reconnecting flag
            self.reconnecting[conn_id] = False

    async def _monitor_connections(self):
        """Monitor connection health"""
        while self.running:
            try:
                # Check connection health
                for conn_id, ws in list(self.ws_connections.items()):
                    if ws.state != 1:  # state 1 = OPEN
                        logger.warning(f"[WARN] Connection {conn_id} is closed")
                        await self._reconnect_connection(conn_id)

                await asyncio.sleep(30)  # Check every 30 seconds
            except Exception as e:
                logger.error(f"[ERROR] Monitor error: {e}")
                await asyncio.sleep(10)

    def get_orderbook(self, symbol: str) -> Optional[Dict]:
        """Get cached orderbook for symbol"""
        return self.orderbook_data.get(symbol)

    def get_recent_trades(self, symbol: str, limit: int = 100) -> List[Dict]:
        """Get recent trades for symbol"""
        trades = [t for t in self.trade_data if t.get("symbol") == symbol]
        return trades[-limit:] if trades else []

    def get_ticker(self, symbol: str) -> Optional[Dict]:
        """Get cached ticker data for symbol"""
        return self.ticker_data.get(symbol)


# Backward compatibility
WebSocketManager = BitgetWebSocketManager
