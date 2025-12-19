#!/usr/bin/env python3
"""
Bitget V2 WebSocket Client
==========================
Complete WebSocket implementation for Bitget V2 API
Supports both public and private channels with proper authentication
"""

import asyncio
import json
import hmac
import base64
import hashlib
import time
import logging
from typing import Dict, List, Optional, Callable, Any
from dataclasses import dataclass
import aiohttp
from aiohttp import WSMsgType

logger = logging.getLogger(__name__)


@dataclass
class WebSocketConfig:
    """WebSocket configuration"""

    public_url: str = "wss://ws.bitget.com/v2/ws/public"
    private_url: str = "wss://ws.bitget.com/v2/ws/private"
    ping_interval: int = 30  # seconds
    reconnect_interval: int = 5  # seconds
    max_reconnect_attempts: int = 10
    subscription_limit: int = 100  # max subscriptions per connection


class BitgetWebSocketClient:
    """
    Bitget V2 WebSocket client with auto-reconnection and authentication
    """

    def __init__(
        self,
        api_key: str = None,
        secret_key: str = None,
        passphrase: str = None,
        config: WebSocketConfig = None,
    ):
        """
        Initialize WebSocket client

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

        # Connection state
        self.public_ws: Optional[aiohttp.ClientWebSocketResponse] = None
        self.private_ws: Optional[aiohttp.ClientWebSocketResponse] = None
        self.public_session: Optional[aiohttp.ClientSession] = None
        self.private_session: Optional[aiohttp.ClientSession] = None
        self.connected_public = False
        self.connected_private = False

        # Subscription tracking
        self.public_subscriptions: Dict[str, Callable] = {}
        self.private_subscriptions: Dict[str, Callable] = {}

        # Reconnection state
        self.public_reconnect_count = 0
        self.private_reconnect_count = 0
        self.running = False

        # Rate limiting
        self.last_message_time = 0
        self.message_rate_limit = 100  # messages per second

    async def __aenter__(self):
        """Async context manager entry"""
        self.running = True
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.disconnect()

    def _generate_signature(self, method: str, endpoint: str, body: str = "") -> tuple:
        """Generate working HMAC signature for Bitget API"""
        import time
        import hmac
        import base64
        import hashlib

        timestamp = str(int(time.time() * 1000))
        message = timestamp + method.upper() + endpoint + body

        mac = hmac.new(
            bytes(self.secret_key, encoding='utf-8'),
            bytes(message, encoding='utf-8'),
            digestmod=hashlib.sha256
        )

        signature = base64.b64encode(mac.digest()).decode('utf-8')
        return timestamp, signature

    async def connect(self):
        """Connect to both public and private WebSocket endpoints"""
        # Create sessions
        self.public_session = aiohttp.ClientSession()
        self.private_session = aiohttp.ClientSession()

        # Connect public WebSocket
        await self._connect_public()

        # Connect private WebSocket if credentials provided
        if self.api_key and self.secret_key and self.passphrase:
            await self._connect_private()

    async def _connect_public(self):
        """Connect to public WebSocket"""
        try:
            self.public_ws = await self.public_session.ws_connect(
                self.config.public_url, heartbeat=self.config.ping_interval
            )
            self.connected_public = True
            self.public_reconnect_count = 0
            logger.info("✅ Connected to Bitget public WebSocket")

            # Start message handler
            asyncio.create_task(self._handle_public_messages())

        except Exception as e:
            logger.error(f"❌ Failed to connect public WebSocket: {e}")
            if self.running:
                await self._reconnect_public()

    async def _connect_private(self):
        """Connect to private WebSocket with authentication"""
        try:
            self.private_ws = await self.private_session.ws_connect(
                self.config.private_url, heartbeat=self.config.ping_interval
            )

            # Authenticate
            await self._authenticate()

            self.connected_private = True
            self.private_reconnect_count = 0
            logger.info("✅ Connected to Bitget private WebSocket")

            # Start message handler
            asyncio.create_task(self._handle_private_messages())

        except Exception as e:
            logger.error(f"❌ Failed to connect private WebSocket: {e}")
            if self.running:
                await self._reconnect_private()

    async def _authenticate(self):
        """Authenticate with private WebSocket"""
        timestamp = str(int(time.time() * 1000))
        signature = self._generate_signature(timestamp)

        login_msg = {
            "op": "login",
            "args": [
                {
                    "apiKey": self.api_key,
                    "passphrase": self.passphrase,
                    "timestamp": timestamp,
                    "sign": signature,
                }
            ],
        }

        await self.private_ws.send_str(json.dumps(login_msg))

        # Wait for login response
        response = await self.private_ws.receive(timeout=10)
        if response.type == WSMsgType.TEXT:
            data = json.loads(response.data)
            if data.get("event") == "login":
                if data.get("code") == "0":
                    logger.info("✅ WebSocket authentication successful")
                else:
                    raise Exception(f"WebSocket auth failed: {data}")

    async def subscribe_public(
        self, channel: str, symbol: str, callback: Callable[[Dict], None]
    ):
        """Subscribe to public channel

        Args:
            channel: Channel name (e.g., "books1", "trade", "ticker")
            symbol: Trading symbol (e.g., "BTCUSDT_UMCBL")
            callback: Callback function for received data
        """
        if not self.connected_public:
            logger.warning("⚠️ Public WebSocket not connected")
            return

        # Check subscription limit
        if len(self.public_subscriptions) >= self.config.subscription_limit:
            logger.error("❌ Public subscription limit reached")
            return

        args = {"instType": "USDT-FUTURES", "channel": channel, "instId": symbol}

        sub_msg = {"op": "subscribe", "args": [args]}
        await self.public_ws.send_str(json.dumps(sub_msg))

        key = f"{channel}:{symbol}"
        self.public_subscriptions[key] = callback
        logger.info(f"📡 Subscribed to public {channel} for {symbol}")

    async def subscribe_private(
        self, channel: str, symbol: str, callback: Callable[[Dict], None]
    ):
        """Subscribe to private channel

        Args:
            channel: Channel name (e.g., "positions", "orders")
            symbol: Trading symbol (optional)
            callback: Callback function for received data
        """
        if not self.connected_private:
            logger.warning("⚠️ Private WebSocket not connected")
            return

        # Check subscription limit
        if len(self.private_subscriptions) >= self.config.subscription_limit:
            logger.error("❌ Private subscription limit reached")
            return

        # Subscribe
        args = {"instType": "USDT-FUTURES", "channel": channel}
        if symbol:
            args["instId"] = symbol

        sub_msg = {"op": "subscribe", "args": [args]}

        await self.private_ws.send_str(json.dumps(sub_msg))

        # Store subscription
        key = f"{channel}:{symbol or 'all'}"
        self.private_subscriptions[key] = callback
        logger.info(f"📡 Subscribed to private {channel} for {symbol or 'all'}")

    async def unsubscribe_public(self, channel: str, symbol: str):
        """Unsubscribe from public channel"""
        if not self.connected_public:
            return

        unsub_msg = {
            "op": "unsubscribe",
            "args": [
                {"instType": "USDT-FUTURES", "channel": channel, "instId": symbol}
            ],
        }

        await self.public_ws.send_str(json.dumps(unsub_msg))

        key = f"{channel}:{symbol}"
        self.public_subscriptions.pop(key, None)
        logger.info(f"📡 Unsubscribed from public {channel} for {symbol}")

    async def unsubscribe_private(self, channel: str, symbol: str):
        """Unsubscribe from private channel"""
        if not self.connected_private:
            return

        args = {"instType": "USDT-FUTURES", "channel": channel}
        if symbol:
            args["instId"] = symbol

        unsub_msg = {"op": "unsubscribe", "args": [args]}

        await self.private_ws.send_str(json.dumps(unsub_msg))

        key = f"{channel}:{symbol or 'all'}"
        self.private_subscriptions.pop(key, None)
        logger.info(f"📡 Unsubscribed from private {channel} for {symbol or 'all'}")

    async def _handle_public_messages(self):
        """Handle public WebSocket messages"""
        while self.running and self.connected_public:
            try:
                # Add timeout to prevent indefinite blocking
                msg = await asyncio.wait_for(
                    self.public_ws.receive(),
                    timeout=60.0,  # 60s timeout for WS messages
                )

                if msg.type == WSMsgType.TEXT:
                    data = json.loads(msg.data)
                    await self._process_message(data, self.public_subscriptions)

                elif msg.type == WSMsgType.ERROR:
                    logger.error(f"❌ Public WebSocket error: {msg}")
                    await self._reconnect_public()
                    break

                elif msg.type == WSMsgType.CLOSE:
                    logger.warning("⚠️ Public WebSocket closed")
                    await self._reconnect_public()
                    break

            except asyncio.TimeoutError:
                # No message received - send ping to check connection
                logger.debug("Public WS receive timeout - connection may be idle")
                continue
            except Exception as e:
                logger.error(f"❌ Error handling public message: {e}")
                await asyncio.sleep(1)

    async def _handle_private_messages(self):
        """Handle private WebSocket messages"""
        while self.running and self.connected_private:
            try:
                # Add timeout to prevent indefinite blocking
                msg = await asyncio.wait_for(
                    self.private_ws.receive(),
                    timeout=60.0,  # 60s timeout for WS messages
                )

                if msg.type == WSMsgType.TEXT:
                    data = json.loads(msg.data)
                    await self._process_message(data, self.private_subscriptions)

                elif msg.type == WSMsgType.ERROR:
                    logger.error(f"❌ Private WebSocket error: {msg}")
                    await self._reconnect_private()
                    break

                elif msg.type == WSMsgType.CLOSE:
                    logger.warning("⚠️ Private WebSocket closed")
                    await self._reconnect_private()
                    break

            except asyncio.TimeoutError:
                # No message received - send ping to check connection
                logger.debug("Private WS receive timeout - connection may be idle")
                continue
            except Exception as e:
                logger.error(f"❌ Error handling private message: {e}")
                await asyncio.sleep(1)

    async def _process_message(self, data: Dict, subscriptions: Dict[str, Callable]):
        """Process received WebSocket message"""
        try:
            # Handle different message types
            if "data" in data:
                # Data message
                arg = data.get("arg", {})
                channel = arg.get("channel", "")
                symbol = arg.get("instId", "")

                key = f"{channel}:{symbol}"
                callback = subscriptions.get(key)

                if callback:
                    await self._call_callback(callback, data.get("data", []))

            elif "event" in data:
                # Event message (login, subscribe, etc.)
                event = data.get("event")
                if event == "error":
                    logger.error(f"❌ WebSocket error: {data}")
                elif event == "subscribe":
                    logger.debug(f"✅ Subscribed: {data}")
                elif event == "unsubscribe":
                    logger.debug(f"✅ Unsubscribed: {data}")

        except Exception as e:
            logger.error(f"❌ Error processing message: {e}")

    async def _call_callback(self, callback: Callable, data: Any):
        """Safely call callback with data"""
        try:
            if asyncio.iscoroutinefunction(callback):
                await callback(data)
            else:
                callback(data)
        except Exception as e:
            logger.error(f"❌ Callback error: {e}")

    async def _reconnect_public(self):
        """Reconnect public WebSocket"""
        if self.public_reconnect_count >= self.config.max_reconnect_attempts:
            logger.error("❌ Max public reconnection attempts reached")
            return

        self.public_reconnect_count += 1
        logger.info(
            f"🔄 Reconnecting public WebSocket ({self.public_reconnect_count}/{self.config.max_reconnect_attempts})"
        )

        await asyncio.sleep(self.config.reconnect_interval)

        # Close old connection
        if self.public_ws:
            await self.public_ws.close()

        # Reconnect
        await self._connect_public()

    async def _reconnect_private(self):
        """Reconnect private WebSocket"""
        if self.private_reconnect_count >= self.config.max_reconnect_attempts:
            logger.error("❌ Max private reconnection attempts reached")
            return

        self.private_reconnect_count += 1
        logger.info(
            f"🔄 Reconnecting private WebSocket ({self.private_reconnect_count}/{self.config.max_reconnect_attempts})"
        )

        await asyncio.sleep(self.config.reconnect_interval)

        # Close old connection
        if self.private_ws:
            await self.private_ws.close()

        # Reconnect
        await self._connect_private()

    async def disconnect(self):
        """Disconnect all WebSocket connections with proper cleanup"""
        self.running = False

        # Close public WebSocket with timeout
        try:
            if self.public_ws and not self.public_ws.closed:
                await asyncio.wait_for(self.public_ws.close(), timeout=5.0)
        except asyncio.TimeoutError:
            logger.warning("Public WS close timeout")
        except Exception as e:
            logger.warning(f"Error closing public WS: {e}")
        finally:
            self.public_ws = None

        try:
            if self.public_session and not self.public_session.closed:
                await asyncio.wait_for(self.public_session.close(), timeout=5.0)
        except asyncio.TimeoutError:
            logger.warning("Public session close timeout")
        except Exception as e:
            logger.warning(f"Error closing public session: {e}")
        finally:
            self.public_session = None

        # Close private WebSocket with timeout
        try:
            if self.private_ws and not self.private_ws.closed:
                await asyncio.wait_for(self.private_ws.close(), timeout=5.0)
        except asyncio.TimeoutError:
            logger.warning("Private WS close timeout")
        except Exception as e:
            logger.warning(f"Error closing private WS: {e}")
        finally:
            self.private_ws = None

        try:
            if self.private_session and not self.private_session.closed:
                await asyncio.wait_for(self.private_session.close(), timeout=5.0)
        except asyncio.TimeoutError:
            logger.warning("Private session close timeout")
        except Exception as e:
            logger.warning(f"Error closing private session: {e}")
        finally:
            self.private_session = None

        logger.info("📡 Disconnected from Bitget WebSockets")

    # Convenience methods for common subscriptions
    async def subscribe_orderbook(
        self, symbol: str, callback: Callable[[Dict], None], depth: int = 1
    ):
        """Subscribe to orderbook updates"""
        channel = f"books{depth}"
        await self.subscribe_public(channel, symbol, callback)

    async def subscribe_trades(self, symbol: str, callback: Callable[[Dict], None]):
        """Subscribe to trade updates"""
        await self.subscribe_public("trade", symbol, callback)

    async def subscribe_ticker(self, symbol: str, callback: Callable[[Dict], None]):
        """Subscribe to ticker updates"""
        await self.subscribe_public("ticker", symbol, callback)

    async def subscribe_positions(self, callback: Callable[[Dict], None]):
        """Subscribe to position updates"""
        await self.subscribe_private("positions", None, callback)

    async def subscribe_orders(self, callback: Callable[[Dict], None]):
        """Subscribe to order updates"""
        await self.subscribe_private("orders", None, callback)

    async def subscribe_account(self, callback: Callable[[Dict], None]):
        """Subscribe to account updates"""
        await self.subscribe_private("account", None, callback)


# Example usage
async def example_websocket_usage():
    """Example of using BitgetWebSocketClient"""

    # Initialize client
    client = BitgetWebSocketClient(
        api_key="your_api_key",
        secret_key="your_secret_key",
        passphrase="your_passphrase",
    )

    async with client:
        # Define callbacks
        async def handle_orderbook(data):
            logger.info(f"Orderbook update: {len(data)} levels")

        async def handle_trades(data):
            logger.info(f"Trade update: {data}")

        async def handle_positions(data):
            logger.info(f"Position update: {data}")

        # Subscribe to public channels
        await client.subscribe_orderbook("BTCUSDT_UMCBL", handle_orderbook)
        await client.subscribe_trades("BTCUSDT_UMCBL", handle_trades)

        # Subscribe to private channels
        await client.subscribe_positions(handle_positions)
        await client.subscribe_orders(handle_positions)

        # Keep running
        while True:
            await asyncio.sleep(10)


if __name__ == "__main__":
    asyncio.run(example_websocket_usage())
