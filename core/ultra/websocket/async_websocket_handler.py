"""
High-performance async WebSocket message handler with queue-based processing.
Decouples message receiving from processing for maximum throughput.
"""

import asyncio
import json
import logging
import time
from typing import Dict, Any, Optional, Callable, List
from collections import deque
import websockets
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class WebSocketMessage:
    """Container for WebSocket message with metadata"""
    data: Dict[str, Any]
    channel: str
    symbol: str
    timestamp: float
    raw_message: str

class AsyncWebSocketHandler:
    """
    High-performance WebSocket handler with async queue processing.

    Features:
    - Separate queues for different message types
    - Parallel processing of messages
    - Backpressure handling
    - Automatic reconnection
    - Message deduplication
    """

    def __init__(
        self,
        max_queue_size: int = 10000,
        num_processors: int = 4,
        dedup_window: int = 1  # seconds
    ):
        self.max_queue_size = max_queue_size
        self.num_processors = num_processors
        self.dedup_window = dedup_window

        # Message queues by type
        self.queues = {
            'ticker': asyncio.Queue(maxsize=max_queue_size),
            'trade': asyncio.Queue(maxsize=max_queue_size),
            'orderbook': asyncio.Queue(maxsize=max_queue_size),
            'funding': asyncio.Queue(maxsize=max_queue_size),
            'other': asyncio.Queue(maxsize=max_queue_size)
        }

        # Message handlers
        self.handlers: Dict[str, Callable] = {}

        # Deduplication cache
        self._dedup_cache: Dict[str, float] = {}

        # Connection state
        self._ws = None
        self._running = False
        self._processors = []

        # Metrics
        self.metrics = {
            'messages_received': 0,
            'messages_processed': 0,
            'messages_dropped': 0,
            'reconnects': 0,
            'queue_sizes': {k: 0 for k in self.queues.keys()}
        }

    def register_handler(self, channel: str, handler: Callable):
        """Register a message handler for a specific channel"""
        self.handlers[channel] = handler
        logger.info(f"Registered handler for channel: {channel}")

    async def connect(
        self,
        url: str,
        subscribe_msg: Dict[str, Any],
        reconnect_delay: float = 5.0
    ):
        """Connect to WebSocket with auto-reconnection"""
        while self._running:
            try:
                logger.info(f"Connecting to WebSocket: {url}")

                async with websockets.connect(
                    url,
                    ping_interval=20,
                    ping_timeout=10,
                    close_timeout=10
                ) as ws:
                    self._ws = ws
                    await ws.send(json.dumps(subscribe_msg))
                    logger.info("WebSocket connected and subscribed")

                    # Start message processors
                    await self._start_processors()

                    # Process messages
                    await self._message_loop(ws)

            except Exception as e:
                logger.error(f"WebSocket connection error: {e}")
                self.metrics['reconnects'] += 1

                if self._running:
                    logger.info(f"Reconnecting in {reconnect_delay} seconds...")
                    await asyncio.sleep(reconnect_delay)

    async def _message_loop(self, ws):
        """Main message receiving loop"""
        try:
            async for message in ws:
                if not self._running:
                    break

                try:
                    data = json.loads(message)
                    await self._queue_message(data, message)
                    self.metrics['messages_received'] += 1

                except json.JSONDecodeError as e:
                    logger.warning(f"Invalid JSON received: {e}")
                    continue
                except Exception as e:
                    logger.error(f"Error processing message: {e}")
                    continue

        except websockets.exceptions.ConnectionClosed:
            logger.warning("WebSocket connection closed")
        except Exception as e:
            logger.error(f"Message loop error: {e}")

    async def _queue_message(self, data: Dict[str, Any], raw_message: str):
        """Queue message by type with deduplication"""
        try:
            # Extract message info
            if 'data' not in data or 'arg' not in data:
                return

            arg = data['arg']
            channel = arg.get('channel', 'other')
            symbol = arg.get('instId', '')

            # Create message key for deduplication
            msg_key = f"{channel}:{symbol}"
            current_time = time.time()

            # Check deduplication
            if msg_key in self._dedup_cache:
                if current_time - self._dedup_cache[msg_key] < self.dedup_window:
                    return  # Duplicate message

            # Update dedup cache
            self._dedup_cache[msg_key] = current_time

            # Clean old dedup entries
            if len(self._dedup_cache) > 10000:
                cutoff = current_time - self.dedup_window * 2
                self._dedup_cache = {
                    k: v for k, v in self._dedup_cache.items()
                    if v > cutoff
                }

            # Get appropriate queue
            queue = self.queues.get(channel, self.queues['other'])

            # Check queue size
            if queue.qsize() >= self.max_queue_size:
                self.metrics['messages_dropped'] += 1
                logger.warning(f"Queue full for {channel}, dropping message")
                return

            # Create and queue message
            ws_message = WebSocketMessage(
                data=data['data'],
                channel=channel,
                symbol=symbol,
                timestamp=current_time,
                raw_message=raw_message
            )

            await queue.put(ws_message)

        except Exception as e:
            logger.error(f"Error queuing message: {e}")

    async def _start_processors(self):
        """Start message processor tasks"""
        self._processors = []

        for i in range(self.num_processors):
            for channel, queue in self.queues.items():
                task = asyncio.create_task(
                    self._process_messages(channel, queue, i)
                )
                self._processors.append(task)

        logger.info(f"Started {len(self._processors)} message processors")

    async def _process_messages(self, channel: str, queue: asyncio.Queue, processor_id: int):
        """Process messages from a specific queue"""
        handler = self.handlers.get(channel)

        while self._running:
            try:
                # Get message with timeout
                message = await asyncio.wait_for(
                    queue.get(),
                    timeout=1.0
                )

                # Process message
                if handler:
                    try:
                        await handler(message)
                        self.metrics['messages_processed'] += 1
                    except Exception as e:
                        logger.error(f"Handler error for {channel}: {e}")

                # Update queue size metric
                self.metrics['queue_sizes'][channel] = queue.qsize()

            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"Processor error: {e}")
                await asyncio.sleep(0.1)

    async def start(self, url: str, subscribe_msg: Dict[str, Any]):
        """Start the WebSocket handler"""
        self._running = True

        # Start connection task
        connection_task = asyncio.create_task(
            self.connect(url, subscribe_msg)
        )

        # Start metrics reporting
        metrics_task = asyncio.create_task(
            self._report_metrics()
        )

        return connection_task, metrics_task

    async def stop(self):
        """Stop the WebSocket handler"""
        logger.info("Stopping WebSocket handler...")
        self._running = False

        # Close connection
        if self._ws:
            await self._ws.close()

        # Cancel processors
        for task in self._processors:
            task.cancel()

        # Wait for processors to finish
        if self._processors:
            await asyncio.gather(*self._processors, return_exceptions=True)

        logger.info("WebSocket handler stopped")

    async def _report_metrics(self):
        """Report performance metrics periodically"""
        while self._running:
            await asyncio.sleep(10)  # Report every 10 seconds

            total_queue_size = sum(q.qsize() for q in self.queues.values())

            logger.info(
                f"WebSocket Metrics - "
                f"Received: {self.metrics['messages_received']}, "
                f"Processed: {self.metrics['messages_processed']}, "
                f"Dropped: {self.metrics['messages_dropped']}, "
                f"Queue Size: {total_queue_size}, "
                f"Reconnects: {self.metrics['reconnects']}"
            )

    def get_metrics(self) -> Dict[str, Any]:
        """Get current metrics"""
        return {
            **self.metrics,
            'queue_sizes': {k: q.qsize() for k, q in self.queues.items()},
            'dedup_cache_size': len(self._dedup_cache)
        }

# Example usage
async def example_ticker_handler(message: WebSocketMessage):
    """Example ticker message handler"""
    data = message.data
    if isinstance(data, list) and data:
        ticker = data[0]
        logger.debug(f"Ticker update for {message.symbol}: {ticker.get('last', 'N/A')}")

async def example_trade_handler(message: WebSocketMessage):
    """Example trade message handler"""
    data = message.data
    logger.debug(f"Trade update for {message.symbol}: {data}")

# Factory function
def create_websocket_handler(
    max_queue_size: int = 10000,
    num_processors: int = 4
) -> AsyncWebSocketHandler:
    """Create a configured WebSocket handler"""
    handler = AsyncWebSocketHandler(
        max_queue_size=max_queue_size,
        num_processors=num_processors
    )

    # Register default handlers
    handler.register_handler('ticker', example_ticker_handler)
    handler.register_handler('trade', example_trade_handler)

    return handler
