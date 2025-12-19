#!/usr/bin/env python3
"""
ROBUST BITGET WEBSOCKET CLIENT V2
==================================

Production-ready WebSocket client for Bitget V2 API with:
- Proper exponential backoff reconnection
- Subscription state management
- Rate limiting (10 msgs/sec as per Bitget docs)
- Message validation and schema checking
- Resource cleanup and leak prevention
- Heartbeat monitoring
- Backpressure handling
"""

import asyncio
import json
import hmac
import base64
import hashlib
import time
import logging
import random
from typing import Dict, List, Optional, Callable, Any, Set
from dataclasses import dataclass, field
from enum import Enum
import aiohttp
from aiohttp import WSMsgType, ClientWebSocketResponse, ClientSession
import weakref
from collections import deque
import structlog
from functools import wraps

import logging

logger = logging.getLogger(__name__)

# Import futures data structures for real-time processing
try:
    from ..data.futures_data_structures import (
        FuturesTickerData,
        FuturesOHLCVData,
        FuturesPositionData,
        FuturesFundingRateData,
        FuturesOrderData,
        FuturesDataProcessor,
        validate_futures_symbol,
        normalize_symbol,
    )
except ImportError:
    # Fallback if data structures not available
    FuturesDataProcessor = None

    def validate_futures_symbol(_symbol: str) -> bool:
        return True

    def normalize_symbol(symbol: str) -> str:
        return symbol

    logger.warning("Futures data structures not available - using basic processing")

# Import paper trading for DRY RUN mode
try:
    from ..simulation.paper_trading_integration import (
        get_paper_trading_integration,
        is_paper_trading_enabled
    )
except ImportError:
    # Paper trading not available
    def get_paper_trading_integration():
        return None
    def is_paper_trading_enabled():
        return False

# Import Rich logging setup
try:
    from src.ultra.utils.rich_logging_handler import setup_rich_logging

    setup_rich_logging()
except ImportError:
    # Fallback to standard structlog
    logger = structlog.get_logger(__name__)


class ConnectionState(Enum):
    """WebSocket connection states"""

    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    FAILED = "failed"


class SubscriptionState(Enum):
    """Subscription states"""

    PENDING = "pending"
    SUBSCRIBED = "subscribed"
    FAILED = "failed"
    UNSUBSCRIBED = "unsubscribed"


class AuthenticationError(Exception):
    """Custom exception for authentication failures"""

    pass


class WebSocketError(Exception):
    """Custom exception for WebSocket-related errors"""

    pass


@dataclass
class WebSocketMetrics:
    """WebSocket metrics for observability"""

    messages_received: int = 0
    messages_sent: int = 0
    connection_errors: int = 0
    authentication_errors: int = 0
    subscription_errors: int = 0
    callback_errors: int = 0
    reconnections: int = 0
    last_message_latency: float = 0
    message_queue_size: int = 0
    dead_letter_queue_size: int = 0


class CircuitBreaker:
    """Circuit breaker for stopping reconnection after repeated failures"""

    def __init__(self, failure_threshold: int = 5, timeout: float = 60.0):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.failure_count = 0
        self.last_failure_time = 0
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN

    def call_success(self):
        """Record a successful call"""
        self.failure_count = 0
        self.state = "CLOSED"

    def call_failure(self):
        """Record a failed call"""
        self.failure_count += 1
        self.last_failure_time = time.time()

        if self.failure_count >= self.failure_threshold:
            self.state = "OPEN"

    def can_call(self) -> bool:
        """Check if we can make a call"""
        if self.state == "CLOSED":
            return True
        elif self.state == "OPEN":
            if time.time() - self.last_failure_time > self.timeout:
                self.state = "HALF_OPEN"
                return True
            return False
        else:  # HALF_OPEN
            return True


class DeadLetterQueue:
    """Queue for failed messages and callbacks"""

    def __init__(self, max_size: int = 1000):
        self.queue = deque(maxlen=max_size)
        self._lock = asyncio.Lock()

    async def add(self, item: Dict, error: str):
        """Add failed item to queue"""
        async with self._lock:
            self.queue.append({"item": item, "error": error, "timestamp": time.time()})

    async def get_all(self) -> List[Dict]:
        """Get all items from queue"""
        async with self._lock:
            return list(self.queue)

    async def clear(self):
        """Clear the queue"""
        async with self._lock:
            self.queue.clear()


@dataclass
class WebSocketConfig:
    """WebSocket configuration with production defaults"""

    # URLs from official Bitget docs
    public_url: str = "wss://ws.bitget.com/v2/ws/public"
    private_url: str = "wss://ws.bitget.com/v2/ws/private"
    demo_public_url: str = "wss://wspap.bitget.com/v2/ws/public"
    demo_private_url: str = "wss://wspap.bitget.com/v2/ws/private"

    # Connection settings
    ping_interval: int = 30  # seconds
    ping_timeout: int = 10  # seconds
    max_reconnect_attempts: int = 10
    max_message_size: int = 1024 * 1024  # 1MB

    # Rate limiting (Bitget limit: 10 msgs/sec)
    rate_limit_per_second: int = 10
    rate_limit_burst: int = 20

    # Backoff settings
    base_reconnect_delay: float = 1.0  # seconds
    max_reconnect_delay: float = 60.0  # seconds
    reconnect_jitter: bool = True

    # Queue settings
    message_queue_size: int = 10000
    subscription_queue_size: int = 1000

    # Misc
    use_demo: bool = False
    enable_compression: bool = True


@dataclass
class Subscription:
    """Subscription tracking"""

    channel: str
    symbol: str
    callback: Callable
    state: SubscriptionState = SubscriptionState.PENDING
    subscribe_time: float = field(default_factory=time.time)
    error_count: int = 0
    last_message_time: float = 0


class RateLimiter:
    """Token bucket rate limiter"""

    def __init__(self, rate: float, burst: int):
        self.rate = rate
        self.burst = burst
        self.tokens = burst
        self.last_update = time.time()
        self._lock = asyncio.Lock()

    async def acquire(self) -> bool:
        """Acquire a token"""
        async with self._lock:
            now = time.time()
            elapsed = now - self.last_update
            self.tokens = min(self.burst, self.tokens + elapsed * self.rate)
            self.last_update = now

            if self.tokens >= 1:
                self.tokens -= 1
                return True
            return False

    async def wait(self):
        """Wait until a token is available"""
        while not await self.acquire():
            await asyncio.sleep(0.1)


class BitgetWebSocketBase:
    """Base WebSocket client with common functionality"""

    def __init__(self, config: WebSocketConfig = None):
        self.config = config or WebSocketConfig()
        self.state = ConnectionState.DISCONNECTED
        self.session: Optional[ClientSession] = None
        self.ws: Optional[ClientWebSocketResponse] = None

        # Reconnection tracking
        self.reconnect_count = 0
        self.last_connect_time = 0
        self.running = False

        # Message handling
        self.message_queue = asyncio.Queue(maxsize=self.config.message_queue_size)
        self.subscriptions: Dict[str, Subscription] = {}
        self.pending_subscriptions: asyncio.Queue = asyncio.Queue(
            maxsize=self.config.subscription_queue_size
        )

        # Rate limiting
        self.rate_limiter = RateLimiter(
            self.config.rate_limit_per_second, self.config.rate_limit_burst
        )

        # Production features
        self.metrics = WebSocketMetrics()
        self.circuit_breaker = CircuitBreaker()
        self.dead_letter_queue = DeadLetterQueue()
        self._shutdown_event = asyncio.Event()

        # Tasks
        self._receiver_task: Optional[asyncio.Task] = None
        self._processor_task: Optional[asyncio.Task] = None
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._reconnect_task: Optional[asyncio.Task] = None
        self._metrics_task: Optional[asyncio.Task] = None

        # Statistics (legacy, use metrics instead)
        self.stats = {
            "messages_received": 0,
            "messages_sent": 0,
            "connection_count": 0,
            "reconnect_count": 0,
            "subscription_count": 0,
            "error_count": 0,
            "last_error": None,
            "last_message_time": 0,
        }

        # Cleanup tracking
        self._finalizer = weakref.finalize(self, self._cleanup)

    async def connect(self):
        """Connect to WebSocket"""
        if self.state in [ConnectionState.CONNECTING, ConnectionState.CONNECTED]:
            return

        self.state = ConnectionState.CONNECTING
        self.running = True

        try:
            # Create session if needed
            if not self.session:
                timeout = aiohttp.ClientTimeout(
                    total=self.config.ping_interval + self.config.ping_timeout
                )
                self.session = aiohttp.ClientSession(
                    timeout=timeout,
                    headers={"User-Agent": "FATDOG-WS/2.0"},
                )

            # Connect WebSocket
            url = self._get_url()
            logger.info(f"Connecting to WebSocket: {url}")

            self.ws = await self.session.ws_connect(
                url,
                max_msg_size=self.config.max_message_size,
                compress=False,  # Disable compression to avoid zlib wbits issue
            )

            self.state = ConnectionState.CONNECTED
            self.reconnect_count = 0
            self.last_connect_time = time.time()
            self.stats["connection_count"] += 1

            logger.info("WebSocket connected successfully")

            # Start background tasks
            self._start_tasks()

            # Perform connection-specific setup
            await self._on_connect()

        except Exception as e:
            logger.error(f"WebSocket connection failed: {e}")
            self.state = ConnectionState.FAILED
            self.stats["last_error"] = str(e)
            self.stats["error_count"] += 1
            raise

    async def disconnect(self):
        """Disconnect from WebSocket with graceful shutdown"""
        self.running = False
        self._shutdown_event.set()

        # Cancel tasks
        for task in [
            self._receiver_task,
            self._processor_task,
            self._heartbeat_task,
            self._reconnect_task,
            self._metrics_task,
        ]:
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        # Drain message queue with timeout
        logger.info(f"Draining message queue ({self.message_queue.qsize()} items)")
        drain_start = time.time()
        drain_timeout = 10  # seconds

        while (
            not self.message_queue.empty()
            and (time.time() - drain_start) < drain_timeout
        ):
            try:
                message = await asyncio.wait_for(self.message_queue.get(), timeout=1.0)
                # Process remaining messages quickly
                await self._process_message(message)
            except asyncio.TimeoutError:
                break
            except Exception as e:
                logger.error(f"Error draining message: {e}")

        # Close WebSocket
        if self.ws:
            await self.ws.close()
            self.ws = None

        # Close session
        if self.session:
            await self.session.close()
            self.session = None

        logger.info("WebSocket disconnected gracefully")

    async def subscribe(self, channel: str, symbol: str, callback: Callable):
        """Subscribe to a channel"""
        key = f"{channel}:{symbol}"

        if key in self.subscriptions:
            logger.warning(f"Already subscribed to {channel}:{symbol}")
            return

        # Create subscription
        sub = Subscription(channel=channel, symbol=symbol, callback=callback)
        self.subscriptions[key] = sub
        self.stats["subscription_count"] += 1

        # Queue subscription
        try:
            await self.pending_subscriptions.put(sub)
        except asyncio.QueueFull:
            logger.error("Subscription queue full")
            del self.subscriptions[key]
            raise

        logger.info(f"Subscription queued for {channel}:{symbol}")

    async def unsubscribe(self, channel: str, symbol: str):
        """Unsubscribe from a channel"""
        key = f"{channel}:{symbol}"

        if key not in self.subscriptions:
            return

        sub = self.subscriptions[key]
        sub.state = SubscriptionState.UNSUBSCRIBED

        # Send unsubscribe message
        await self._send_unsubscribe(channel, symbol)

        # Remove subscription
        del self.subscriptions[key]
        self.stats["subscription_count"] -= 1

        logger.info(f"Unsubscribed from {channel}:{symbol}")

    async def send_message(self, message: Dict):
        """Send a message with rate limiting"""
        if not self._is_connected():
            raise ConnectionError("WebSocket not connected")

        await self.rate_limiter.wait()

        try:
            msg_str = json.dumps(message)
            await self.ws.send_str(msg_str)
            self.stats["messages_sent"] += 1
        except Exception as e:
            logger.error(f"Failed to send message: {e}")
            self.stats["error_count"] += 1
            raise

    def _is_connected(self) -> bool:
        """Check if WebSocket is connected"""
        return (
            self.state == ConnectionState.CONNECTED and self.ws and not self.ws.closed
        )

    def _get_url(self) -> str:
        """Get WebSocket URL - to be overridden"""
        # Default implementation for USDT-FUTURES public WebSocket
        return "wss://ws.bitget.com/v2/ws/public"

    async def _on_connect(self):
        """Called after successful connection - to be overridden"""
        pass

    async def _send_subscribe(self, channel: str, symbol: str):
        """Send subscribe message - default USDT-FUTURES implementation"""
        subscribe_msg = {
            "op": "subscribe",
            "args": [
                {"instType": "USDT-FUTURES", "channel": channel, "instId": symbol}
            ],
        }
        await self.send_message(subscribe_msg)

    async def _send_unsubscribe(self, channel: str, symbol: str):
        """Send unsubscribe message - default USDT-FUTURES implementation"""
        unsubscribe_msg = {
            "op": "unsubscribe",
            "args": [
                {"instType": "USDT-FUTURES", "channel": channel, "instId": symbol}
            ],
        }
        await self.send_message(unsubscribe_msg)

    def _validate_message(self, data: Dict) -> bool:
        """Validate incoming message"""
        if not isinstance(data, dict):
            return False

        # Check for required fields based on message type
        if "event" in data:
            # System message (subscribe, unsubscribe, login, error)
            event = data.get("event")
            if event in ["subscribe", "unsubscribe"]:
                # Subscription messages just need event and arg
                return "arg" in data and isinstance(data["arg"], dict)
            elif event in ["login", "error"]:
                # Login/error messages need code
                return "code" in data
            return False
        elif "data" in data or "action" in data:
            # Data message (Bitget V2 uses "action": "snapshot" for orderbook data)
            return "arg" in data and isinstance(data["arg"], dict)

        return False

    def _calculate_reconnect_delay(self, attempt: int) -> float:
        """Calculate exponential backoff delay with jitter"""
        delay = min(
            self.config.max_reconnect_delay,
            self.config.base_reconnect_delay * (2**attempt),
        )

        if self.config.reconnect_jitter:
            # Add ±25% jitter
            jitter = delay * 0.25 * (random.random() * 2 - 1)
            delay += jitter

        return max(0, delay)

    async def _reconnect(self):
        """Reconnection logic with exponential backoff"""
        if self.reconnect_count >= self.config.max_reconnect_attempts:
            logger.error("Max reconnection attempts reached")
            self.state = ConnectionState.FAILED
            return

        self.reconnect_count += 1
        self.stats["reconnect_count"] += 1
        self.state = ConnectionState.RECONNECTING

        delay = self._calculate_reconnect_delay(self.reconnect_count)

        logger.info(
            "Reconnecting",
            attempt=self.reconnect_count,
            max_attempts=self.config.max_reconnect_attempts,
            delay=delay,
        )

        await asyncio.sleep(delay)

        try:
            await self.connect()

            # Restore subscriptions
            await self._restore_subscriptions()

        except Exception as e:
            logger.error(f"Reconnection failed: {e}")
            self.stats["last_error"] = str(e)
            self.stats["error_count"] += 1

            # Schedule next reconnect
            if self.running:
                self._reconnect_task = asyncio.create_task(self._reconnect())

    async def _restore_subscriptions(self):
        """Restore all subscriptions after reconnect"""
        logger.info(f"Restoring {len(self.subscriptions)} subscriptions")

        for sub in self.subscriptions.values():
            sub.state = SubscriptionState.PENDING
            try:
                await self.pending_subscriptions.put(sub)
            except asyncio.QueueFull:
                logger.error("Failed to queue subscription for restore")

    def _start_tasks(self):
        """Start background tasks"""
        self._receiver_task = asyncio.create_task(self._receiver_loop())
        self._processor_task = asyncio.create_task(self._processor_loop())
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())

    async def _receiver_loop(self):
        """Receive messages from WebSocket"""
        while self.running and self._is_connected():
            try:
                msg = await self.ws.receive()

                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                        # Only log every 1000th message to reduce spam
                        if not hasattr(self, "_receive_count"):
                            self._receive_count = 0
                        self._receive_count += 1
                        if self._receive_count % 1000 == 0:
                            logger.info(
                                "WebSocket messages received",
                                extra={
                                    "count": self._receive_count,
                                    "channel": data.get("arg", {}).get(
                                        "channel", "unknown"
                                    ),
                                    "symbol": data.get("arg", {}).get(
                                        "instId", "unknown"
                                    ),
                                },
                            )  # Info every 1000th message

                        if self._validate_message(data):
                            await self.message_queue.put(data)
                            self.stats["messages_received"] += 1
                            self.stats["last_message_time"] = time.time()
                        else:
                            logger.warning(f"Invalid message format: {data}")
                    except json.JSONDecodeError as e:
                        logger.error(f"JSON decode error: {e}")

                elif msg.type == WSMsgType.ERROR:
                    logger.error(f"WebSocket error: {msg}")
                    await self._handle_connection_error()
                    break

                elif msg.type == WSMsgType.CLOSE:
                    logger.warning("WebSocket closed")
                    await self._handle_connection_error()
                    break

                elif msg.type == WSMsgType.PONG:
                    # Ping/pong handled by aiohttp
                    pass

            except Exception as e:
                logger.error(f"Receiver loop error: {e}")
                self.stats["error_count"] += 1
                await asyncio.sleep(0.1)

    async def _processor_loop(self):
        """Process messages and subscriptions"""
        while self.running:
            try:
                # Wait for either a message or subscription
                done, pending = await asyncio.wait(
                    [
                        asyncio.create_task(self.message_queue.get()),
                        asyncio.create_task(self.pending_subscriptions.get()),
                    ],
                    return_when=asyncio.FIRST_COMPLETED,
                )

                # Cancel pending tasks
                for task in pending:
                    task.cancel()

                # Process completed task
                for task in done:
                    try:
                        result = task.result()

                        if isinstance(result, dict):
                            # Process message
                            await self._process_message(result)
                        elif isinstance(result, Subscription):
                            # Process subscription
                            await self._process_subscription(result)

                    except Exception as e:
                        logger.error(f"Processor error: {e}")
                        self.stats["error_count"] += 1

            except Exception as e:
                logger.error(f"Processor loop error: {e}")
                await asyncio.sleep(0.1)

    async def _heartbeat_loop(self):
        """Monitor connection health"""
        while self.running:
            try:
                await asyncio.sleep(self.config.ping_interval)

                # Check if we received messages recently
                if self.stats["last_message_time"] > 0:
                    time_since_last = time.time() - self.stats["last_message_time"]
                    if time_since_last > self.config.ping_interval * 2:
                        logger.warning(
                            f"No messages received recently: {time_since_last:.1f} seconds"
                        )

                # Check connection state
                if not self._is_connected() and self.state == ConnectionState.CONNECTED:
                    logger.warning("Connection lost")
                    await self._handle_connection_error()

            except Exception as e:
                logger.error(f"Heartbeat error: {e}")

    async def _handle_connection_error(self):
        """Handle connection errors"""
        self.state = ConnectionState.DISCONNECTED

        # Cancel receiver task
        if self._receiver_task and not self._receiver_task.done():
            self._receiver_task.cancel()

        # Start reconnection
        if self.running and self.reconnect_count < self.config.max_reconnect_attempts:
            self._reconnect_task = asyncio.create_task(self._reconnect())

    async def _process_subscription(self, sub: Subscription):
        """Process a subscription request"""
        try:
            await self._send_subscribe(sub.channel, sub.symbol)
            sub.state = SubscriptionState.SUBSCRIBED
            logger.info(f"Subscribed successfully to {sub.channel}:{sub.symbol}")
        except Exception as e:
            sub.error_count += 1
            sub.state = SubscriptionState.FAILED
            logger.error(f"Subscription failed for {sub.channel}:{sub.symbol}: {e}")

            # Retry once
            if sub.error_count == 1:
                sub.state = SubscriptionState.PENDING
                try:
                    await self.pending_subscriptions.put(sub)
                except asyncio.QueueFull:
                    logger.error("Failed to queue retry subscription")

    async def _process_message(self, data: Dict):
        """Process incoming message"""
        try:
            if "event" in data:
                # System message
                await self._handle_system_message(data)
            elif "data" in data or "action" in data:
                # Data message (Bitget V2 uses "action": "snapshot" for orderbook data)
                await self._handle_data_message(data)
        except Exception as e:
            logger.error(f"Message processing error: {e}")
            self.stats["error_count"] += 1

    async def _handle_data_message(self, data: Dict):
        """Handle data messages with futures-specific parsing"""
        try:
            arg = data.get("arg", {})
            channel = arg.get("channel", "")
            symbol = arg.get("instId", "")
            key = f"{channel}:{symbol}"

            # Validate futures symbol format
            if symbol and not validate_futures_symbol(symbol):
                logger.warning(f"Invalid futures symbol format: {symbol}")
                symbol = normalize_symbol(symbol)
                key = f"{channel}:{symbol}"

            sub = self.subscriptions.get(key)

            # Process data based on channel type
            processed_data = None
            if FuturesDataProcessor:
                try:
                    if channel == "ticker":
                        processed_data = FuturesDataProcessor.process_ticker_message(
                            data
                        )
                        logger.debug(
                            f"Processed ticker data for {symbol}: {processed_data.last_price}"
                        )

                        # Feed price to paper trading if enabled
                        await self._update_paper_trading_prices(symbol, processed_data.last_price)

                    elif channel.startswith("candle"):
                        processed_data = FuturesDataProcessor.process_candle_message(
                            data
                        )
                        logger.debug(
                            f"Processed {len(processed_data)} candles for {symbol}"
                        )

                    elif channel == "positions":
                        processed_data = FuturesDataProcessor.process_position_message(
                            data
                        )
                        logger.debug(
                            f"Processed {len(processed_data)} positions for {symbol}"
                        )

                    elif channel == "funding_rate":
                        processed_data = FuturesDataProcessor.process_funding_message(
                            data
                        )
                        logger.debug(
                            f"Processed funding rate for {symbol}: {processed_data.funding_rate}"
                        )

                    elif channel == "orders":
                        processed_data = FuturesDataProcessor.process_order_message(
                            data
                        )
                        logger.debug(
                            f"Processed {len(processed_data)} orders for {symbol}"
                        )

                    else:
                        # Fallback to raw data for unknown channels
                        processed_data = data.get("data", [])
                        logger.debug(
                            f"Raw data for unknown channel {channel}: {processed_data}"
                        )

                except Exception as processing_error:
                    logger.error(
                        f"Data processing error for {channel}:{symbol}: {processing_error}"
                    )
                    processed_data = data.get("data", [])
            else:
                # Fallback when futures data structures not available
                processed_data = data.get("data", [])

            # Update subscription activity
            if sub:
                sub.last_message_time = time.time()

                # Call user callback with processed data
                if sub.state == SubscriptionState.SUBSCRIBED:
                    try:
                        if asyncio.iscoroutinefunction(sub.callback):
                            await sub.callback(processed_data)
                        else:
                            sub.callback(processed_data)
                    except Exception as callback_error:
                        logger.error(
                            f"Callback error for {channel}:{symbol}: {callback_error}"
                        )
                        self.metrics.callback_errors += 1
                else:
                    logger.warning(
                        f"Subscription not active for {key}, state: {sub.state}"
                    )
            else:
                logger.warning(f"No subscription found for {key}")

        except Exception as e:
            logger.error(f"Data message handling error: {e}")
            self.metrics.callback_errors += 1

    async def _handle_system_message(self, data: Dict):
        """Handle system messages"""
        event = data.get("event")

        if event == "subscribe":
            arg = data.get("arg", {})
            channel = arg.get("channel", "")
            symbol = arg.get("instId", "")
            key = f"{channel}:{symbol}"
            sub = self.subscriptions.get(key)
            if sub:
                sub.state = SubscriptionState.SUBSCRIBED
                logger.info(f"Subscription confirmed: {key}")
            return

        if event == "unsubscribe":
            arg = data.get("arg", {})
            channel = arg.get("channel", "")
            symbol = arg.get("instId", "")
            key = f"{channel}:{symbol}"
            sub = self.subscriptions.get(key)
            if sub:
                sub.state = SubscriptionState.UNSUBSCRIBED
                logger.info(f"Unsubscribe confirmed: {key}")
            return

        if event == "login":
            code = str(data.get("code", ""))
            if code in {"0", "00000"}:
                logger.info("WebSocket login successful")
            else:
                logger.error(f"WebSocket login failed: {data}")
            return

        if event == "error":
            logger.error(f"WebSocket error event: {data}")
            return

        logger.debug(f"Unhandled system message: {data}")

    def _cleanup(self):
        """Cleanup resources"""
        if self.running:
            logger.warning("WebSocket not properly disconnected")

    def get_stats(self) -> Dict:
        """Get connection statistics"""
        return {
            **self.stats,
            "state": self.state.value,
            "subscriptions": len(self.subscriptions),
            "queue_size": self.message_queue.qsize(),
        }


class BitgetPublicWebSocket(BitgetWebSocketBase):
    """Public WebSocket client"""

    def _get_url(self) -> str:
        """Get public WebSocket URL"""
        if self.config.use_demo:
            return self.config.demo_public_url
        return self.config.public_url

    async def _send_subscribe(self, channel: str, symbol: str):
        """
        Send subscribe message with rate limiting and validation

        Args:
            channel: WebSocket channel name
            symbol: Trading symbol

        Raises:
            ValueError: If channel or symbol invalid
        """
        # Validate inputs
        if not channel or not isinstance(channel, str):
            raise ValueError("Invalid channel")
        if not symbol or not isinstance(symbol, str):
            raise ValueError("Invalid symbol")

        message = {
            "op": "subscribe",
            "args": [
                {
                    "instType": "USDT-FUTURES",  # Use USDT-FUTURES for futures trading
                    "channel": channel,
                    "instId": symbol,
                }
            ],
        }

        try:
            await self.send_message(message)
            logger.debug(f"Public subscription sent: {channel}:{symbol}")
        except Exception as e:
            logger.error(f"Failed to send public subscription: {e}")
            raise

    async def _send_unsubscribe(self, channel: str, symbol: str):
        """
        Send unsubscribe message with validation

        Args:
            channel: WebSocket channel name
            symbol: Trading symbol

        Raises:
            ValueError: If channel or symbol invalid
        """
        # Validate inputs
        if not channel or not isinstance(channel, str):
            raise ValueError("Invalid channel")
        if not symbol or not isinstance(symbol, str):
            raise ValueError("Invalid symbol")

        message = {
            "op": "unsubscribe",
            "args": [
                {
                    "instType": "USDT-FUTURES",
                    "channel": channel,
                    "instId": symbol,
                }
            ],
        }

        try:
            await self.send_message(message)
            logger.debug(f"Public unsubscribe sent: {channel}:{symbol}")
        except Exception as e:
            logger.error(f"Failed to send public unsubscribe: {e}")
            raise


class BitgetPrivateWebSocket(BitgetWebSocketBase):
    """Private WebSocket client with authentication"""

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        passphrase: str,
        config: WebSocketConfig = None,
    ):
        super().__init__(config)
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase
        self.authenticated = False

    def _get_url(self) -> str:
        """Get private WebSocket URL"""
        if self.config.use_demo:
            return self.config.demo_private_url
        return self.config.private_url

    async def _on_connect(self):
        """Authenticate after connection"""
        await self._authenticate()

    def _generate_signature(self, method: str, endpoint: str, body: str = "") -> tuple:
        """Generate HMAC signature for Bitget WS login"""
        timestamp = str(int(time.time() * 1000))
        message = timestamp + method.upper() + endpoint + body
        mac = hmac.new(
            self.secret_key.encode("utf-8"),
            message.encode("utf-8"),
            digestmod=hashlib.sha256,
        )
        signature = base64.b64encode(mac.digest()).decode("utf-8")
        return timestamp, signature

    async def _authenticate(self):
        """
        Authenticate with WebSocket using enhanced security

        Raises:
            AuthenticationError: If authentication fails
        """
        timestamp, signature = self._generate_signature("GET", "/user/verify", "")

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

        await self.send_message(login_msg)

        # Wait for response with timeout
        try:
            response = await asyncio.wait_for(self.message_queue.get(), timeout=10.0)

            if response.get("event") == "login" and response.get("code") == "0":
                self.authenticated = True
                logger.info("WebSocket authentication successful")
            else:
                error = response.get("msg", "Authentication failed")
                logger.error(f"WebSocket authentication failed: {error}")
                raise AuthenticationError(error)

        except asyncio.TimeoutError:
            logger.error("WebSocket authentication timeout")
            raise AuthenticationError("Authentication timeout")

    async def _send_subscribe(self, channel: str, symbol: str):
        """
        Send subscribe message with rate limiting and validation

        Args:
            channel: WebSocket channel name
            symbol: Trading symbol

        Raises:
            AuthenticationError: If not authenticated
            ValueError: If channel or symbol invalid
        """
        if not self.authenticated:
            raise AuthenticationError("Not authenticated")

        # Validate inputs
        if not channel or not isinstance(channel, str):
            raise ValueError("Invalid channel")
        if not symbol or not isinstance(symbol, str):
            raise ValueError("Invalid symbol")

        message = {
            "op": "subscribe",
            "args": [
                {
                    "instType": "USDT-FUTURES",  # Use USDT-FUTURES for futures trading
                    "channel": channel,
                    "instId": symbol,
                }
            ],
        }

        try:
            await self.send_message(message)
            logger.debug(f"Subscription sent: {channel}:{symbol}")
        except Exception as e:
            logger.error(f"Failed to send subscription: {e}")
            raise

    async def _send_unsubscribe(self, channel: str, symbol: str):
        """
        Send unsubscribe message with validation

        Args:
            channel: WebSocket channel name
            symbol: Trading symbol

        Raises:
            AuthenticationError: If not authenticated
            ValueError: If channel or symbol invalid
        """
        if not self.authenticated:
            raise AuthenticationError("Not authenticated")

        # Validate inputs
        if not channel or not isinstance(channel, str):
            raise ValueError("Invalid channel")
        if not symbol or not isinstance(symbol, str):
            raise ValueError("Invalid symbol")

        message = {
            "op": "unsubscribe",
            "args": [
                {
                    "instType": "USDT-FUTURES",
                    "channel": channel,
                    "instId": symbol,
                }
            ],
        }

        try:
            await self.send_message(message)
            logger.debug(f"Unsubscribe sent: {channel}:{symbol}")
        except Exception as e:
            logger.error(f"Failed to send unsubscribe: {e}")
            raise


class BitgetWebSocketManager:
    """Unified manager for public and private WebSockets"""

    def __init__(
        self,
        api_key: str = None,
        secret_key: str = None,
        passphrase: str = None,
        config: WebSocketConfig = None,
    ):
        self.config = config or WebSocketConfig()

        # Create clients
        self.public_ws = BitgetPublicWebSocket(self.config)
        self.private_ws = None

        if api_key and secret_key and passphrase:
            self.private_ws = BitgetPrivateWebSocket(
                api_key, secret_key, passphrase, self.config
            )

        self.running = False

    async def start(self):
        """Start all WebSocket connections"""
        self.running = True

        # Start public WebSocket
        await self.public_ws.connect()

        # Start private WebSocket if configured
        if self.private_ws:
            await self.private_ws.connect()

        logger.info("WebSocket manager started")

    async def stop(self):
        """Stop all WebSocket connections"""
        self.running = False

        await self.public_ws.disconnect()

        if self.private_ws:
            await self.private_ws.disconnect()

        logger.info("WebSocket manager stopped")

    async def subscribe_public(self, channel: str, symbol: str, callback: Callable):
        """Subscribe to public channel"""
        await self.public_ws.subscribe(channel, symbol, callback)

    async def subscribe_private(self, channel: str, symbol: str, callback: Callable):
        """Subscribe to private channel"""
        if not self.private_ws:
            raise ValueError("Private WebSocket not configured")
        await self.private_ws.subscribe(channel, symbol, callback)

    def get_stats(self) -> Dict:
        """Get statistics for all connections"""
        stats = {
            "public": self.public_ws.get_stats(),
            "private": None,
        }

        if self.private_ws:
            stats["private"] = self.private_ws.get_stats()

        return stats


class AuthenticationError(Exception):
    """Authentication failed"""

    pass


# Example usage
async def example_usage():
    """Example of using the WebSocket client"""

    # Configuration
    config = WebSocketConfig(
        use_demo=False,  # Set to True for demo trading
        rate_limit_per_second=10,  # Bitget limit
        max_reconnect_attempts=5,
    )

    # Create manager
    manager = BitgetWebSocketManager(
        api_key="your_api_key",
        secret_key="your_secret_key",
        passphrase="your_passphrase",
        config=config,
    )

    # Define callbacks
    async def on_ticker(data):
        for item in data:
            logger.info(f"Ticker: {item['instId']} - Price: {item['last']}")

    async def on_trades(data):
        for trade in data:
            print(
                f"Trade: {trade['instId']} - Price: {trade['price']} - Size: {trade['size']}"
            )

    async def on_orders(data):
        for order in data:
            logger.info(f"Order update: {order['instId']} - Status: {order['status']}")

    try:
        # Start connections
        await manager.start()

        # Subscribe to public channels
        await manager.subscribe_public("tickers", "BTCUSDT", on_ticker)
        await manager.subscribe_public("trade", "BTCUSDT", on_trades)

        # Subscribe to private channels
        await manager.subscribe_private("orders", "BTCUSDT", on_orders)

        # Keep running
        while True:
            await asyncio.sleep(10)

            # Print stats
            stats = manager.get_stats()
            logger.info(f"Stats: {stats}")

    except KeyboardInterrupt:
        logger.info("Stopping...")
    finally:
        await manager.stop()


if __name__ == "__main__":
    asyncio.run(example_usage())
