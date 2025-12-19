#!/usr/bin/env python3
"""
Enhanced WebSocket Connection Pool Manager
========================================

Optimized WebSocket connection pooling for Bitget API with:
- Intelligent subscription distribution across connections
- Connection health monitoring and automatic failover
- Message deduplication and batch processing
- Gzip compression support for large messages
- Advanced rate limiting with burst capacity
- Connection metrics and performance monitoring
"""

import asyncio
import json
import time
import logging
import gzip
import hashlib
from typing import Dict, List, Optional, Any, Set, Tuple, Callable
from dataclasses import dataclass, field
from collections import defaultdict, deque
from enum import Enum
import weakref
from concurrent.futures import ThreadPoolExecutor

import websockets
from websockets.exceptions import ConnectionClosed, ConnectionClosedError

logger = logging.getLogger(__name__)


class ConnectionState(Enum):
    """WebSocket connection state"""

    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    SUBSCRIBING = "subscribing"
    READY = "ready"
    ERROR = "error"


@dataclass
class ConnectionMetrics:
    """Metrics for a WebSocket connection"""

    connection_id: str
    state: ConnectionState = ConnectionState.DISCONNECTED
    subscriptions: Set[str] = field(default_factory=set)
    message_count: int = 0
    last_message_time: float = 0
    last_ping_time: float = 0
    last_pong_time: float = 0
    connection_attempts: int = 0
    successful_connections: int = 0
    bytes_received: int = 0
    bytes_sent: int = 0
    latency_ms: float = 0
    error_count: int = 0


@dataclass
class QueuedMessage:
    """Message waiting to be sent"""

    message: Dict[str, Any]
    priority: int = 0  # Higher priority = send first
    timestamp: float = field(default_factory=time.time)
    retry_count: int = 0


class EnhancedWebSocketPool:
    """
    Enhanced WebSocket Connection Pool Manager

    Features:
    - Intelligent load balancing across connections
    - Automatic failover and health monitoring
    - Message batching and deduplication
    - Compression support for large payloads
    - Advanced rate limiting with burst capacity
    """

    def __init__(
        self,
        private_url: str = "wss://ws.bitget.com/v2/ws/private",
        public_url: str = "wss://ws.bitget.com/v2/ws/public",
        max_connections: int = 5,
        max_subscriptions_per_connection: int = 100,
        heartbeat_interval: float = 30.0,
        inactivity_timeout: float = 120.0,
        max_message_rate: int = 10,
        burst_capacity: int = 20,
        enable_compression: bool = True,
        batch_size: int = 10,
        batch_timeout: float = 0.1,
    ):
        """Initialize enhanced WebSocket pool"""
        self.private_url = private_url
        self.public_url = public_url
        self.max_connections = max_connections
        self.max_subscriptions_per_connection = max_subscriptions_per_connection
        self.heartbeat_interval = heartbeat_interval
        self.inactivity_timeout = inactivity_timeout
        self.max_message_rate = max_message_rate
        self.burst_capacity = burst_capacity
        self.enable_compression = enable_compression
        self.batch_size = batch_size
        self.batch_timeout = batch_timeout

        # Connection management
        self.private_connections: Dict[str, Any] = {}
        self.public_connections: Dict[str, Any] = {}
        self.connection_metrics: Dict[str, ConnectionMetrics] = {}
        self.active_connections = 0

        # Subscription management
        self.symbol_to_connection: Dict[str, str] = {}
        self.channel_subscriptions: Dict[str, Set[str]] = defaultdict(set)

        # Message handling
        self.message_queue: deque[QueuedMessage] = deque()
        self.pending_messages: Dict[str, QueuedMessage] = {}
        self.message_handlers: Dict[str, Callable] = {}
        self.message_deduplicator: Set[str] = set()

        # Rate limiting with token bucket algorithm
        self.message_tokens = burst_capacity
        self.last_token_refill = time.time()
        self.token_refill_rate = max_message_rate / 1.0  # tokens per second

        # Performance monitoring
        self.total_messages_sent = 0
        self.total_messages_received = 0
        self.total_bytes_sent = 0
        self.total_bytes_received = 0
        self.connection_uptime = 0
        self.pool_start_time = time.time()

        # Background tasks
        self.running = False
        self.background_tasks: Set[asyncio.Task] = set()

        # Thread pool for heavy operations
        self.thread_pool = ThreadPoolExecutor(
            max_workers=4, thread_name_prefix="ws_pool"
        )

        logger.info(f"🚀 Enhanced WebSocket Pool initialized")
        logger.info(f"   ├─ Max connections: {max_connections}")
        logger.info(
            f"   ├─ Max subscriptions per connection: {max_subscriptions_per_connection}"
        )
        logger.info(f"   ├─ Heartbeat interval: {heartbeat_interval}s")
        logger.info(
            f"   ├─ Compression: {'enabled' if enable_compression else 'disabled'}"
        )
        logger.info(f"   └─ Batch size: {batch_size}")

    async def start(self, auth_headers: Optional[Dict[str, str]] = None):
        """Start the WebSocket connection pool"""
        if self.running:
            logger.warning("WebSocket pool already running")
            return

        self.running = True
        self.auth_headers = auth_headers

        logger.info("🔌 Starting WebSocket connection pool...")

        # Initialize connections
        await self._initialize_connections()

        # Start background tasks
        self.background_tasks.add(asyncio.create_task(self._heartbeat_monitor()))
        self.background_tasks.add(asyncio.create_task(self._message_sender()))
        self.background_tasks.add(
            asyncio.create_task(self._connection_health_monitor())
        )
        self.background_tasks.add(asyncio.create_task(self._metrics_collector()))

        logger.info("✅ WebSocket connection pool started")

    async def _initialize_connections(self):
        """Initialize all WebSocket connections"""
        # Create private connections (if auth provided)
        if self.auth_headers:
            for i in range(self.max_connections // 2):
                conn_id = f"private_{i}"
                await self._create_connection(conn_id, is_private=True)

        # Create public connections
        for i in range(self.max_connections - len(self.private_connections)):
            conn_id = f"public_{i}"
            await self._create_connection(conn_id, is_private=False)

    async def _create_connection(self, conn_id: str, is_private: bool):
        """Create a single WebSocket connection"""
        metrics = ConnectionMetrics(connection_id=conn_id)
        self.connection_metrics[conn_id] = metrics

        try:
            metrics.state = ConnectionState.CONNECTING
            metrics.connection_attempts += 1

            url = self.private_url if is_private else self.public_url
            headers = self.auth_headers if is_private else None

            # Create WebSocket with optimized settings
            ws = await websockets.connect(
                url,
                extra_headers=headers,
                ping_interval=self.heartbeat_interval,
                ping_timeout=10,
                close_timeout=5,
                max_size=2**20,  # 1MB max message size
                compression=None if not self.enable_compression else "deflate",
            )

            if is_private:
                self.private_connections[conn_id] = ws
                # Authenticate private connection
                if await self._authenticate_connection(ws):
                    metrics.state = ConnectionState.CONNECTED
                    metrics.successful_connections += 1
                    logger.info(f"✅ Private connection {conn_id} authenticated")
                else:
                    await ws.close()
                    metrics.state = ConnectionState.ERROR
                    logger.error(
                        f"❌ Private connection {conn_id} authentication failed"
                    )
                    return
            else:
                self.public_connections[conn_id] = ws
                metrics.state = ConnectionState.CONNECTED
                metrics.successful_connections += 1
                logger.info(f"✅ Public connection {conn_id} connected")

            # Start message listener
            self.background_tasks.add(
                asyncio.create_task(self._connection_listener(conn_id, ws, is_private))
            )

            self.active_connections += 1

        except Exception as e:
            metrics.state = ConnectionState.ERROR
            metrics.error_count += 1
            logger.error(f"❌ Failed to create connection {conn_id}: {e}")

    async def _authenticate_connection(self, ws) -> bool:
        """Authenticate a private WebSocket connection - Bitget v2 API format"""
        try:
            # Generate timestamp and signature for authentication
            timestamp = str(int(time.time() * 1000))
            message = timestamp + "GET" + "/user/verify"

            # Use the same signing method as the main executor
            import hmac
            import hashlib
            import base64

            if hasattr(self, "auth_headers") and self.auth_headers:
                # Extract credentials from headers
                api_key = self.auth_headers.get("ACCESS-KEY")
                passphrase = self.auth_headers.get("ACCESS-PASSPHRASE")

                # Generate signature
                secret = self.auth_headers.get("secret", "").encode("utf-8")
                if isinstance(secret, str):
                    secret = secret.encode("utf-8")
                message_bytes = message.encode("utf-8")
                signature = hmac.new(secret, message_bytes, hashlib.sha256).digest()
                sign = base64.b64encode(signature).decode("utf-8")

                # Create login message per Bitget v2 API
                auth_msg = {
                    "op": "login",
                    "args": [
                        {
                            "apiKey": api_key,
                            "passphrase": passphrase,
                            "timestamp": int(timestamp),
                            "sign": sign,
                        }
                    ],
                }

                await ws.send(json.dumps(auth_msg))

                # Wait for auth response
                response = await asyncio.wait_for(ws.recv(), timeout=5.0)
                data = json.loads(response)

                return data.get("event") == "login" and str(data.get("code")) == "0"

            return False

        except Exception as e:
            logger.error(f"Authentication error: {e}")
            return False

    async def _connection_listener(self, conn_id: str, ws: Any, is_private: bool):
        """Listen for messages on a specific connection"""
        metrics = self.connection_metrics[conn_id]

        try:
            while self.running and metrics.state in [
                ConnectionState.CONNECTED,
                ConnectionState.READY,
            ]:
                try:
                    message = await asyncio.wait_for(
                        ws.recv(), timeout=self.inactivity_timeout
                    )
                    await self._handle_message(conn_id, message, is_private)

                    # Update metrics
                    metrics.message_count += 1
                    metrics.last_message_time = time.time()
                    self.total_messages_received += 1

                except asyncio.TimeoutError:
                    logger.warning(f"⚠️ Connection {conn_id} timeout - will ping")
                    await self._ping_connection(ws)
                except ConnectionClosed:
                    logger.warning(f"🔌 Connection {conn_id} closed")
                    break
                except Exception as e:
                    metrics.error_count += 1
                    logger.error(f"❌ Error on connection {conn_id}: {e}")
                    break

        finally:
            metrics.state = ConnectionState.DISCONNECTED
            self.active_connections -= 1
            await self._recreate_connection(conn_id, is_private)

    async def _handle_message(self, conn_id: str, message: str, is_private: bool):
        """Handle incoming WebSocket message"""
        try:
            metrics = self.connection_metrics[conn_id]

            # Handle pong FIRST - Bitget returns string "pong", not JSON
            if message == "pong":
                metrics.last_pong_time = time.time()
                logger.debug("💓 Pong received - connection alive")
                return

            # Decompress if needed (for non-pong messages)
            if not message.startswith("{"):
                try:
                    message = gzip.decompress(message).decode("utf-8")
                except gzip.BadGzipFile:
                    pass  # Not compressed, continue with original message
                except Exception as e:
                    logger.warning(f"Failed to decompress message: {e}")
                    pass  # Continue with original message

            data = json.loads(message)

            # Handle subscription confirmation
            if data.get("event") == "subscribe":
                channel = data.get("arg", {}).get("channel")
                if channel:
                    metrics.subscriptions.add(channel)
                    logger.debug(f"📡 {conn_id} subscribed to {channel}")
                return

            # Handle data messages
            if "arg" in data and "data" in data:
                channel = data["arg"].get("channel")
                symbol = data["arg"].get("instId")

                # Deduplicate messages
                msg_hash = self._get_message_hash(data)
                if msg_hash in self.message_deduplicator:
                    return
                self.message_deduplicator.add(msg_hash)

                # Clean old deduplication entries (keep last 10000)
                if len(self.message_deduplicator) > 10000:
                    self.message_deduplicator = set(
                        list(self.message_deduplicator)[-5000:]
                    )

                # Call message handler if registered
                handler_key = f"{channel}_{symbol}" if symbol else channel
                if handler_key in self.message_handlers:
                    await self.message_handlers[handler_key](data)

            # Update bytes received
            metrics.bytes_received += len(message.encode())
            self.total_bytes_received += len(message.encode())

        except Exception as e:
            logger.error(f"❌ Error handling message from {conn_id}: {e}")

    def _get_message_hash(self, data: Dict) -> str:
        """Generate hash for message deduplication"""
        # Create hash of relevant fields only
        relevant_data = {
            "arg": data.get("arg"),
            "data": data.get("data", [])[:5],  # Only first 5 items for hash
        }
        return hashlib.md5(
            json.dumps(relevant_data, sort_keys=True).encode()
        ).hexdigest()

    async def subscribe(
        self,
        channels: List[str],
        symbols: List[str],
        handler: Optional[Callable] = None,
    ):
        """Subscribe to channels with intelligent distribution"""
        # Create subscription pairs
        subscriptions = []
        for channel in channels:
            for symbol in symbols:
                subscriptions.append((channel, symbol))

                # Register handler
                handler_key = f"{channel}_{symbol}"
                if handler:
                    self.message_handlers[handler_key] = handler

        # Distribute subscriptions across connections
        await self._distribute_subscriptions(subscriptions)

    async def _distribute_subscriptions(self, subscriptions: List[Tuple[str, str]]):
        """Distribute subscriptions across available connections"""
        if not self.public_connections:
            logger.error("❌ No connections available for subscription")
            return

        # Get connections sorted by load (fewest subscriptions first)
        available_connections = sorted(
            [
                (conn_id, metrics)
                for conn_id, metrics in self.connection_metrics.items()
                if metrics.state == ConnectionState.READY
            ],
            key=lambda x: len(x[1].subscriptions),
        )

        if not available_connections:
            logger.warning("⚠️ No ready connections available")
            return

        # Distribute subscriptions round-robin based on load
        for i, (channel, symbol) in enumerate(subscriptions):
            conn_id, metrics = available_connections[i % len(available_connections)]

            # Check subscription limit
            if len(metrics.subscriptions) >= self.max_subscriptions_per_connection:
                logger.warning(f"⚠️ Connection {conn_id} at subscription limit")
                continue

            # Queue subscription message
            sub_msg = {
                "op": "subscribe",
                "args": [{"channel": channel, "instId": symbol}],
            }

            queued_msg = QueuedMessage(
                message=sub_msg,
                priority=10,  # High priority for subscriptions
            )
            self.message_queue.append(queued_msg)

            # Track subscription
            self.symbol_to_connection[f"{channel}_{symbol}"] = conn_id
            self.channel_subscriptions[channel].add(symbol)

    async def _message_sender(self):
        """Background task to send messages with rate limiting"""
        batch = []
        last_send = time.time()

        while self.running:
            try:
                # Refill message tokens
                now = time.time()
                time_passed = now - self.last_token_refill
                self.message_tokens = min(
                    self.burst_capacity,
                    self.message_tokens + time_passed * self.token_refill_rate,
                )
                self.last_token_refill = now

                # Collect messages to send
                while self.message_queue and len(batch) < self.batch_size:
                    msg = self.message_queue.popleft()
                    batch.append(msg)

                # Send batch if ready
                if batch and (
                    len(batch) >= self.batch_size
                    or (now - last_send) >= self.batch_timeout
                ):
                    # Check rate limit
                    if len(batch) <= self.message_tokens:
                        await self._send_message_batch(batch)
                        self.message_tokens -= len(batch)
                        last_send = now
                        batch = []
                    else:
                        # Wait for tokens
                        await asyncio.sleep(0.1)

                await asyncio.sleep(0.01)  # Small delay to prevent busy loop

            except Exception as e:
                logger.error(f"❌ Message sender error: {e}")
                await asyncio.sleep(1)

    async def _send_message_batch(self, batch: List[QueuedMessage]):
        """Send a batch of messages"""
        # Sort by priority
        batch.sort(key=lambda x: x.priority, reverse=True)

        # Group by connection for efficient sending
        connection_batches = defaultdict(list)

        for msg in batch:
            # Find best connection for this message
            conn_id = await self._get_best_connection(msg.message)
            if conn_id:
                connection_batches[conn_id].append(msg)

        # Send to each connection
        for conn_id, messages in connection_batches.items():
            ws = self._get_websocket(conn_id)
            if ws and not ws.closed:
                try:
                    for msg in messages:
                        await ws.send(json.dumps(msg.message))
                        self.total_messages_sent += 1

                        # Update metrics
                        if conn_id in self.connection_metrics:
                            metrics = self.connection_metrics[conn_id]
                            metrics.last_message_time = time.time()
                            metrics.bytes_sent += len(json.dumps(msg.message))
                            self.total_bytes_sent += len(json.dumps(msg.message))

                except Exception as e:
                    logger.error(f"❌ Failed to send batch to {conn_id}: {e}")

    async def _get_best_connection(self, message: Dict) -> Optional[str]:
        """Get the best connection for a message"""
        # For subscriptions, find least loaded ready connection
        if message.get("op") == "subscribe":
            for conn_id, metrics in sorted(
                self.connection_metrics.items(), key=lambda x: len(x[1].subscriptions)
            ):
                if metrics.state == ConnectionState.READY:
                    return conn_id

        # For other messages, use any ready connection
        for conn_id, metrics in self.connection_metrics.items():
            if metrics.state == ConnectionState.READY:
                return conn_id

        return None

    def _get_websocket(self, conn_id: str) -> Optional[Any]:
        """Get WebSocket by connection ID"""
        if conn_id in self.private_connections:
            return self.private_connections[conn_id]
        elif conn_id in self.public_connections:
            return self.public_connections[conn_id]
        return None

    async def _heartbeat_monitor(self):
        """Monitor connection heartbeats"""
        while self.running:
            try:
                now = time.time()

                for conn_id, metrics in self.connection_metrics.items():
                    # Check for stale connections
                    if metrics.state == ConnectionState.READY:
                        time_since_pong = now - metrics.last_pong_time
                        if time_since_pong > self.inactivity_timeout:
                            logger.warning(
                                f"⚠️ Connection {conn_id} stale (no pong for {time_since_pong:.1f}s)"
                            )
                            await self._restart_connection(conn_id)

                await asyncio.sleep(self.heartbeat_interval)

            except Exception as e:
                logger.error(f"❌ Heartbeat monitor error: {e}")
                await asyncio.sleep(5)

    async def _connection_health_monitor(self):
        """Monitor overall connection health"""
        while self.running:
            try:
                # Check if we need more connections
                ready_connections = sum(
                    1
                    for m in self.connection_metrics.values()
                    if m.state == ConnectionState.READY
                )

                if ready_connections < self.max_connections // 2:
                    logger.warning(
                        f"⚠️ Only {ready_connections}/{self.max_connections} connections ready"
                    )
                    # Attempt to recreate failed connections
                    await self._recreate_failed_connections()

                await asyncio.sleep(10)

            except Exception as e:
                logger.error(f"❌ Health monitor error: {e}")
                await asyncio.sleep(5)

    async def _metrics_collector(self):
        """Collect and log performance metrics"""
        while self.running:
            try:
                await asyncio.sleep(60)  # Log every minute

                uptime = time.time() - self.pool_start_time
                avg_latency = sum(
                    m.latency_ms for m in self.connection_metrics.values()
                ) / max(len(self.connection_metrics), 1)

                logger.info("📊 WebSocket Pool Metrics:")
                logger.info(f"   ├─ Uptime: {uptime:.1f}s")
                logger.info(
                    f"   ├─ Active connections: {self.active_connections}/{self.max_connections}"
                )
                logger.info(f"   ├─ Messages sent: {self.total_messages_sent}")
                logger.info(f"   ├─ Messages received: {self.total_messages_received}")
                logger.info(f"   ├─ Bytes sent: {self.total_bytes_sent:,}")
                logger.info(f"   ├─ Bytes received: {self.total_bytes_received:,}")
                logger.info(f"   └─ Average latency: {avg_latency:.1f}ms")

            except Exception as e:
                logger.error(f"❌ Metrics collector error: {e}")

    async def _restart_connection(self, conn_id: str):
        """Restart a specific connection"""
        is_private = conn_id.startswith("private_")
        await self._recreate_connection(conn_id, is_private)

    async def _recreate_connection(self, conn_id: str, is_private: bool):
        """Recreate a failed connection"""
        if conn_id in self.connection_metrics:
            # Clean up old connection
            ws = self._get_websocket(conn_id)
            if ws:
                try:
                    await ws.close()
                except Exception as e:
                    # Log websocket close error but don't fail shutdown
                    from ..core.error_handler import error_handler, ErrorSeverity

                    error_handler.log_error(
                        e,
                        ErrorSeverity.WARNING,
                        {"action": "websocket_close", "connection_id": conn_id},
                    )

            # Remove from active connections
            if conn_id in self.private_connections:
                del self.private_connections[conn_id]
            elif conn_id in self.public_connections:
                del self.public_connections[conn_id]

        # Wait before reconnecting
        await asyncio.sleep(1)

        # Create new connection
        await self._create_connection(conn_id, is_private)

    async def _recreate_failed_connections(self):
        """Recreate all failed connections"""
        for conn_id, metrics in list(self.connection_metrics.items()):
            if metrics.state in [ConnectionState.ERROR, ConnectionState.DISCONNECTED]:
                is_private = conn_id.startswith("private_")
                await self._recreate_connection(conn_id, is_private)

    async def _ping_connection(self, ws: Any):
        """Send ping to specific connection - Bitget requires string 'ping'"""
        try:
            # Bitget v2 API requires string "ping", not JSON object
            await ws.send("ping")
        except Exception as e:
            logger.error(f"❌ Failed to ping connection: {e}")

    async def stop(self):
        """Stop the WebSocket connection pool"""
        logger.info("🛑 Stopping WebSocket connection pool...")

        self.running = False

        # Cancel background tasks
        for task in self.background_tasks:
            task.cancel()

        # Close all connections
        all_connections = {**self.private_connections, **self.public_connections}
        for ws in all_connections.values():
            try:
                await ws.close()
            except Exception as e:
                # Log websocket close error but don't fail shutdown
                from ..core.error_handler import error_handler, ErrorSeverity

                error_handler.log_error(
                    e, ErrorSeverity.WARNING, {"action": "websocket_close_shutdown"}
                )

        # Shutdown thread pool
        self.thread_pool.shutdown(wait=True)

        logger.info("✅ WebSocket connection pool stopped")

    def get_metrics(self) -> Dict[str, Any]:
        """Get comprehensive pool metrics"""
        return {
            "uptime": time.time() - self.pool_start_time,
            "active_connections": self.active_connections,
            "total_connections": len(self.connection_metrics),
            "messages_sent": self.total_messages_sent,
            "messages_received": self.total_messages_received,
            "bytes_sent": self.total_bytes_sent,
            "bytes_received": self.total_bytes_received,
            "subscriptions": sum(
                len(m.subscriptions) for m in self.connection_metrics.values()
            ),
            "connection_states": {
                state: sum(
                    1 for m in self.connection_metrics.values() if m.state == state
                )
                for state in ConnectionState
            },
            "average_latency": sum(
                m.latency_ms for m in self.connection_metrics.values()
            )
            / max(len(self.connection_metrics), 1),
        }
