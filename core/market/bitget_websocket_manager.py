#!/usr/bin/env python3
"""
Bitget WebSocket Manager - Public & Private Channels
Professional implementation with proper authentication
"""

import asyncio
import json
import time
import hmac
import hashlib
import base64
from typing import Dict, List, Optional, Callable, Any
import logging
import websockets
from datetime import datetime
import aiohttp

logger = logging.getLogger(__name__)

class BitgetWebSocketManager:
    """
    Manages both public and private WebSocket connections
    """

    def __init__(self, api_key: str = None, secret_key: str = None, passphrase: str = None):
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase

        # Connection endpoints
        self.public_url = "wss://ws.bitget.com/v2/ws/public"
        self.private_url = "wss://ws.bitget.com/v2/ws/private"

        # Connections
        self.public_conn = None
        self.private_conn = None

        # Callbacks
        self.public_callbacks: Dict[str, List[Callable]] = {}
        self.private_callbacks: Dict[str, List[Callable]] = {}

        # Connection state
        self.public_connected = False
        self.private_connected = False

        # Message handlers
        self.public_handler_task = None
        self.private_handler_task = None

    async def connect_public(self):
        """Connect to public WebSocket"""
        if self.public_connected:
            return

        try:
            logger.info("🔌 Connecting to public WebSocket...")
            self.public_conn = await websockets.connect(
                self.public_url,
                ping_interval=20,
                ping_timeout=10,
                close_timeout=10
            )

            # Start message handler
            self.public_handler_task = asyncio.create_task(self._handle_public_messages())
            self.public_connected = True

            logger.info("✅ Public WebSocket connected")

        except Exception as e:
            logger.error(f"❌ Failed to connect public WebSocket: {e}")
            raise

    async def connect_private(self):
        """Connect to private WebSocket with authentication"""
        if self.private_connected:
            return

        if not all([self.api_key, self.secret_key, self.passphrase]):
            raise ValueError("API credentials required for private connection")

        try:
            logger.info("🔐 Connecting to private WebSocket...")
            self.private_conn = await websockets.connect(
                self.private_url,
                ping_interval=20,
                ping_timeout=10,
                close_timeout=10
            )

            # Authenticate
            await self._authenticate()

            # Start message handler
            self.private_handler_task = asyncio.create_task(self._handle_private_messages())
            self.private_connected = True

            logger.info("✅ Private WebSocket connected and authenticated")

        except Exception as e:
            logger.error(f"❌ Failed to connect private WebSocket: {e}")
            raise

    async def _authenticate(self):
        """Authenticate private connection"""
        timestamp = str(int(time.time() * 1000))
        message = timestamp + "GET" + "/user/verify"

        # Create signature
        signature = hmac.new(
            self.secret_key.encode('utf-8'),
            message.encode('utf-8'),
            hashlib.sha256
        ).digest()

        signature_b64 = base64.b64encode(signature).decode('utf-8')

        # Auth message
        auth_msg = {
            "op": "login",
            "args": [{
                "apiKey": self.api_key,
                "passphrase": self.passphrase,
                "timestamp": timestamp,
                "sign": signature_b64
            }]
        }

        await self.private_conn.send(json.dumps(auth_msg))

        # Wait for auth response
        response = await asyncio.wait_for(self.private_conn.recv(), timeout=10)
        data = json.loads(response)

        if data.get("event") != "login":
            raise Exception(f"Authentication failed: {data}")

        logger.info("✅ Private WebSocket authenticated")

    async def subscribe_public(self, channel: str, instId: str, callback: Callable = None):
        """Subscribe to public channel"""
        if not self.public_connected:
            await self.connect_public()

        # Add callback
        if callback:
            key = f"{channel}:{instId}"
            if key not in self.public_callbacks:
                self.public_callbacks[key] = []
            self.public_callbacks[key].append(callback)

        # Subscribe
        subscribe_msg = {
            "op": "subscribe",
            "args": [{
                "instType": "USDT-FUTURES",
                "channel": channel,
                "instId": instId
            }]
        }

        await self.public_conn.send(json.dumps(subscribe_msg))
        logger.info(f"📊 Subscribed to public {channel} for {instId}")

    async def subscribe_private(self, channel: str, callback: Callable = None, **kwargs):
        """Subscribe to private channel"""
        if not self.private_connected:
            await self.connect_private()

        # Add callback
        if callback:
            if channel not in self.private_callbacks:
                self.private_callbacks[channel] = []
            self.private_callbacks[channel].append(callback)

        # Subscribe
        subscribe_msg = {
            "op": "subscribe",
            "args": [{
                "channel": channel,
                **kwargs
            }]
        }

        await self.private_conn.send(json.dumps(subscribe_msg))
        logger.info(f"📈 Subscribed to private {channel}")

    async def _handle_public_messages(self):
        """Handle public WebSocket messages"""
        while self.public_connected:
            try:
                message = await asyncio.wait_for(self.public_conn.recv(), timeout=30)
                data = json.loads(message)

                # Route to callbacks
                if "data" in data:
                    arg = data.get("arg", {})
                    key = f"{arg.get('channel')}:{arg.get('instId')}"

                    # Global callbacks
                    for callback in self.public_callbacks.get(key, []):
                        try:
                            await callback(data)
                        except Exception as e:
                            logger.error(f"❌ Public callback error: {e}")

                # Handle events
                elif "event" in data:
                    if data["event"] == "subscribe":
                        logger.info(f"✅ Subscribed: {data}")
                    elif data["event"] == "error":
                        logger.error(f"❌ Public error: {data}")

            except asyncio.TimeoutError:
                logger.warning("⚠️ Public WebSocket timeout")
                break
            except Exception as e:
                logger.error(f"❌ Public message error: {e}")
                break

        self.public_connected = False

    async def _handle_private_messages(self):
        """Handle private WebSocket messages"""
        while self.private_connected:
            try:
                message = await asyncio.wait_for(self.private_conn.recv(), timeout=30)
                data = json.loads(message)

                # Route to callbacks
                if "data" in data:
                    arg = data.get("arg", {})
                    channel = arg.get("channel")

                    # Channel callbacks
                    for callback in self.private_callbacks.get(channel, []):
                        try:
                            await callback(data)
                        except Exception as e:
                            logger.error(f"❌ Private callback error: {e}")

                # Handle events
                elif "event" in data:
                    if data["event"] == "subscribe":
                        logger.info(f"✅ Subscribed: {data}")
                    elif data["event"] == "error":
                        logger.error(f"❌ Private error: {data}")

            except asyncio.TimeoutError:
                logger.warning("⚠️ Private WebSocket timeout")
                break
            except Exception as e:
                logger.error(f"❌ Private message error: {e}")
                break

        self.private_connected = False

    async def unsubscribe_public(self, channel: str, instId: str):
        """Unsubscribe from public channel"""
        if not self.public_connected:
            return

        unsubscribe_msg = {
            "op": "unsubscribe",
            "args": [{
                "instType": "USDT-FUTURES",
                "channel": channel,
                "instId": instId
            }]
        }

        await self.public_conn.send(json.dumps(unsubscribe_msg))

        # Remove callbacks
        key = f"{channel}:{instId}"
        if key in self.public_callbacks:
            del self.public_callbacks[key]

    async def unsubscribe_private(self, channel: str):
        """Unsubscribe from private channel"""
        if not self.private_connected:
            return

        unsubscribe_msg = {
            "op": "unsubscribe",
            "args": [{
                "channel": channel
            }]
        }

        await self.private_conn.send(json.dumps(unsubscribe_msg))

        # Remove callbacks
        if channel in self.private_callbacks:
            del self.private_callbacks[channel]

    async def disconnect(self):
        """Disconnect all connections"""
        logger.info("🔌 Disconnecting WebSockets...")

        # Stop handlers
        if self.public_handler_task:
            self.public_handler_task.cancel()
        if self.private_handler_task:
            self.private_handler_task.cancel()

        # Close connections
        if self.public_conn:
            await self.public_conn.close()
        if self.private_conn:
            await self.private_conn.close()

        self.public_connected = False
        self.private_connected = False

        logger.info("✅ All WebSockets disconnected")

    def get_status(self) -> Dict:
        """Get connection status"""
        return {
            "public_connected": self.public_connected,
            "private_connected": self.private_connected,
            "public_subscriptions": len(self.public_callbacks),
            "private_subscriptions": len(self.private_callbacks)
        }


class L2OrderBookProfessional:
    """
    Professional L2 orderbook with both public and private data
    """

    def __init__(self, symbols: List[str], api_key: str = None,
                 secret_key: str = None, passphrase: str = None):
        self.symbols = symbols
        self.ws_manager = BitgetWebSocketManager(api_key, secret_key, passphrase)

        # Orderbook data
        self.orderbooks: Dict[str, Any] = {}

        # Position and order tracking
        self.positions: Dict[str, Dict] = {}
        self.orders: Dict[str, Dict] = {}

        # Callbacks
        self.orderbook_callbacks: List[Callable] = []
        self.position_callbacks: List[Callable] = []
        self.order_callbacks: List[Callable] = []

    async def start(self):
        """Start the professional orderbook"""
        logger.info(f"🚀 Starting Professional L2 Orderbook for {len(self.symbols)} symbols")

        # Connect to both public and private
        await self.ws_manager.connect_public()

        if self.ws_manager.api_key:
            await self.ws_manager.connect_private()

        # Subscribe to orderbook data
        for symbol in self.symbols:
            await self.ws_manager.subscribe_public(
                channel="books15",
                instId=symbol,
                callback=self._on_orderbook_update
            )

        # Subscribe to private channels if authenticated
        if self.ws_manager.private_connected:
            await self.ws_manager.subscribe_private(
                channel="positions",
                callback=self._on_position_update
            )

            await self.ws_manager.subscribe_private(
                channel="orders",
                callback=self._on_order_update
            )

        logger.info("✅ Professional L2 Orderbook started")

    async def _on_orderbook_update(self, data: Dict):
        """Handle orderbook updates"""
        try:
            arg = data.get("arg", {})
            symbol = arg.get("instId")
            book_data = data["data"][0]

            # Parse orderbook
            bids = [(float(item[0]), float(item[1])) for item in book_data.get("bids", [])]
            asks = [(float(item[0]), float(item[1])) for item in book_data.get("asks", [])]

            # Store orderbook
            self.orderbooks[symbol] = {
                "bids": bids,
                "asks": asks,
                "timestamp": float(book_data.get("ts", time.time() * 1000)) / 1000
            }

            # Notify callbacks
            for callback in self.orderbook_callbacks:
                try:
                    await callback(symbol, self.orderbooks[symbol])
                except Exception as e:
                    logger.error(f"❌ Orderbook callback error: {e}")

        except Exception as e:
            logger.error(f"❌ Orderbook update error: {e}")

    async def _on_position_update(self, data: Dict):
        """Handle position updates"""
        try:
            for pos_data in data.get("data", []):
                symbol = pos_data.get("instId")
                self.positions[symbol] = pos_data

                # Notify callbacks
                for callback in self.position_callbacks:
                    try:
                        await callback(symbol, pos_data)
                    except Exception as e:
                        logger.error(f"❌ Position callback error: {e}")

        except Exception as e:
            logger.error(f"❌ Position update error: {e}")

    async def _on_order_update(self, data: Dict):
        """Handle order updates"""
        try:
            for order_data in data.get("data", []):
                order_id = order_data.get("orderId")
                self.orders[order_id] = order_data

                # Notify callbacks
                for callback in self.order_callbacks:
                    try:
                        await callback(order_data)
                    except Exception as e:
                        logger.error(f"❌ Order callback error: {e}")

        except Exception as e:
            logger.error(f"❌ Order update error: {e}")

    def add_orderbook_callback(self, callback: Callable):
        """Add orderbook update callback"""
        self.orderbook_callbacks.append(callback)

    def add_position_callback(self, callback: Callable):
        """Add position update callback"""
        self.position_callbacks.append(callback)

    def add_order_callback(self, callback: Callable):
        """Add order update callback"""
        self.order_callbacks.append(callback)

    def get_orderbook(self, symbol: str) -> Optional[Dict]:
        """Get orderbook for symbol"""
        return self.orderbooks.get(symbol)

    def get_position(self, symbol: str) -> Optional[Dict]:
        """Get position for symbol"""
        return self.positions.get(symbol)

    def get_order(self, order_id: str) -> Optional[Dict]:
        """Get order by ID"""
        return self.orders.get(order_id)

    async def stop(self):
        """Stop the professional orderbook"""
        await self.ws_manager.disconnect()
        logger.info("🛑 Professional L2 Orderbook stopped")


# Example usage
async def main():
    """Example of professional L2 orderbook with private data"""

    # Load credentials from environment
    import os
    from dotenv import load_dotenv
    load_dotenv()

    api_key = os.getenv('BITGET_API_KEY')
    secret_key = os.getenv('BITGET_SECRET_KEY')
    passphrase = os.getenv('BITGET_PASSPHRASE')

    # Create professional orderbook
    symbols = ['BTCUSDT', 'ETHUSDT', 'BNBUSDT']

    orderbook = L2OrderBookProfessional(
        symbols=symbols,
        api_key=api_key,
        secret_key=secret_key,
        passphrase=passphrase
    )

    # Add callbacks
    async def on_orderbook(symbol: str, data: Dict):
        if data['bids'] and data['asks']:
            spread = data['asks'][0][0] - data['bids'][0][0]
            logger.info(f"📊 {symbol}: Spread {spread:.2f}")

    async def on_position(symbol: str, data: Dict):
        size = data.get('position', 0)
        if size != 0:
            logger.info(f"📈 Position {symbol}: {size}")

    async def on_order(data: Dict):
        order_id = data.get('orderId')
        status = data.get('status')
        logger.info(f"📋 Order {order_id}: {status}")

    orderbook.add_orderbook_callback(on_orderbook)
    orderbook.add_position_callback(on_position)
    orderbook.add_order_callback(on_order)

    # Start
    await orderbook.start()

    # Run for 5 minutes
    await asyncio.sleep(300)

    # Stop
    await orderbook.stop()


if __name__ == "__main__":
    asyncio.run(main())
