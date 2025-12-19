#!/usr/bin/env python3
"""
WebSocket Management Module
==========================
Handles WebSocket connections for real-time data streaming.
"""

print("DEBUG: websocket_manager.py - File start")
import sys

sys.stdout.flush()

import asyncio
import json
import logging
import time
import hmac
import base64
import hashlib
from typing import Dict, Any, List, Optional, Callable, Set
from datetime import datetime
import websockets
from decimal import Decimal

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Manages WebSocket connections for real-time data."""

    WS_URL = "wss://ws.bitget.com/spot/v1/stream"
    FUTURES_WS_URL = "wss://ws.bitget.com/mix/v1/stream"

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        passphrase: str,
        private_channels: bool = False,
    ):
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase
        self.private_channels = private_channels

        self.ws = None
        self.subscriptions: Set[str] = set()
        self.callbacks: Dict[str, Callable] = {}
        self.running = False
        self.reconnect_attempts = 0
        self.max_reconnect_attempts = 5
        self.reconnect_delay = 5

        # Metrics
        self._metrics = {
            "messages_received": 0,
            "last_message_time": None,
            "connection_time": None,
            "reconnect_count": 0,
        }

    def _generate_auth_signature(self) -> Dict[str, str]:
        """Generate authentication signature for WebSocket."""
        timestamp = str(int(time.time() * 1000))
        message = timestamp + "GET" + "/user/verify"

        mac = hmac.new(
            bytes(self.secret_key, encoding="utf-8"),
            bytes(message, encoding="utf-8"),
            digestmod=hashlib.sha256,
        )

        signature = base64.b64encode(mac.digest()).decode("utf-8")

        return {
            "api_key": self.api_key,
            "passphrase": self.passphrase,
            "timestamp": timestamp,
            "sign": signature,
        }

    async def connect(self, use_futures: bool = True) -> bool:
        """Connect to WebSocket."""
        url = self.FUTURES_WS_URL if use_futures else self.WS_URL

        try:
            self.ws = await websockets.connect(url)
            self.running = True
            self._metrics["connection_time"] = datetime.utcnow()

            # Authenticate if private channels needed
            if self.private_channels:
                auth_data = self._generate_auth_signature()
                auth_msg = {"op": "login", "args": [auth_data]}
                await self.ws.send(json.dumps(auth_msg))

                # Wait for auth response
                response = await self.ws.recv()
                data = json.loads(response)

                if data.get("event") != "login" or data.get("code") != "0":
                    logger.error(f"WebSocket authentication failed: {data}")
                    return False

            logger.info("WebSocket connected successfully")
            self.reconnect_attempts = 0

            # Start message handler
            asyncio.create_task(self._message_handler())

            return True

        except Exception as e:
            logger.error(f"WebSocket connection failed: {e}")
            return False

    async def disconnect(self):
        """Disconnect from WebSocket."""
        self.running = False
        if self.ws:
            await self.ws.close()
            logger.info("WebSocket disconnected")

    async def subscribe(
        self,
        channel: str,
        callback: Callable[[Dict[str, Any]], None],
        instrument_id: Optional[str] = None,
    ) -> bool:
        """Subscribe to a channel."""
        if not self.ws or not self.running:
            logger.error("WebSocket not connected")
            return False

        subscription = {"op": "subscribe", "args": []}

        if instrument_id:
            subscription["args"].append(
                {"instType": "SWAP", "channel": channel, "instId": instrument_id}
            )
        else:
            subscription["args"].append({"instType": "SWAP", "channel": channel})

        try:
            await self.ws.send(json.dumps(subscription))
            self.subscriptions.add(channel)
            self.callbacks[channel] = callback
            logger.info(f"Subscribed to channel: {channel}")
            return True
        except Exception as e:
            logger.error(f"Failed to subscribe to {channel}: {e}")
            return False

    async def _message_handler(self):
        """Handle incoming WebSocket messages."""
        while self.running and self.ws:
            try:
                message = await self.ws.recv()
                data = json.loads(message)

                self._metrics["messages_received"] += 1
                self._metrics["last_message_time"] = datetime.utcnow()

                # Handle different message types
                if "event" in data:
                    await self._handle_event_message(data)
                elif "arg" in data and "data" in data:
                    await self._handle_data_message(data)

            except websockets.exceptions.ConnectionClosed:
                logger.warning("WebSocket connection closed")
                await self._reconnect()
            except Exception as e:
                logger.error(f"Error handling WebSocket message: {e}")
                await asyncio.sleep(1)

    async def _handle_event_message(self, data: Dict[str, Any]):
        """Handle event messages (login, subscribe, etc.)."""
        event = data.get("event")

        if event == "subscribe":
            logger.info(f"Subscription confirmed: {data.get('arg')}")
        elif event == "unsubscribe":
            logger.info(f"Unsubscription confirmed: {data.get('arg')}")
        elif event == "error":
            logger.error(f"WebSocket error: {data.get('msg')}")

    async def _handle_data_message(self, data: Dict[str, Any]):
        """Handle data messages (ticker, orderbook, trades, etc.)."""
        channel = data.get("arg", {}).get("channel")
        message_data = data.get("data", [])

        if channel in self.callbacks:
            try:
                await self.callbacks[channel](message_data)
            except Exception as e:
                logger.error(f"Error in callback for {channel}: {e}")

    async def _reconnect(self):
        """Attempt to reconnect WebSocket."""
        if self.reconnect_attempts >= self.max_reconnect_attempts:
            logger.error("Max reconnection attempts reached")
            return

        self.reconnect_attempts += 1
        self._metrics["reconnect_count"] += 1

        logger.info(
            f"Attempting to reconnect ({self.reconnect_attempts}/{self.max_reconnect_attempts})"
        )

        await asyncio.sleep(self.reconnect_delay)

        if await self.connect():
            # Resubscribe to all channels
            for channel in list(self.subscriptions):
                callback = self.callbacks.get(channel)
                if callback:
                    await self.subscribe(channel, callback)
        else:
            await self._reconnect()

    def get_metrics(self) -> Dict[str, Any]:
        """Get WebSocket metrics."""
        return {
            **self._metrics,
            "subscriptions_count": len(self.subscriptions),
            "is_connected": self.ws and not self.ws.closed if self.ws else False,
        }

    # Common channel subscription methods
    async def subscribe_ticker(self, symbol: str, callback: Callable):
        """Subscribe to ticker updates."""
        return await self.subscribe("tickers", callback, symbol)

    async def subscribe_orderbook(self, symbol: str, callback: Callable):
        """Subscribe to orderbook updates."""
        return await self.subscribe("books", callback, symbol)

    async def subscribe_trades(self, symbol: str, callback: Callable):
        """Subscribe to trade updates."""
        return await self.subscribe("trades", callback, symbol)

    async def subscribe_orders(self, callback: Callable):
        """Subscribe to order updates (private channel)."""
        if not self.private_channels:
            logger.error("Private channels not enabled")
            return False
        return await self.subscribe("orders", callback)

    async def subscribe_positions(self, callback: Callable):
        """Subscribe to position updates (private channel)."""
        if not self.private_channels:
            logger.error("Private channels not enabled")
            return False
        return await self.subscribe("positions", callback)

    async def subscribe_balance_and_position(self, callback: Callable):
        """Subscribe to balance and position updates (private channel)."""
        if not self.private_channels:
            logger.error("Private channels not enabled")
            return False
        return await self.subscribe("balance_and_position", callback)
