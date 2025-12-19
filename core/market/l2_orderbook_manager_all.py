#!/usr/bin/env python3
"""
L2 Orderbook Manager for ALL Symbols - Enterprise Scale
Real-time L2 orderbook with connection pooling for 150+ symbols
"""

import asyncio
import json
import time
import numpy as np
from typing import Dict, List, Optional, Tuple, Callable, Set
from dataclasses import dataclass, field
from decimal import Decimal, getcontext
from collections import deque, defaultdict
import logging
import websockets
from datetime import datetime
import zlib
import pickle

getcontext().prec = 10

logger = logging.getLogger(__name__)

@dataclass
class OrderBookLevel:
    """Single level in orderbook"""
    price: Decimal
    quantity: Decimal
    orders_count: int = 0

    def __post_init__(self):
        self.price = Decimal(str(self.price))
        self.quantity = Decimal(str(self.quantity))

@dataclass
class OrderBookSnapshot:
    """Compressed orderbook snapshot"""
    symbol: str
    bids: List[OrderBookLevel] = field(default_factory=list)
    asks: List[OrderBookLevel] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)
    sequence: int = 0
    checksum: int = 0

    def compress(self) -> bytes:
        """Compress snapshot for storage"""
        data = {
            'symbol': self.symbol,
            'bids': [(float(l.price), float(l.quantity)) for l in self.bids],
            'asks': [(float(l.price), float(l.quantity)) for l in self.asks],
            'timestamp': self.timestamp,
            'sequence': self.sequence
        }
        return zlib.compress(pickle.dumps(data))

    @classmethod
    def decompress(cls, data: bytes) -> 'OrderBookSnapshot':
        """Decompress snapshot from storage"""
        unpacked = pickle.loads(zlib.decompress(data))
        snapshot = cls(symbol=unpacked['symbol'])
        snapshot.bids = [OrderBookLevel(p, q) for p, q in unpacked['bids']]
        snapshot.asks = [OrderBookLevel(p, q) for p, q in unpacked['asks']]
        snapshot.timestamp = unpacked['timestamp']
        snapshot.sequence = unpacked['sequence']
        return snapshot

class L2ConnectionPool:
    """Pool of WebSocket connections for scaling"""

    def __init__(self, max_connections: int = 3):
        self.max_connections = max_connections
        self.connections: List[websockets.WebSocketServerProtocol] = []
        self.connection_loads: List[int] = []  # Track subscriptions per connection
        self.available_connections = asyncio.Queue(maxsize=max_connections)

    async def initialize(self):
        """Initialize all connections"""
        logger.info(f"🔌 Initializing {self.max_connections} WebSocket connections")

        for i in range(self.max_connections):
            try:
                ws = await websockets.connect(
                    "wss://ws.bitget.com/v2/ws/public",
                    ping_interval=20,
                    ping_timeout=10,
                    close_timeout=10,
                    max_size=10**7,  # 10MB max message size
                    max_queue=1000    # Queue up to 1000 messages
                )
                self.connections.append(ws)
                self.connection_loads.append(0)
                await self.available_connections.put(ws)
                logger.info(f"✅ Connection {i+1}/{self.max_connections} established")
            except Exception as e:
                logger.error(f"❌ Failed to initialize connection {i+1}: {e}")
                raise

    async def get_connection(self) -> websockets.WebSocketServerProtocol:
        """Get least loaded connection"""
        conn = await self.available_connections.get()
        return conn

    async def return_connection(self, conn: websockets.WebSocketServerProtocol):
        """Return connection to pool"""
        await self.available_connections.put(conn)

    async def close_all(self):
        """Close all connections"""
        for conn in self.connections:
            try:
                await conn.close()
            except:
                pass
        self.connections.clear()
        self.connection_loads.clear()

class L2OrderBookManagerAll:
    """
    Enterprise-scale L2 orderbook manager for ALL symbols
    """

    def __init__(self, symbols: List[str], max_depth: int = 15):
        self.symbols = symbols
        self.max_depth = max_depth
        self.total_symbols = len(symbols)

        # Connection pool for scaling
        self.pool = L2ConnectionPool(max_connections=3)

        # Orderbook storage with compression
        self.orderbooks: Dict[str, OrderBookSnapshot] = {}
        self.compressed_history: Dict[str, deque] = defaultdict(lambda: deque(maxlen=100))

        # Callbacks and metrics
        self.callbacks: List[Callable] = []
        self.symbol_callbacks: Dict[str, List[Callable]] = defaultdict(list)

        # Performance metrics
        self.metrics = {
            'updates_per_second': 0,
            'symbols_subscribed': 0,
            'avg_latency_ms': 0,
            'memory_usage_mb': 0,
            'message_queue_size': 0
        }

        # Update tracking
        self.last_update = defaultdict(float)
        self.update_counts = defaultdict(int)
        self.latency_samples = deque(maxlen=100)

        # Message processing
        self.message_queue = asyncio.Queue(maxsize=10000)
        self.processing = False

    def add_callback(self, callback: Callable, symbol: Optional[str] = None):
        """Add callback for orderbook updates"""
        if symbol:
            self.symbol_callbacks[symbol].append(callback)
        else:
            self.callbacks.append(callback)

    async def start(self):
        """Start the orderbook manager"""
        logger.info(f"🚀 Starting L2 Orderbook Manager for {self.total_symbols} symbols")

        # Initialize connection pool
        await self.pool.initialize()

        # Subscribe to all symbols in batches
        await self._subscribe_all_symbols()

        # Start message processor
        asyncio.create_task(self._message_processor())

        # Start metrics collector
        asyncio.create_task(self._metrics_collector())

        logger.info(f"✅ L2 Orderbook Manager started for {self.total_symbols} symbols")

    async def _subscribe_all_symbols(self):
        """Subscribe to all symbols using connection pool"""
        symbols_per_connection = len(self.symbols) // self.pool.max_connections
        remainder = len(self.symbols) % self.pool.max_connections

        logger.info(f"📊 Subscribing to {self.total_symbols} symbols across {self.pool.max_connections} connections")
        logger.info(f"   ~{symbols_per_connection} symbols per connection")

        tasks = []
        for i, conn in enumerate(self.pool.connections):
            start_idx = i * symbols_per_connection
            end_idx = start_idx + symbols_per_connection
            if i == self.pool.max_connections - 1:
                end_idx += remainder

            batch_symbols = self.symbols[start_idx:end_idx]
            task = asyncio.create_task(self._subscribe_batch(conn, batch_symbols, i))
            tasks.append(task)

        await asyncio.gather(*tasks)

        self.metrics['symbols_subscribed'] = len(self.symbols)

    async def _subscribe_batch(self, conn: websockets.WebSocketServerProtocol,
                             symbols: List[str], batch_id: int):
        """Subscribe to a batch of symbols"""
        logger.info(f"📡 Connection {batch_id+1}: Subscribing to {len(symbols)} symbols")

        for i, symbol in enumerate(symbols):
            # Use books15 for 15-level depth (more efficient than books5)
            subscribe_msg = {
                "op": "subscribe",
                "args": [{
                    "instType": "USDT-FUTURES",
                    "channel": "books15",
                    "instId": symbol
                }]
            }

            await conn.send(json.dumps(subscribe_msg))

            # Rate limiting: 50ms between subscriptions
            if i < len(symbols) - 1:
                await asyncio.sleep(0.05)

            # Progress indicator
            if (i + 1) % 10 == 0:
                logger.info(f"   Batch {batch_id+1}: {i+1}/{len(symbols)} subscribed")

        # Start message handler for this connection
        asyncio.create_task(self._connection_handler(conn, batch_id))

    async def _connection_handler(self, conn: websockets.WebSocketServerProtocol,
                                 conn_id: int):
        """Handle messages from a specific connection"""
        logger.info(f"🔄 Connection {conn_id+1} message handler started")

        while True:
            try:
                message = await asyncio.wait_for(conn.recv(), timeout=30)

                # Queue message for processing (non-blocking)
                try:
                    self.message_queue.put_nowait((conn_id, message, time.time()))
                except asyncio.QueueFull:
                    logger.warning(f"⚠️ Message queue full, dropping message from connection {conn_id+1}")

            except asyncio.TimeoutError:
                logger.warning(f"⚠️ Connection {conn_id+1} timeout")
                break
            except Exception as e:
                logger.error(f"❌ Connection {conn_id+1} error: {e}")
                break

        logger.warning(f"🔌 Connection {conn_id+1} disconnected")

    async def _message_processor(self):
        """Process messages from queue"""
        self.processing = True
        processed_count = 0

        while self.processing:
            try:
                # Get message from queue
                conn_id, message, receive_time = await asyncio.wait_for(
                    self.message_queue.get(), timeout=1.0
                )

                # Calculate latency
                latency = (time.time() - receive_time) * 1000
                self.latency_samples.append(latency)

                # Process message
                data = json.loads(message)

                if "data" in data:
                    await self._process_orderbook_update(data, receive_time)
                    processed_count += 1

                # Update metrics
                if processed_count % 100 == 0:
                    self.metrics['message_queue_size'] = self.message_queue.qsize()

            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"❌ Message processing error: {e}")

    async def _process_orderbook_update(self, data: Dict, receive_time: float):
        """Process orderbook update efficiently"""
        try:
            channel = data.get("arg", {}).get("channel")
            symbol = data.get("arg", {}).get("instId")

            if channel != "books15" or symbol not in self.symbols:
                return

            book_data = data["data"][0]  # Bitget returns array

            # Fast parsing without dataclass overhead for hot path
            bids = []
            asks = []

            # Parse bids (price, quantity pairs)
            for item in book_data.get("bids", [])[:self.max_depth]:
                if len(item) >= 2:
                    bids.append((Decimal(item[0]), Decimal(item[1])))

            # Parse asks
            for item in book_data.get("asks", [])[:self.max_depth]:
                if len(item) >= 2:
                    asks.append((Decimal(item[0]), Decimal(item[1])))

            # Create lightweight snapshot
            snapshot = OrderBookSnapshot(
                symbol=symbol,
                timestamp=float(book_data.get("ts", time.time() * 1000)) / 1000,
                sequence=int(book_data.get("checksum", 0))
            )

            # Store raw data for memory efficiency
            snapshot._raw_bids = bids
            snapshot._raw_asks = asks

            # Update orderbook
            self.orderbooks[symbol] = snapshot

            # Compress and store in history
            if len(self.compressed_history[symbol]) == 100:
                self.compressed_history[symbol].popleft()
            self.compressed_history[symbol].append(snapshot.compress())

            # Update metrics
            self.last_update[symbol] = time.time()
            self.update_counts[symbol] += 1

            # Notify callbacks
            for callback in self.callbacks:
                try:
                    await callback(symbol, snapshot)
                except Exception as e:
                    logger.error(f"❌ Global callback error: {e}")

            # Symbol-specific callbacks
            for callback in self.symbol_callbacks.get(symbol, []):
                try:
                    await callback(symbol, snapshot)
                except Exception as e:
                    logger.error(f"❌ Symbol callback error for {symbol}: {e}")

        except Exception as e:
            logger.error(f"❌ Error processing orderbook update: {e}")

    async def _metrics_collector(self):
        """Collect performance metrics"""
        last_update_count = 0
        last_time = time.time()

        while self.processing:
            await asyncio.sleep(5)

            current_time = time.time()
            time_diff = current_time - last_time

            # Calculate updates per second
            total_updates = sum(self.update_counts.values())
            updates_per_sec = (total_updates - last_update_count) / time_diff
            self.metrics['updates_per_second'] = updates_per_sec

            # Calculate average latency
            if self.latency_samples:
                self.metrics['avg_latency_ms'] = np.mean(self.latency_samples)

            # Estimate memory usage
            total_snapshots = len(self.orderbooks) + sum(len(h) for h in self.compressed_history.values())
            self.metrics['memory_usage_mb'] = total_snapshots * 0.001  # Rough estimate

            # Log status
            logger.info(
                f"📊 L2 Metrics: {updates_per_sec:.0f} updates/sec | "
                f"Latency: {self.metrics['avg_latency_ms']:.1f}ms | "
                f"Memory: {self.metrics['memory_usage_mb']:.1f}MB | "
                f"Queue: {self.message_queue.qsize()}"
            )

            last_update_count = total_updates
            last_time = current_time

    def get_orderbook(self, symbol: str) -> Optional[OrderBookSnapshot]:
        """Get current orderbook for symbol"""
        book = self.orderbooks.get(symbol)
        if book and hasattr(book, '_raw_bids'):
            # Convert raw data to OrderBookLevel objects on demand
            if not book.bids:
                book.bids = [OrderBookLevel(p, q) for p, q in book._raw_bids]
                book.asks = [OrderBookLevel(p, q) for p, q in book._raw_asks]
        return book

    def get_all_orderbooks(self) -> Dict[str, OrderBookSnapshot]:
        """Get all orderbooks (use with caution)"""
        return self.orderbooks.copy()

    def get_spread(self, symbol: str) -> Tuple[Decimal, float]:
        """Get spread for symbol"""
        book = self.get_orderbook(symbol)
        if not book or not book.bids or not book.asks:
            return Decimal('0'), 0.0

        spread = book.asks[0].price - book.bids[0].price
        mid_price = (book.bids[0].price + book.asks[0].price) / 2
        spread_pct = float((spread / mid_price) * 100)

        return spread, spread_pct

    def get_liquidity_score(self, symbol: str) -> float:
        """Calculate liquidity score based on orderbook depth"""
        book = self.get_orderbook(symbol)
        if not book or not book.bids or not book.asks:
            return 0.0

        # Calculate total volume in top 10 levels
        bid_volume = sum(level[1] * level[0] for level in book._raw_bids[:10])
        ask_volume = sum(level[1] * level[0] for level in book._raw_asks[:10])
        total_volume = float(bid_volume + ask_volume)

        # Normalize to 0-1 scale
        if total_volume <= 0:
            return 0.0

        # Logarithmic scaling for large volumes
        if total_volume < 100000:
            return min(1.0, total_volume / 100000)
        else:
            return 0.5 + min(0.5, np.log10(total_volume / 100000) / 3)

    def get_order_imbalance(self, symbol: str, depth: int = 5) -> float:
        """Calculate order imbalance (-1 to 1)"""
        book = self.get_orderbook(symbol)
        if not book or not hasattr(book, '_raw_bids'):
            return 0.0

        bid_volume = sum(level[1] for level in book._raw_bids[:depth])
        ask_volume = sum(level[1] for level in book._raw_asks[:depth])

        if bid_volume + ask_volume == 0:
            return 0.0

        return float((bid_volume - ask_volume) / (bid_volume + ask_volume))

    def get_market_depth(self, symbol: str, side: str, depth: int = 10) -> Decimal:
        """Get market depth (cumulative volume)"""
        book = self.get_orderbook(symbol)
        if not book or not hasattr(book, '_raw_bids'):
            return Decimal('0')

        levels = book._raw_bids if side == 'bid' else book._raw_asks
        levels = levels[:depth]

        return sum(level[1] for level in levels)

    def get_vwap(self, symbol: str, side: str, depth: int = 10) -> Decimal:
        """Calculate VWAP for specified depth"""
        book = self.get_orderbook(symbol)
        if not book or not hasattr(book, '_raw_bids'):
            return Decimal('0')

        levels = book._raw_bids if side == 'bid' else book._raw_asks
        levels = levels[:depth]

        if not levels:
            return Decimal('0')

        total_qty = sum(level[1] for level in levels)
        if total_qty == 0:
            return Decimal(levels[0][0])

        weighted_sum = sum(level[0] * level[1] for level in levels)
        return weighted_sum / total_qty

    def get_historical_snapshot(self, symbol: str, seconds_ago: int) -> Optional[OrderBookSnapshot]:
        """Get historical snapshot from compressed history"""
        history = self.compressed_history.get(symbol)
        if not history or len(history) == 0:
            return None

        # Find snapshot closest to target time
        target_time = time.time() - seconds_ago
        closest = None
        min_diff = float('inf')

        for compressed in history:
            snapshot = OrderBookSnapshot.decompress(compressed)
            diff = abs(snapshot.timestamp - target_time)
            if diff < min_diff:
                min_diff = diff
                closest = snapshot

        return closest

    def get_metrics(self) -> Dict:
        """Get performance metrics"""
        return self.metrics.copy()

    def get_status(self) -> Dict:
        """Get comprehensive status"""
        return {
            "total_symbols": self.total_symbols,
            "active_symbols": len(self.orderbooks),
            "updates_per_second": self.metrics['updates_per_second'],
            "avg_latency_ms": self.metrics['avg_latency_ms'],
            "memory_usage_mb": self.metrics['memory_usage_mb'],
            "message_queue_size": self.message_queue.qsize(),
            "processing": self.processing,
            "connections": len(self.pool.connections)
        }

    async def stop(self):
        """Stop the orderbook manager"""
        logger.info("🛑 Stopping L2 Orderbook Manager")

        self.processing = False

        # Close connections
        await self.pool.close_all()

        # Clear data
        self.orderbooks.clear()
        self.compressed_history.clear()

        logger.info("✅ L2 Orderbook Manager stopped")


# Utility function to get all USDT-Futures symbols
async def get_all_usdt_futures_symbols() -> List[str]:
    """Get all available USDT-Futures symbols from Bitget"""
    import aiohttp

    url = "https://api.bitget.com/api/v2/mix/market/contracts"
    params = {"productType": "USDT-FUTURES"}

    async with aiohttp.ClientSession() as session:
        async with session.get(url, params=params) as response:
            data = await response.json()

            if data.get("code") == "00000":
                symbols = []
                for contract in data.get("data", []):
                    symbol = contract.get("symbol")
                    if symbol and contract.get("status") == "normal":
                        # Remove _UMCBL suffix if present
                        if symbol.endswith("_UMCBL"):
                            symbol = symbol[:-6]
                        symbols.append(symbol)

                logger.info(f"📊 Retrieved {len(symbols)} USDT-Futures symbols")
                return symbols
            else:
                raise Exception(f"Failed to get symbols: {data}")


# Example usage
async def main():
    """Example: Subscribe to ALL USDT-Futures symbols"""
    # Get all symbols
    all_symbols = await get_all_usdt_futures_symbols()

    # Initialize manager
    manager = L2OrderBookManagerAll(all_symbols, max_depth=15)

    # Add callback for updates
    async def on_update(symbol: str, book: OrderBookSnapshot):
        if book.bids and book.asks:
            spread_pct = manager.get_spread(symbol)[1]
            if spread_pct < 0.05:  # Tight spread
                logger.info(f"🎯 {symbol}: Spread {spread_pct:.3f}% | Imbalance {manager.get_order_imbalance(symbol):.2f}")

    manager.add_callback(on_update)

    # Start
    await manager.start()

    # Run for 5 minutes
    await asyncio.sleep(300)

    # Print status
    status = manager.get_status()
    print("\n" + "="*60)
    print("📊 L2 ORDERBOOK MANAGER STATUS")
    print("="*60)
    for key, value in status.items():
        print(f"{key}: {value}")

    # Stop
    await manager.stop()


if __name__ == "__main__":
    asyncio.run(main())
