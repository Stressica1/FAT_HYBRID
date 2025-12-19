#!/usr/bin/env python3
"""
BITGET WEBSOCKET MANAGER
========================

Real-time WebSocket manager for Bitget L2 market data.
Handles connection pooling and subscription management for 100+ symbols.

Author: FATDOG Trading System
Version: 1.0.0
"""

import asyncio
import json
import logging
import time
from typing import Dict, List, Optional, Set, Callable, Any
from datetime import datetime, timedelta
import websockets
from collections import defaultdict, deque

logger = logging.getLogger(__name__)


class BitgetWebSocketManager:
    """
    WebSocket manager for real-time Bitget market data.

    Features:
    - Connection pooling for handling 100+ symbols
    - Priority-based subscriptions (active positions + top volume)
    - Automatic reconnection with exponential backoff
    - Data caching for L2 scanner integration
    """

    def __init__(
        self, api_key: str = None, secret_key: str = None, passphrase: str = None
    ):
        """
        Initialize WebSocket manager

        Args:
            api_key: Bitget API key (optional for public data)
            secret_key: Bitget secret key (optional for public data)
            passphrase: Bitget passphrase (optional for public data)
        """
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase

        # WebSocket endpoints
        self.public_ws_url = "wss://ws.bitget.com/mix/v1/stream"
        self.private_ws_url = (
            "wss://ws.bitget.com/mix/v1/stream"  # Same endpoint, different auth
        )

        # Connection management
        self.connections = {}  # connection_id -> WebSocketConnection
        self.subscriptions = defaultdict(set)  # connection_id -> set of symbols
        self.symbol_to_connection = {}  # symbol -> connection_id

        # Configuration
        self.max_symbols_per_connection = 30  # Bitget limit
        self.max_connections = 10  # Bitget limit
        self.reconnect_delay = 5  # seconds
        self.max_reconnect_attempts = 10

        # Data storage
        self.orderbook_data = {}  # symbol -> orderbook
        self.trade_data = deque(maxlen=1000)  # Recent trades
        self.ticker_data = {}  # symbol -> ticker info

        # Priority management
        self.priority_symbols = set()  # Active positions + top volume
        self.active_positions = set()
        self.top_volume_symbols = set()

        # Status tracking
        self.running = False
        self.last_ping = {}
        self.connection_health = {}

        logger.info("BitgetWebSocketManager initialized")

    async def start(self):
        """Start the WebSocket manager"""
        if self.running:
            logger.warning("WebSocket manager already running")
            return

        self.running = True
        logger.info("Starting BitgetWebSocketManager...")

        # Start initial connection
        await self._create_connection(0)

        # Start maintenance tasks
        asyncio.create_task(self._connection_monitor())
        asyncio.create_task(self._data_cleanup())

        logger.info("BitgetWebSocketManager started successfully")

    async def stop(self):
        """Stop the WebSocket manager"""
        self.running = False

        # Close all connections
        for conn_id, conn in list(self.connections.items()):
            await self._close_connection(conn_id)

        logger.info("BitgetWebSocketManager stopped")

    async def subscribe_symbols(self, symbols: List[str], priority: bool = False):
        """
        Subscribe to real-time data for symbols

        Args:
            symbols: List of symbols to subscribe
            priority: Whether these are priority symbols (active positions)
        """
        if not symbols:
            return

        # Update priority sets
        if priority:
            self.priority_symbols.update(symbols)
            self.active_positions.update(symbols)

        # Find or create connection for symbols
        for symbol in symbols:
            if symbol in self.symbol_to_connection:
                continue  # Already subscribed

            # Find connection with space
            conn_id = self._find_available_connection()
            if conn_id is None:
                # Create new connection
                conn_id = len(self.connections)
                if conn_id >= self.max_connections:
                    logger.warning(
                        f"Max connections reached, cannot subscribe to {symbol}"
                    )
                    continue
                await self._create_connection(conn_id)

            # Subscribe to symbol
            await self._subscribe_symbol(conn_id, symbol)

    async def unsubscribe_symbols(self, symbols: List[str]):
        """Unsubscribe from symbols"""
        for symbol in symbols:
            conn_id = self.symbol_to_connection.get(symbol)
            if conn_id:
                await self._unsubscribe_symbol(conn_id, symbol)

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

    async def update_top_volume_symbols(self, symbols: List[str]):
        """Update the list of top volume symbols to maintain"""
        # Remove old top symbols that aren't active positions
        old_top = self.top_volume_symbols - set(symbols)
        await self.unsubscribe_symbols(list(old_top - self.active_positions))

        # Add new top symbols
        self.top_volume_symbols = set(symbols)
        await self.subscribe_symbols(symbols, priority=False)

    async def _create_connection(self, conn_id: int):
        """Create a new WebSocket connection"""
        try:
            # Connect to public endpoint
            ws = await websockets.connect(
                self.public_ws_url, ping_interval=20, ping_timeout=10
            )

            # Store connection
            self.connections[conn_id] = {
                "websocket": ws,
                "subscriptions": set(),
                "last_ping": time.time(),
                "healthy": True,
            }

            # Start message handler
            asyncio.create_task(self._handle_messages(conn_id))

            logger.info(f"Created WebSocket connection {conn_id}")

        except Exception as e:
            logger.error(f"Failed to create connection {conn_id}: {e}")
            raise

    async def _close_connection(self, conn_id: int):
        """Close a WebSocket connection"""
        if conn_id in self.connections:
            conn = self.connections[conn_id]
            try:
                await conn["websocket"].close()
            except:
                pass
            del self.connections[conn_id]
            logger.info(f"Closed connection {conn_id}")

    def _find_available_connection(self) -> Optional[int]:
        """Find a connection with available subscription slots"""
        for conn_id, conn in self.connections.items():
            if len(conn["subscriptions"]) < self.max_symbols_per_connection:
                return conn_id
        return None

    async def _subscribe_symbol(self, conn_id: int, symbol: str):
        """Subscribe to a symbol on a specific connection"""
        if conn_id not in self.connections:
            return

        conn = self.connections[conn_id]
        ws = conn["websocket"]

        # Subscribe to orderbook
        subscribe_msg = {
            "op": "subscribe",
            "args": [
                {"instType": "USDT-FUTURES", "channel": "books", "instId": symbol}
            ],
        }

        try:
            await ws.send(json.dumps(subscribe_msg))
            conn["subscriptions"].add(symbol)
            self.symbol_to_connection[symbol] = conn_id
            logger.debug(f"Subscribed to {symbol} on connection {conn_id}")
        except Exception as e:
            logger.error(f"Failed to subscribe to {symbol}: {e}")

    async def _unsubscribe_symbol(self, conn_id: int, symbol: str):
        """Unsubscribe from a symbol"""
        if conn_id not in self.connections:
            return

        conn = self.connections[conn_id]
        ws = conn["websocket"]

        unsubscribe_msg = {
            "op": "unsubscribe",
            "args": [
                {"instType": "USDT-FUTURES", "channel": "books", "instId": symbol}
            ],
        }

        try:
            await ws.send(json.dumps(unsubscribe_msg))
            conn["subscriptions"].discard(symbol)
            del self.symbol_to_connection[symbol]
            logger.debug(f"Unsubscribed from {symbol}")
        except Exception as e:
            logger.error(f"Failed to unsubscribe from {symbol}: {e}")

    async def _handle_messages(self, conn_id: int):
        """Handle incoming messages from a connection"""
        conn = self.connections[conn_id]
        ws = conn["websocket"]

        try:
            async for message in ws:
                try:
                    data = json.loads(message)
                    await self._process_message(data)
                    conn["last_ping"] = time.time()
                except json.JSONDecodeError:
                    logger.warning(f"Invalid JSON from connection {conn_id}")
                except Exception as e:
                    logger.error(f"Error processing message: {e}")
        except websockets.exceptions.ConnectionClosed:
            logger.warning(f"Connection {conn_id} closed")
            await self._reconnect_connection(conn_id)
        except Exception as e:
            logger.error(f"Connection {conn_id} error: {e}")
            await self._reconnect_connection(conn_id)

    async def _process_message(self, data: Dict):
        """Process incoming WebSocket message"""
        if "event" in data:
            # System message (ping, welcome, etc.)
            if data.get("event") == "ping":
                # Respond to ping
                pass
            return

        if "data" not in data:
            return

        # Extract channel and symbol
        arg = data.get("arg", {})
        channel = arg.get("channel")
        symbol = arg.get("instId")

        if not symbol or not channel:
            return

        # Process based on channel
        if channel == "books":
            # Orderbook data
            self.orderbook_data[symbol] = data["data"]
        elif channel == "trades":
            # Trade data
            for trade in data["data"]:
                trade["symbol"] = symbol
                trade["timestamp"] = time.time()
                self.trade_data.append(trade)
        elif channel == "tickers":
            # Ticker data
            self.ticker_data[symbol] = data["data"]

    async def _reconnect_connection(self, conn_id: int):
        """Reconnect a failed connection"""
        if not self.running:
            return

        logger.warning(f"Attempting to reconnect connection {conn_id}")

        # Store subscriptions to restore
        old_subscriptions = self.connections[conn_id]["subscriptions"].copy()

        # Close old connection
        await self._close_connection(conn_id)

        # Attempt reconnection with exponential backoff
        delay = self.reconnect_delay
        for attempt in range(self.max_reconnect_attempts):
            try:
                await asyncio.sleep(delay)
                await self._create_connection(conn_id)

                # Restore subscriptions
                for symbol in old_subscriptions:
                    await self._subscribe_symbol(conn_id, symbol)

                logger.info(f"Successfully reconnected connection {conn_id}")
                return
            except Exception as e:
                logger.error(f"Reconnect attempt {attempt + 1} failed: {e}")
                delay *= 2  # Exponential backoff

        logger.error(
            f"Failed to reconnect connection {conn_id} after {self.max_reconnect_attempts} attempts"
        )

    async def _connection_monitor(self):
        """Monitor connection health"""
        while self.running:
            try:
                current_time = time.time()

                for conn_id, conn in list(self.connections.items()):
                    # Check for stale connection
                    if current_time - conn["last_ping"] > 60:  # 60 seconds timeout
                        logger.warning(f"Connection {conn_id} appears stale")
                        await self._reconnect_connection(conn_id)

                await asyncio.sleep(30)  # Check every 30 seconds
            except Exception as e:
                logger.error(f"Connection monitor error: {e}")
                await asyncio.sleep(10)

    async def _data_cleanup(self):
        """Clean up old data periodically"""
        while self.running:
            try:
                # Clean old orderbook data
                current_time = time.time()
                cutoff = current_time - 300  # 5 minutes

                # This is a simple cleanup - in practice you might want more sophisticated logic
                for symbol in list(self.orderbook_data.keys()):
                    if symbol not in self.symbol_to_connection:
                        del self.orderbook_data[symbol]

                await asyncio.sleep(60)  # Clean every minute
            except Exception as e:
                logger.error(f"Data cleanup error: {e}")
                await asyncio.sleep(30)

    def get_status(self) -> Dict:
        """Get manager status"""
        return {
            "running": self.running,
            "connections": len(self.connections),
            "total_subscriptions": sum(
                len(c["subscriptions"]) for c in self.connections.values()
            ),
            "priority_symbols": len(self.priority_symbols),
            "active_positions": len(self.active_positions),
            "top_volume_symbols": len(self.top_volume_symbols),
            "cached_orderbooks": len(self.orderbook_data),
            "cached_tickers": len(self.ticker_data),
            "recent_trades": len(self.trade_data),
        }


# Factory function for easy instantiation
def create_websocket_manager(
    api_key: str = None, secret_key: str = None, passphrase: str = None
) -> BitgetWebSocketManager:
    """Create BitgetWebSocketManager instance"""
    return BitgetWebSocketManager(api_key, secret_key, passphrase)
