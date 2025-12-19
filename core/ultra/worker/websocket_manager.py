#!/usr/bin/env python3
"""
Bitget WebSocket Manager
========================

Integration layer for Bitget WebSocket client with the trading system
Replaces ccxtpro WebSocket functionality

ULTRA HIGH IMPACT UPGRADES #1-5:
- Native Bitget WebSocket integration (no CCXT)
- Real-time position tracking
- Real-time P&L streaming
- Account balance streaming
- Efficient symbol scanning with batching

See bitget_websocket_manager.py for the new native implementation.
"""

import asyncio
import logging
from typing import Dict, List, Optional, Callable, Any
from collections import defaultdict, deque
import time

from .bitget_websocket import BitgetWebSocketClient, WebSocketConfig

logger = logging.getLogger(__name__)

# Import the new native Bitget WebSocket manager for enhanced features
try:
    from .bitget_websocket_manager import (
        BitgetWebSocketManager,
        create_bitget_ws_manager,
        Position,
        AccountBalance,
        PnLSnapshot,
    )

    BITGET_WS_AVAILABLE = True
except ImportError:
    BITGET_WS_AVAILABLE = False
    debug.warning(
        "Native Bitget WebSocket manager not available, falling back to legacy implementation with limited features (no real-time P&L, position tracking, or efficient batching)"
    )


class WebSocketManager:
    """
    Manages WebSocket connections and data streams for trading
    """

    def __init__(
        self,
        api_key: str = None,
        secret_key: str = None,
        passphrase: str = None,
        config: WebSocketConfig = None,
    ):
        """
        Initialize WebSocket manager

        Args:
            api_key: Bitget API key
            secret_key: Bitget secret key
            passphrase: Bitget passphrase
            config: WebSocket configuration
        """
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase
        self.config = config or WebSocketConfig()

        # WebSocket client
        self.ws_client: Optional[BitgetWebSocketClient] = None

        # Data storage
        self.orderbooks: Dict[str, Dict] = {}
        self.tickers: Dict[str, Dict] = {}
        self.trades: Dict[str, deque] = defaultdict(lambda: deque(maxlen=1000))
        self.positions: Dict[str, Dict] = {}
        self.orders: Dict[str, Dict] = {}

        # Callbacks for external handlers
        self.orderbook_callbacks: Dict[str, List[Callable]] = defaultdict(list)
        self.trade_callbacks: Dict[str, List[Callable]] = defaultdict(list)
        self.ticker_callbacks: Dict[str, List[Callable]] = defaultdict(list)
        self.position_callbacks: List[Callable] = []
        self.order_callbacks: List[Callable] = []

        # Connection state
        self.connected = False
        self.subscribed_symbols = set()

    async def start(self):
        """Start WebSocket connections"""
        max_retries = 5
        retry_delay = 5

        for attempt in range(max_retries):
            try:
                self.ws_client = BitgetWebSocketClient(
                    api_key=self.api_key,
                    secret_key=self.secret_key,
                    passphrase=self.passphrase,
                    config=self.config,
                )

                await self.ws_client.__aenter__()
                self.connected = True
                logger.info("✅ WebSocket manager started")

                # Start connection monitoring
                asyncio.create_task(self._monitor_connection())
                break

            except ConnectionRefusedError as e:
                logger.error(f"❌ Connection refused (attempt {attempt + 1}/{max_retries}): {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay)
                    retry_delay *= 2
                else:
                    raise
            except asyncio.TimeoutError as e:
                logger.error(f"❌ Connection timeout (attempt {attempt + 1}/{max_retries}): {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay)
                    retry_delay *= 2
                else:
                    raise
            except Exception as e:
                logger.error(f"❌ Failed to start WebSocket manager (attempt {attempt + 1}/{max_retries}): {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay)
                    retry_delay *= 2
                else:
                    raise

    async def stop(self):
        """Stop WebSocket connections"""
        if self.ws_client:
            await self.ws_client.__aexit__(None, None, None)
            self.connected = False
            logger.info("📡 WebSocket manager stopped")

    async def _monitor_connection(self):
        """Monitor WebSocket connection and auto-reconnect if needed"""
        while True:
            try:
                await asyncio.sleep(30)  # Check every 30 seconds

                if not self.connected or not self.ws_client:
                    logger.warning("⚠️ WebSocket disconnected, attempting reconnection...")
                    await self._reconnect()

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"❌ Connection monitor error: {e}")
                await asyncio.sleep(5)

    async def _reconnect(self):
        """Attempt to reconnect WebSocket"""
        max_retries = 3
        retry_delay = 10

        for attempt in range(max_retries):
            try:
                logger.info(f"🔄 Reconnecting WebSocket (attempt {attempt + 1}/{max_retries})")
                await self.start()

                # Resubscribe to all symbols
                if self.subscribed_symbols:
                    for symbol in self.subscribed_symbols:
                        await self.subscribe_orderbook(symbol)
                        await self.subscribe_trades(symbol)

                logger.info("✅ WebSocket reconnected successfully")
                break

            except Exception as e:
                logger.error(f"❌ Reconnection failed (attempt {attempt + 1}): {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delay)
                    retry_delay *= 2

    async def subscribe_orderbook(self, symbol: str, callback: Callable = None):
        """Subscribe to orderbook updates"""
        if not self.connected:
            logger.warning("⚠️ WebSocket not connected")
            return

        # Register callback
        if callback:
            self.orderbook_callbacks[symbol].append(callback)

        # Subscribe if not already
        if symbol not in self.subscribed_symbols:
            await self.ws_client.subscribe_public(
                "books5", symbol, callback=self._handle_orderbook
            )
            self.subscribed_symbols.add(symbol)

    async def subscribe_trades(self, symbol: str, callback: Callable = None):
        """Subscribe to trade updates"""
        if not self.connected:
            logger.warning("⚠️ WebSocket not connected")
            return

        # Register callback
        if callback:
            self.trade_callbacks[symbol].append(callback)

        # Subscribe
        await self.ws_client.subscribe_trades(symbol, self._handle_trades)

    async def subscribe_ticker(self, symbol: str, callback: Callable = None):
        """Subscribe to ticker updates"""
        if not self.connected:
            logger.warning("⚠️ WebSocket not connected")
            return

        # Register callback
        if callback:
            self.ticker_callbacks[symbol].append(callback)

        # Subscribe
        await self.ws_client.subscribe_ticker(symbol, self._handle_ticker)

    async def subscribe_positions(self, callback: Callable = None):
        """Subscribe to position updates"""
        if not self.connected:
            logger.warning("⚠️ WebSocket not connected")
            return

        # Register callback
        if callback:
            self.position_callbacks.append(callback)

        # Subscribe
        await self.ws_client.subscribe_positions(self._handle_positions)

    async def subscribe_orders(self, callback: Callable = None):
        """Subscribe to order updates"""
        if not self.connected:
            logger.warning("⚠️ WebSocket not connected")
            return

        # Register callback
        if callback:
            self.order_callbacks.append(callback)

        # Subscribe
        await self.ws_client.subscribe_orders(self._handle_orders)

    async def _handle_orderbook(self, data: List[Dict]):
        """Handle orderbook updates"""
        if not data:
            return

        # Parse orderbook data
        for item in data:
            symbol = item.get("instId", "")
            if symbol:
                # Convert to standard format
                orderbook = {
                    "symbol": symbol,
                    "bids": item.get("bids", []),
                    "asks": item.get("asks", []),
                    "ts": item.get("ts", int(time.time() * 1000)),
                }

                # Store
                self.orderbooks[symbol] = orderbook

                # Notify callbacks
                for callback in self.orderbook_callbacks[symbol]:
                    try:
                        if asyncio.iscoroutinefunction(callback):
                            await callback(orderbook)
                        else:
                            callback(orderbook)
                    except Exception as e:
                        logger.error(f"❌ Orderbook callback error: {e}")

    async def _handle_trades(self, data: List[Dict]):
        """Handle trade updates"""
        if not data:
            return

        # Parse trade data
        for item in data:
            symbol = item.get("instId", "")
            if symbol:
                # Convert to standard format
                trade = {
                    "symbol": symbol,
                    "price": float(item.get("price", 0)),
                    "size": float(item.get("size", 0)),
                    "side": item.get("side", ""),
                    "timestamp": item.get("ts", int(time.time() * 1000)),
                }

                # Store in deque
                self.trades[symbol].append(trade)

                # Notify callbacks
                for callback in self.trade_callbacks[symbol]:
                    try:
                        if asyncio.iscoroutinefunction(callback):
                            await callback(trade)
                        else:
                            callback(trade)
                    except Exception as e:
                        logger.error(f"❌ Trade callback error: {e}")

    async def _handle_ticker(self, data: List[Dict]):
        """Handle ticker updates for real-time P&L"""
        if not data:
            return

        # Parse ticker data
        for item in data:
            symbol = item.get("instId", "")
            if symbol:
                # Convert to standard format
                ticker = {
                    "symbol": symbol,
                    "last_price": float(item.get("lastPr", item.get("price", 0))),
                    "bid_price": float(item.get("bidPx", 0)),
                    "ask_price": float(item.get("askPx", 0)),
                    "volume_24h": float(item.get("baseVol24h", 0)),
                    "change_24h": float(item.get("change24h", 0)),
                    "high_24h": float(item.get("high24h", 0)),
                    "low_24h": float(item.get("low24h", 0)),
                    "timestamp": item.get("ts", int(time.time() * 1000)),
                }

                # Store
                self.tickers[symbol] = ticker

                # Notify callbacks (for real-time P&L tracking)
                for callback in self.ticker_callbacks[symbol]:
                    try:
                        if asyncio.iscoroutinefunction(callback):
                            await callback(symbol, ticker)
                        else:
                            callback(symbol, ticker)
                    except Exception as e:
                        logger.error(f"❌ Ticker callback error: {e}")

    async def _handle_positions(self, data: List[Dict]):
        """Handle position updates"""
        if not data:
            return

        # Update positions
        for item in data:
            symbol = item.get("instId", "")
            if symbol:
                self.positions[symbol] = item

        # Notify callbacks
        for callback in self.position_callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(data)
                else:
                    callback(data)
            except Exception as e:
                logger.error(f"❌ Position callback error: {e}")

    async def _handle_orders(self, data: List[Dict]):
        """Handle order updates"""
        if not data:
            return

        # Update orders
        for item in data:
            order_id = item.get("ordId", "")
            if order_id:
                self.orders[order_id] = item

        # Notify callbacks
        for callback in self.order_callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(data)
                else:
                    callback(data)
            except Exception as e:
                logger.error(f"❌ Order callback error: {e}")

    # Data access methods
    def get_orderbook(self, symbol: str) -> Optional[Dict]:
        """Get current orderbook for symbol"""
        return self.orderbooks.get(symbol)

    def get_recent_trades(self, symbol: str, limit: int = 100) -> List[Dict]:
        """Get recent trades for symbol"""
        trades = list(self.trades.get(symbol, []))
        return trades[-limit:] if trades else []

    def get_ticker(self, symbol: str) -> Optional[Dict]:
        """Get current ticker for symbol"""
        return self.tickers.get(symbol)

    def get_positions(self) -> List[Dict]:
        """Get all positions"""
        return list(self.positions.values())

    def get_orders(self) -> List[Dict]:
        """Get all orders"""
        return list(self.orders.values())

    # Compatibility methods to replace ccxtpro interface
    async def watch_orderbook(self, symbol: str, limit: int = 20) -> Dict:
        """Watch orderbook (ccxtpro compatibility)"""
        if symbol not in self.orderbooks:
            # Subscribe and wait for first update
            await self.subscribe_orderbook(symbol)
            for _ in range(50):  # Wait up to 5 seconds
                if symbol in self.orderbooks:
                    break
                await asyncio.sleep(0.1)

        return self.orderbooks.get(symbol, {})

    async def watch_trades(self, symbol: str, limit: int = 100) -> List[Dict]:
        """Watch trades (ccxtpro compatibility)"""
        if symbol not in self.trades or not self.trades[symbol]:
            # Subscribe and wait for first trades
            await self.subscribe_trades(symbol)
            for _ in range(50):  # Wait up to 5 seconds
                if self.trades.get(symbol):
                    break
                await asyncio.sleep(0.1)

        return self.get_recent_trades(symbol, limit)

    async def watch_positions(self) -> List[Dict]:
        """Watch positions (ccxtpro compatibility)"""
        if not self.positions:
            # Subscribe and wait for first update
            await self.subscribe_positions()
            for _ in range(50):  # Wait up to 5 seconds
                if self.positions:
                    break
                await asyncio.sleep(0.1)

        return self.get_positions()

    async def watch_orders(self) -> List[Dict]:
        """Watch orders (ccxtpro compatibility)"""
        if not self.orders:
            # Subscribe and wait for first update
            await self.subscribe_orders()
            for _ in range(50):  # Wait up to 5 seconds
                if self.orders:
                    break
                await asyncio.sleep(0.1)

        return self.get_orders()


# Singleton instance for global access
_websocket_manager: Optional[WebSocketManager] = None


def get_websocket_manager() -> Optional[WebSocketManager]:
    """Get global WebSocket manager instance"""
    return _websocket_manager


async def initialize_websocket_manager(
    api_key: str, secret_key: str, passphrase: str, config: WebSocketConfig = None
) -> WebSocketManager:
    """Initialize global WebSocket manager"""
    global _websocket_manager

    if _websocket_manager is None:
        _websocket_manager = WebSocketManager(
            api_key=api_key, secret_key=secret_key, passphrase=passphrase, config=config
        )
        await _websocket_manager.start()

    return _websocket_manager


async def shutdown_websocket_manager():
    """Shutdown global WebSocket manager"""
    global _websocket_manager

    if _websocket_manager:
        await _websocket_manager.stop()
        _websocket_manager = None


class EnhancedWebSocketManager:
    """
    ULTRA HIGH IMPACT UPGRADES #1-5: Enhanced WebSocket Manager

    Wraps the new native Bitget WebSocket implementation for:
    1. Native Bitget WebSocket without CCXT
    2. Real-time position tracking
    3. Real-time P&L streaming
    4. Account balance streaming
    5. Efficient symbol scanning with batching

    Falls back to legacy implementation if native manager unavailable.
    """

    def __init__(
        self,
        api_key: str = "",
        api_secret: str = "",
        passphrase: str = "",
        product_type: str = "USDT-FUTURES",
    ):
        self.api_key = api_key
        self.api_secret = api_secret
        self.passphrase = passphrase
        self.product_type = product_type

        # Try to use native Bitget manager, fall back to legacy
        if BITGET_WS_AVAILABLE:
            logger.info("✅ Using native Bitget WebSocket manager")
            self._native_manager = create_bitget_ws_manager(
                api_key=api_key,
                api_secret=api_secret,
                passphrase=passphrase,
                product_type=product_type,
            )
            self._legacy_manager = None
        else:
            logger.warning(
                "⚠️ Native Bitget WebSocket unavailable, using legacy manager"
            )
            self._native_manager = None
            self._legacy_manager = WebSocketManager()

        # Dashboard integration callback
        self.on_dashboard_update: Optional[Callable] = None

    async def connect(self) -> bool:
        """Connect to WebSocket (both public and private if credentials provided)"""
        if self._native_manager:
            public_ok = await self._native_manager.connect_public()
            private_ok = (
                await self._native_manager.connect_private() if self.api_key else False
            )
            return public_ok
        elif self._legacy_manager:
            return await self._legacy_manager.connect()
        return False

    async def disconnect(self):
        """Disconnect from WebSocket"""
        if self._native_manager:
            await self._native_manager.disconnect()
        elif self._legacy_manager:
            await self._legacy_manager.disconnect()

    async def subscribe_symbols(self, symbols: List[str], channels: List[str] = None):
        """
        UPGRADE #5: Efficient symbol scanning with batching

        Subscribe to multiple symbols efficiently
        """
        channels = channels or ["ticker", "books5"]

        if self._native_manager:
            await self._native_manager.subscribe_symbols(symbols, channels)
        elif self._legacy_manager:
            await self._legacy_manager.subscribe(channels, symbols)

    def get_total_pnl(self) -> Dict[str, float]:
        """
        UPGRADE #3: Get real-time P&L
        """
        if self._native_manager:
            return self._native_manager.get_total_pnl()
        return {
            "unrealized_pnl": 0.0,
            "realized_pnl": 0.0,
            "total_pnl": 0.0,
            "session_pnl": 0.0,
            "session_pnl_percent": 0.0,
        }

    def get_positions(self) -> List[Dict]:
        """
        UPGRADE #2: Get real-time positions
        """
        if self._native_manager:
            return self._native_manager.get_positions_for_display()
        return []

    def get_balance(self) -> Dict[str, float]:
        """
        UPGRADE #4: Get real-time balance
        """
        if self._native_manager:
            return self._native_manager.get_balance_for_display()
        return {"available": 0.0, "frozen": 0.0, "equity": 0.0, "total": 0.0}

    def get_hourly_projection(self) -> Dict[str, float]:
        """Get hourly profit projection"""
        if self._native_manager:
            return self._native_manager.get_hourly_projection()
        return {"hourly_projection": 0.0, "daily_projection": 0.0}

    def get_ticker(self, symbol: str) -> Optional[Dict]:
        """Get ticker data for a symbol"""
        if self._native_manager:
            return self._native_manager.get_ticker(symbol)
        elif self._legacy_manager:
            data = self._legacy_manager.get_ws_data(symbol)
            return data.get("ticker") if data else None
        return None

    def get_orderbook(self, symbol: str) -> Optional[Dict]:
        """Get orderbook for a symbol"""
        if self._native_manager:
            return self._native_manager.get_orderbook(symbol)
        elif self._legacy_manager:
            data = self._legacy_manager.get_ws_data(symbol)
            return data.get("orderbook") if data else None
        return None

    def set_dashboard_callback(self, callback: Callable):
        """Set callback for dashboard updates"""
        self.on_dashboard_update = callback

        if self._native_manager:
            # Set callbacks on native manager
            self._native_manager.on_pnl_update = lambda pnl: self._on_pnl_update(pnl)
            self._native_manager.on_position_update = (
                lambda pos: self._on_position_update(pos)
            )
            self._native_manager.on_balance_update = (
                lambda bal: self._on_balance_update(bal)
            )

    async def _on_pnl_update(self, pnl_snapshot):
        """Handle P&L updates for dashboard"""
        if self.on_dashboard_update:
            pnl_data = self.get_total_pnl()
            await self.on_dashboard_update({"type": "pnl", "data": pnl_data})

    async def _on_position_update(self, positions):
        """Handle position updates for dashboard"""
        if self.on_dashboard_update:
            await self.on_dashboard_update(
                {"type": "positions", "data": self.get_positions()}
            )

    async def _on_balance_update(self, balances):
        """Handle balance updates for dashboard"""
        if self.on_dashboard_update:
            await self.on_dashboard_update(
                {"type": "balance", "data": self.get_balance()}
            )

    @property
    def connected(self) -> bool:
        """Check if connected"""
        if self._native_manager:
            return (
                self._native_manager.connected_public
                or self._native_manager.connected_private
            )
        elif self._legacy_manager:
            return self._legacy_manager.connected
        return False


# Factory function for easy creation
def create_enhanced_ws_manager(
    api_key: str = "",
    api_secret: str = "",
    passphrase: str = "",
    product_type: str = "USDT-FUTURES",
) -> EnhancedWebSocketManager:
    """Create an enhanced WebSocket manager with all upgrades"""
    return EnhancedWebSocketManager(
        api_key=api_key,
        api_secret=api_secret,
        passphrase=passphrase,
        product_type=product_type,
    )
