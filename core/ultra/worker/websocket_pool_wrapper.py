#!/usr/bin/env python3
"""
WebSocket Pool Integration Wrapper
================================

Wrapper to integrate the enhanced WebSocket pool with the existing BitgetTradeExecutor
while maintaining backward compatibility.
"""

import asyncio
import logging
from typing import Dict, List, Optional, Any, Callable
from src.ultra.worker.websocket_pool_enhanced import EnhancedWebSocketPool

logger = logging.getLogger(__name__)


class WebSocketPoolWrapper:
    """
    Wrapper to integrate EnhancedWebSocketPool with existing BitgetTradeExecutor
    Maintains the same interface while using the enhanced pool internally.
    """

    def __init__(self, api_key: str, secret_key: str, passphrase: str):
        """Initialize wrapper with credentials"""
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase

        # Create enhanced pool with optimized settings
        self.pool = EnhancedWebSocketPool(
            max_connections=5,
            max_subscriptions_per_connection=100,
            heartbeat_interval=30.0,
            inactivity_timeout=120.0,
            max_message_rate=10,
            burst_capacity=20,
            enable_compression=True,
            batch_size=10,
            batch_timeout=0.1,
        )

        # Map callbacks to pool handlers
        self.on_balance_update = None
        self.on_position_update = None
        self.on_order_update = None
        self.on_trade_update = None

        # Connection state for compatibility
        self.running = False
        self.private_ws = None
        self.public_ws = None

        logger.info("🔌 WebSocket Pool Wrapper initialized")

    async def connect_private(self) -> bool:
        """Connect private WebSocket using enhanced pool"""
        try:
            # Prepare auth headers for the pool
            import time
            import hmac
            import hashlib
            import base64

            timestamp = str(int(time.time() * 1000))
            message = timestamp + "GET" + "/user/verify"
            secret = self.secret_key.encode("utf-8")
            message_bytes = message.encode("utf-8")
            signature = hmac.new(secret, message_bytes, hashlib.sha256).digest()
            sign = base64.b64encode(signature).decode("utf-8")

            auth_headers = {
                "ACCESS-KEY": self.api_key,
                "ACCESS-SIGN": sign,
                "ACCESS-TIMESTAMP": timestamp,
                "ACCESS-PASSPHRASE": self.passphrase,
                "secret": self.secret_key,  # For pool's internal use
            }

            # Start the pool with authentication
            await self.pool.start(auth_headers)

            # Register handlers for private channels
            await self._register_private_handlers()

            self.running = True
            logger.info("✅ Private WebSocket connected via enhanced pool")
            return True

        except Exception as e:
            logger.error(f"❌ Private WebSocket connection failed: {e}")
            return False

    async def connect_public(self) -> bool:
        """Connect public WebSocket using enhanced pool"""
        try:
            # If pool not started, start it without auth
            if not self.pool.running:
                await self.pool.start()

            self.running = True
            logger.info("✅ Public WebSocket connected via enhanced pool")
            return True

        except Exception as e:
            logger.error(f"❌ Public WebSocket connection failed: {e}")
            return False

    async def _register_private_handlers(self):
        """Register handlers for private channel messages"""

        # Account balance updates
        async def handle_balance(data):
            if self.on_balance_update:
                await self.on_balance_update(data)

        # Position updates
        async def handle_positions(data):
            if self.on_position_update:
                await self.on_position_update(data)

        # Order updates
        async def handle_orders(data):
            if self.on_order_update:
                await self.on_order_update(data)

        # Trade updates
        async def handle_trades(data):
            if self.on_trade_update:
                await self.on_trade_update(data)

        # Subscribe to private channels
        await self.pool.subscribe(
            channels=["account", "positions", "orders", "trades"],
            symbols=[""],  # Private channels don't need symbols
            handler=None,  # Handlers registered directly
        )

        # Register handlers directly in the pool
        self.pool.message_handlers["account"] = handle_balance
        self.pool.message_handlers["positions"] = handle_positions
        self.pool.message_handlers["orders"] = handle_orders
        self.pool.message_handlers["trades"] = handle_trades

    async def subscribe_private(self, channels: List[str]) -> bool:
        """Subscribe to private channels"""
        try:
            # Map old channel names to new format if needed
            mapped_channels = []
            for channel in channels:
                if "account" in channel.lower():
                    mapped_channels.append("account")
                elif "position" in channel.lower():
                    mapped_channels.append("positions")
                elif "order" in channel.lower():
                    mapped_channels.append("orders")
                elif "trade" in channel.lower():
                    mapped_channels.append("trades")
                else:
                    mapped_channels.append(channel)

            await self.pool.subscribe(mapped_channels, [""])
            logger.info(f"✅ Subscribed to private channels: {mapped_channels}")
            return True

        except Exception as e:
            logger.error(f"❌ Private subscription failed: {e}")
            return False

    async def subscribe_public(self, channels: List[str]) -> bool:
        """Subscribe to public channels"""
        try:
            # Extract symbols from channels if needed
            # Format: "tickersBTCUSDT" -> channel="tickers", symbol="BTCUSDT"
            processed_channels = []
            processed_symbols = []

            for channel in channels:
                if any(market in channel for market in ["BTCUSDT", "ETHUSDT", "USDT"]):
                    # Extract symbol from channel name
                    for symbol in [
                        "BTCUSDT",
                        "ETHUSDT",
                        "SOLUSDT",
                        "ADAUSDT",
                        "DOGEUSDT",
                    ]:
                        if symbol in channel:
                            base_channel = channel.replace(symbol, "")
                            processed_channels.append(base_channel)
                            processed_symbols.append(symbol)
                            break
                else:
                    # Channel without symbol
                    processed_channels.append(channel)
                    processed_symbols.append("")

            await self.pool.subscribe(processed_channels, processed_symbols)
            logger.info(f"✅ Subscribed to public channels: {channels}")
            return True

        except Exception as e:
            logger.error(f"❌ Public subscription failed: {e}")
            return False

    async def start_listening(self):
        """Start listening for messages (handled by pool automatically)"""
        if not self.running:
            logger.warning(
                "⚠️ WebSocket not connected - call connect_private/connect_public first"
            )
            return

        logger.info("📡 Enhanced WebSocket pool listening started")

        # The pool handles listening in background tasks
        # Just keep the task alive
        while self.running:
            await asyncio.sleep(1)

    async def close(self):
        """Close WebSocket connections"""
        self.running = False
        await self.pool.stop()
        logger.info("🔌 Enhanced WebSocket pool closed")

    def get_metrics(self) -> Dict[str, Any]:
        """Get connection metrics from the pool"""
        return self.pool.get_metrics()


# Factory function to create enhanced WebSocket client
def create_enhanced_websocket_client(api_key: str, secret_key: str, passphrase: str):
    """
    Factory function to create enhanced WebSocket client
    Compatible with existing BitgetTradeExecutor interface
    """
    return WebSocketPoolWrapper(api_key, secret_key, passphrase)
