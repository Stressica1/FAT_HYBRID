#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
                 UNIFIED WEBSOCKET MANAGER
      Real-time WebSocket Handling from Both Platforms
═══════════════════════════════════════════════════════════════════════════════

This module provides unified WebSocket management for real-time data streaming,
combining features from both FATDOG and ultra_simple_trader platforms.
"""

import asyncio
import json
import logging
import time
from typing import Dict, List, Any, Optional, Callable, Set
import websockets
from dataclasses import dataclass
import threading

from .models import OrderBook

logger = logging.getLogger(__name__)


@dataclass
class WebSocketConfig:
    """WebSocket configuration."""

    url: str = "wss://ws.bitget.com/v2/ws/public"
    ping_interval: int = 20
    ping_timeout: int = 10
    close_timeout: int = 10
    max_reconnect_attempts: int = 5
    reconnect_delay: float = 1.0
    batch_size: int = 100  # Increased from 50 for speed
    subscription_delay: float = 0.01  # Reduced from 0.1 for speed
    batch_delay: float = 0.0  # Removed delay for maximum speed


class WebSocketManager:
    """
    Unified WebSocket manager for real-time data streaming.

    Handles:
    - Orderbook data streaming
    - Ticker data
    - Trade data
    - Automatic reconnection
    - Subscription management
    """

    def __init__(self, config: WebSocketConfig):
        self.config = config
        self.ws = None
        self.connected = False
        self.running = False

        # Channel aliasing to keep internal callers stable while using correct Bitget v2 names
        self._channel_aliases = {
            "orderbook": "books",
            "books": "books",
            "ticker": "ticker",
            "trade": "trade",
            "candle": "candle",
        }

        # Subscription management
        self.subscriptions: Dict[str, Set[str]] = {
            "orderbook": set(),
            "ticker": set(),
            "trade": set(),
            "candle": set(),
        }

        # Callback handlers
        self.handlers: Dict[str, List[Callable]] = {
            "orderbook": [],
            "ticker": [],
            "trade": [],
            "candle": [],
            "error": [],
            "connected": [],
            "disconnected": [],
        }

        # Data cache
        self.orderbook_cache: Dict[str, OrderBook] = {}
        self.ticker_cache: Dict[str, Dict] = {}

        # Reconnection tracking
        self.reconnect_count = 0
        self.last_ping = 0

        # Background tasks
        self.heartbeat_task = None
        self.reconnect_task = None

    async def connect(self) -> bool:
        """Connect to WebSocket."""
        try:
            logger.info(f"Connecting to WebSocket: {self.config.url}")

            # Create WebSocket connection
            self.ws = await websockets.connect(
                self.config.url,
                ping_interval=self.config.ping_interval,
                ping_timeout=self.config.ping_timeout,
                close_timeout=self.config.close_timeout,
            )

            self.connected = True
            self.reconnect_count = 0
            logger.info("WebSocket connected successfully")

            # Start heartbeat
            self.heartbeat_task = asyncio.create_task(self._heartbeat_loop())

            # Start message handler
            asyncio.create_task(self._message_handler())

            # Call connected handlers
            await self._call_handlers("connected")

            return True

        except Exception as e:
            logger.error(f"WebSocket connection failed: {e}")
            await self._call_handlers("error", {"error": str(e)})
            return False

    async def disconnect(self) -> None:
        """Disconnect from WebSocket."""
        self.running = False
        self.connected = False

        if self.ws:
            await self.ws.close()
            self.ws = None

        # Cancel background tasks
        if self.heartbeat_task:
            self.heartbeat_task.cancel()
            try:
                await self.heartbeat_task
            except asyncio.CancelledError:
                pass

        logger.info("WebSocket disconnected")
        await self._call_handlers("disconnected")

    async def subscribe(
        self, channel: str, symbols: List[str], inst_type: str = "USDT-FUTURES"
    ) -> bool:
        """
        Subscribe to a channel for multiple symbols.

        Args:
            channel: Channel name (orderbook, ticker, trade, candle)
            symbols: List of symbols to subscribe to
            inst_type: Instrument type (USDT-FUTURES, etc.)

        Returns:
            True if subscription was successful
        """
        if not self.connected:
            logger.error("Cannot subscribe: WebSocket not connected")
            return False

        try:
            resolved_channel = self._channel_aliases.get(channel, channel)

            # Normalize instId for WS (Bitget v2 public WS expects e.g. BTCUSDT not BTCUSDT_UMCBL)
            norm_symbols = [
                s.replace("_UMCBL", "").replace("_CMCBL", "").replace("_DMCBL", "")
                for s in symbols
            ]

            # Batch symbols
            success_count = 0
            for i in range(0, len(norm_symbols), self.config.batch_size):
                batch = norm_symbols[i : i + self.config.batch_size]

                # Create subscription message
                subscribe_msg = {
                    "op": "subscribe",
                    "args": [
                        {
                            "instType": inst_type,
                            "channel": resolved_channel,
                            "instId": symbol,
                        }
                        for symbol in batch
                    ],
                }

                # Send subscription
                await self.ws.send(json.dumps(subscribe_msg))

                # Update subscription tracking
                # Track under the external channel name to keep existing callers stable
                if channel in self.subscriptions:
                    self.subscriptions[channel].update(batch)

                success_count += len(batch)

                # Delay between batches
                if i + self.config.batch_size < len(norm_symbols):
                    await asyncio.sleep(self.config.batch_delay)

                # Small delay between subscriptions
                await asyncio.sleep(self.config.subscription_delay)

            logger.info(f"Subscribed to {success_count} symbols on {resolved_channel}")
            return True

        except Exception as e:
            logger.error(f"Subscription failed: {e}")
            return False

    async def unsubscribe(
        self, channel: str, symbols: List[str], inst_type: str = "USDT-FUTURES"
    ) -> bool:
        """Unsubscribe from symbols on a channel."""
        if not self.connected:
            return False

        try:
            unsubscribe_msg = {
                "op": "unsubscribe",
                "args": [
                    {"instType": inst_type, "channel": channel, "instId": symbol}
                    for symbol in symbols
                ],
            }

            await self.ws.send(json.dumps(unsubscribe_msg))

            # Update tracking
            self.subscriptions[channel].difference_update(symbols)

            logger.info(f"Unsubscribed from {len(symbols)} symbols on {channel}")
            return True

        except Exception as e:
            logger.error(f"Unsubscribe failed: {e}")
            return False

    def add_handler(self, channel: str, callback: Callable) -> None:
        """Add a message handler for a channel."""
        if channel in self.handlers:
            self.handlers[channel].append(callback)

    def remove_handler(self, channel: str, callback: Callable) -> None:
        """Remove a message handler."""
        if channel in self.handlers and callback in self.handlers[channel]:
            self.handlers[channel].remove(callback)

    async def _message_handler(self) -> None:
        """Handle incoming WebSocket messages."""
        try:
            while self.connected and self.ws:
                try:
                    message = await asyncio.wait_for(
                        self.ws.recv(), timeout=self.config.ping_interval
                    )

                    # Parse message
                    data = json.loads(message)
                    await self._process_message(data)

                except asyncio.TimeoutError:
                    # Ping timeout
                    continue
                except websockets.exceptions.ConnectionClosed:
                    break
                except Exception as e:
                    logger.error(f"Message handler error: {e}")
                    await asyncio.sleep(1)

        except Exception as e:
            logger.error(f"Message handler crashed: {e}")

        # Connection lost, attempt reconnection
        if self.running:
            asyncio.create_task(self._reconnect())

    async def _process_message(self, data: Dict[str, Any]) -> None:
        """Process incoming WebSocket message."""
        try:
            # Handle different message types
            if "event" in data:
                # System message (connected, disconnected, etc.)
                if data["event"] == "subscribe":
                    logger.debug(f"Subscription confirmed: {data}")
                elif data["event"] == "error":
                    logger.error(f"WebSocket error: {data}")
                    await self._call_handlers("error", data)
                return

            if "arg" in data and "data" in data:
                # Data message
                channel = data["arg"]["channel"]
                symbol = data["arg"]["instId"]
                message_data = data["data"]

                # Process based on channel
                # Some feeds will send v2 native channel names (e.g. books)
                if channel in ("orderbook", "books"):
                    await self._process_orderbook(symbol, message_data)
                elif channel == "ticker":
                    await self._process_ticker(symbol, message_data)
                elif channel == "trade":
                    await self._process_trade(symbol, message_data)
                elif channel.startswith("candle"):
                    await self._process_candle(symbol, channel, message_data)

        except Exception as e:
            logger.error(f"Message processing error: {e}")

    async def _process_orderbook(self, symbol: str, data: List) -> None:
        """Process orderbook data."""
        try:
            if not data:
                return

            # Parse orderbook snapshot
            snapshot = data[0]
            bids = [[float(bid[0]), float(bid[1])] for bid in snapshot.get("bids", [])]
            asks = [[float(ask[0]), float(ask[1])] for ask in snapshot.get("asks", [])]

            # Create OrderBook object
            orderbook = OrderBook(
                symbol=symbol,
                bids=bids,
                asks=asks,
                timestamp=float(snapshot.get("ts", time.time() * 1000)) / 1000,
            )

            # Update cache
            self.orderbook_cache[symbol] = orderbook

            # Call handlers
            await self._call_handlers(
                "orderbook", {"symbol": symbol, "orderbook": orderbook}
            )

        except Exception as e:
            logger.error(f"Orderbook processing error: {e}")

    async def _process_ticker(self, symbol: str, data: List) -> None:
        """Process ticker data."""
        try:
            if not data:
                return

            ticker = data[0]
            ticker_data = {
                "symbol": symbol,
                "price": float(ticker.get("lastPr", 0)),
                "volume_24h": float(ticker.get("baseVolume24h", 0)),
                "change_24h": float(ticker.get("changeUtc", 0)),
                "high_24h": float(ticker.get("high24h", 0)),
                "low_24h": float(ticker.get("low24h", 0)),
                "open_interest": float(ticker.get("openInt", 0)),
                "funding_rate": float(ticker.get("fundingRate", 0)),
                "timestamp": float(ticker.get("ts", time.time() * 1000)) / 1000,
            }

            # Update cache
            self.ticker_cache[symbol] = ticker_data

            # Call handlers
            await self._call_handlers("ticker", ticker_data)

        except Exception as e:
            logger.error(f"Ticker processing error: {e}")

    async def _process_trade(self, symbol: str, data: List) -> None:
        """Process trade data."""
        try:
            if not data:
                return

            trades = []
            for trade in data:
                trade_data = {
                    "symbol": symbol,
                    "price": float(trade.get("price", 0)),
                    "amount": float(trade.get("size", 0)),
                    "side": trade.get("side", ""),
                    "timestamp": float(trade.get("ts", time.time() * 1000)) / 1000,
                }
                trades.append(trade_data)

            # Call handlers
            await self._call_handlers("trade", {"symbol": symbol, "trades": trades})

        except Exception as e:
            logger.error(f"Trade processing error: {e}")

    async def _process_candle(self, symbol: str, channel: str, data: List) -> None:
        """Process candlestick data."""
        try:
            if not data:
                return

            # Parse interval from channel (e.g., candle1m -> 1m)
            interval = channel.replace("candle", "")

            candles = []
            for candle in data:
                candle_data = {
                    "symbol": symbol,
                    "interval": interval,
                    "open": float(candle[1]),
                    "high": float(candle[2]),
                    "low": float(candle[3]),
                    "close": float(candle[4]),
                    "volume": float(candle[5]),
                    "timestamp": float(candle[0]) / 1000,
                }
                candles.append(candle_data)

            # Call handlers
            await self._call_handlers(
                "candle", {"symbol": symbol, "interval": interval, "candles": candles}
            )

        except Exception as e:
            logger.error(f"Candle processing error: {e}")

    async def _heartbeat_loop(self) -> None:
        """Send periodic ping to keep connection alive."""
        while self.connected:
            try:
                await asyncio.sleep(self.config.ping_interval)
                if self.ws and self.connected:
                    await self.ws.ping()
                    self.last_ping = time.time()
            except Exception as e:
                logger.error(f"Heartbeat error: {e}")
                break

    async def _reconnect(self) -> None:
        """Attempt to reconnect to WebSocket."""
        if self.reconnect_count >= self.config.max_reconnect_attempts:
            logger.error("Max reconnection attempts reached")
            return

        self.reconnect_count += 1
        delay = self.config.reconnect_delay * (
            2 ** (self.reconnect_count - 1)
        )  # Exponential backoff

        logger.info(f"Reconnecting in {delay}s (attempt {self.reconnect_count})")
        await asyncio.sleep(delay)

        # Attempt reconnection
        if await self.connect():
            # Resubscribe to all channels
            for channel, symbols in self.subscriptions.items():
                if symbols:
                    await self.subscribe(channel, list(symbols))

    async def _call_handlers(self, channel: str, data: Any = None) -> None:
        """Call all handlers for a channel."""
        for handler in self.handlers.get(channel, []):
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler(data)
                else:
                    handler(data)
            except Exception as e:
                logger.error(f"Handler error: {e}")

    def get_orderbook(self, symbol: str) -> Optional[OrderBook]:
        """Get cached orderbook for a symbol."""
        return self.orderbook_cache.get(symbol)

    def get_ticker(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Get cached ticker for a symbol."""
        return self.ticker_cache.get(symbol)


# Factory function
async def initialize_websocket_manager(
    api_key: str,
    secret_key: str,
    passphrase: str,
    config: Optional[WebSocketConfig] = None,
) -> WebSocketManager:
    """
    Initialize WebSocket manager with authentication.

    Returns:
        Configured WebSocketManager instance
    """
    if config is None:
        config = WebSocketConfig()

    manager = WebSocketManager(config)
    manager.running = True

    return manager


# Export main classes
__all__ = ["WebSocketManager", "WebSocketConfig", "initialize_websocket_manager"]
