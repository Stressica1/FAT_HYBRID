"""
Orderbook Snapshot Collection Module
Collects and analyzes orderbook snapshots for cancellation detection
"""

import asyncio
import time
import json
import gzip
import websockets
from decimal import Decimal, getcontext
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import logging
from pathlib import Path
import hashlib

logger = logging.getLogger(__name__)

@dataclass
class OrderbookSnapshot:
    """Orderbook snapshot with metadata"""
    symbol: str
    timestamp: float
    sequence: int
    bids: List[List[str]]  # [[price, quantity], ...]
    asks: List[List[str]]  # [[price, quantity], ...]
    checksum: str  # MD5 of orderbook data
    event_type: str  # 'snapshot', 'update', 'cancellation'

class OrderbookSnapshotCollector:
    """
    Collects orderbook snapshots at high frequency for analysis
    Detects large order cancellations and their market impact
    """

    def __init__(self, snapshot_interval_ms: int = 100,
                 retention_hours: int = 24,
                 storage_path: str = "data/orderbook_snapshots"):
        self.snapshot_interval_ms = snapshot_interval_ms
        self.retention_hours = retention_hours
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)

        # In-memory buffers
        self.snapshots = {}  # symbol -> list of snapshots
        self.last_sequences = {}  # symbol -> last sequence number
        self.cancellation_events = []  # List of detected cancellations

        # Performance tracking
        self.snapshots_collected = 0
        self.cancellations_detected = 0
        self.start_time = time.time()

        getcontext().prec = 28

    async def start_collection(self, symbols: List[str], websocket_url: str):
        """
        Start collecting snapshots for given symbols

        Args:
            symbols: List of symbols to track
            websocket_url: WebSocket URL for orderbook data
        """
        logger.info(f"Starting snapshot collection for {len(symbols)} symbols")

        # Initialize buffers for each symbol
        for symbol in symbols:
            self.snapshots[symbol] = []
            self.last_sequences[symbol] = 0

        # Connect to WebSocket and start collection
        try:
            async with websockets.connect(websocket_url) as ws:
                # Subscribe to orderbook channels
                subscribe_msg = {
                    "op": "subscribe",
                    "args": [
                        {"instType": "USDT-FUTURES", "channel": "books", "instId": symbol}
                        for symbol in symbols
                    ]
                }
                await ws.send(json.dumps(subscribe_msg))

                # Main collection loop
                collection_task = asyncio.create_task(
                    self._collect_loop(ws, symbols)
                )

                # Cleanup task
                cleanup_task = asyncio.create_task(
                    self._cleanup_loop()
                )

                # Wait for tasks
                await asyncio.gather(collection_task, cleanup_task)

        except Exception as e:
            logger.error(f"Error in snapshot collection: {e}")
            raise

    async def _collect_loop(self, websocket, symbols: List[str]):
        """Main collection loop"""
        last_snapshot_time = {}

        while True:
            try:
                # Receive message
                message = await websocket.recv()
                data = json.loads(message)

                # Process orderbook updates
                if data.get('event') == 'update' or 'data' in data:
                    for item in data.get('data', []):
                        symbol = item.get('instId')
                        if symbol in symbols:
                            # Check if it's time for a snapshot
                            current_time = time.time()
                            if (symbol not in last_snapshot_time or
                                current_time - last_snapshot_time[symbol] >= self.snapshot_interval_ms / 1000):

                                # Create snapshot
                                snapshot = self._create_snapshot(item)
                                if snapshot:
                                    self._process_snapshot(snapshot)
                                    last_snapshot_time[symbol] = current_time

            except Exception as e:
                logger.error(f"Error processing message: {e}")
                await asyncio.sleep(0.1)

    def _create_snapshot(self, orderbook_data: Dict[str, Any]) -> Optional[OrderbookSnapshot]:
        """Create snapshot from orderbook data"""
        try:
            symbol = orderbook_data.get('instId')
            if not symbol:
                return None

            # Extract bids and asks
            bids = orderbook_data.get('bids', [])
            asks = orderbook_data.get('asks', [])

            # Calculate checksum
            book_data = json.dumps({'bids': bids, 'asks': asks}, sort_keys=True)
            checksum = hashlib.md5(book_data.encode()).hexdigest()

            # Get sequence number
            sequence = orderbook_data.get('ts', int(time.time() * 1000))

            snapshot = OrderbookSnapshot(
                symbol=symbol,
                timestamp=time.time(),
                sequence=sequence,
                bids=bids,
                asks=asks,
                checksum=checksum,
                event_type='snapshot'
            )

            return snapshot

        except Exception as e:
            logger.error(f"Error creating snapshot: {e}")
            return None

    def _process_snapshot(self, snapshot: OrderbookSnapshot):
        """Process a new snapshot"""
        symbol = snapshot.symbol

        # Check for large changes (potential cancellations)
        if symbol in self.snapshots and self.snapshots[symbol]:
            last_snapshot = self.snapshots[symbol][-1]
            cancellation = self._detect_cancellation(last_snapshot, snapshot)
            if cancellation:
                self.cancellation_events.append(cancellation)
                self.cancellations_detected += 1
                logger.info(f"Cancellation detected: {cancellation}")

        # Store snapshot
        self.snapshots[symbol].append(snapshot)
        self.snapshots_collected += 1

        # Keep only recent snapshots in memory
        max_snapshots = int(self.retention_hours * 3600 * 1000 / self.snapshot_interval_ms)
        if len(self.snapshots[symbol]) > max_snapshots:
            self.snapshots[symbol] = self.snapshots[symbol][-max_snapshots:]

        # Periodically save to disk
        if self.snapshots_collected % 100 == 0:
            self._save_snapshot_to_disk(snapshot)

    def _detect_cancellation(self, prev: OrderbookSnapshot, curr: OrderbookSnapshot) -> Optional[Dict[str, Any]]:
        """
        Detect large order cancellations by comparing snapshots

        Args:
            prev: Previous snapshot
            curr: Current snapshot

        Returns:
            Cancellation event details if detected
        """
        # Calculate volume changes
        prev_bid_volume = sum(Decimal(str(bid[1])) for bid in prev.bids[:10])
        curr_bid_volume = sum(Decimal(str(bid[1])) for bid in curr.bids[:10])
        bid_volume_change = curr_bid_volume - prev_bid_volume

        prev_ask_volume = sum(Decimal(str(ask[1])) for ask in prev.asks[:10])
        curr_ask_volume = sum(Decimal(str(ask[1])) for ask in curr.asks[:10])
        ask_volume_change = curr_ask_volume - prev_ask_volume

        # Check for large volume decrease (cancellation)
        cancellation_threshold = Decimal('1000000')  # $1M threshold

        if bid_volume_change < -cancellation_threshold:
            return {
                'symbol': curr.symbol,
                'timestamp': curr.timestamp,
                'type': 'BID_CANCELLATION',
                'volume_change': float(bid_volume_change),
                'volume_change_percent': float(bid_volume_change / prev_bid_volume * 100),
                'price_impact': self._calculate_price_impact(prev.bids, curr.bids),
                'sequence_before': prev.sequence,
                'sequence_after': curr.sequence
            }

        if ask_volume_change < -cancellation_threshold:
            return {
                'symbol': curr.symbol,
                'timestamp': curr.timestamp,
                'type': 'ASK_CANCELLATION',
                'volume_change': float(ask_volume_change),
                'volume_change_percent': float(ask_volume_change / prev_ask_volume * 100),
                'price_impact': self._calculate_price_impact(prev.asks, curr.asks, is_bid=False),
                'sequence_before': prev.sequence,
                'sequence_after': curr.sequence
            }

        return None

    def _calculate_price_impact(self, prev_side: List[List[str]],
                               curr_side: List[List[str]], is_bid: bool = True) -> float:
        """Calculate price impact of volume change"""
        if not prev_side or not curr_side:
            return 0.0

        prev_price = Decimal(str(prev_side[0][0]))
        curr_price = Decimal(str(curr_side[0][0]))

        price_change = curr_price - prev_price
        price_change_percent = float(price_change / prev_price * 100)

        return price_change_percent

    async def _cleanup_loop(self):
        """Periodic cleanup of old snapshots"""
        while True:
            try:
                await asyncio.sleep(3600)  # Run every hour

                # Remove old snapshots
                cutoff_time = time.time() - (self.retention_hours * 3600)

                for symbol in list(self.snapshots.keys()):
                    self.snapshots[symbol] = [
                        s for s in self.snapshots[symbol]
                        if s.timestamp > cutoff_time
                    ]

                # Clean up old files
                self._cleanup_old_files()

                logger.info("Cleanup completed")

            except Exception as e:
                logger.error(f"Error during cleanup: {e}")

    def _save_snapshot_to_disk(self, snapshot: OrderbookSnapshot):
        """Save snapshot to compressed file"""
        try:
            # Create filename with timestamp
            dt = datetime.fromtimestamp(snapshot.timestamp)
            filename = f"{snapshot.symbol}_{dt.strftime('%Y%m%d_%H')}.json.gz"
            filepath = self.storage_path / filename

            # Load existing data or create new
            try:
                with gzip.open(filepath, 'rt') as f:
                    data = json.load(f)
            except:
                data = {'snapshots': [], 'cancellations': []}

            # Add snapshot
            data['snapshots'].append(asdict(snapshot))

            # Save compressed
            with gzip.open(filepath, 'wt') as f:
                json.dump(data, f)

        except Exception as e:
            logger.error(f"Error saving snapshot: {e}")

    def _cleanup_old_files(self):
        """Remove old snapshot files"""
        cutoff_time = datetime.now() - timedelta(hours=self.retention_hours)

        for file_path in self.storage_path.glob("*.json.gz"):
            try:
                # Extract timestamp from filename
                parts = file_path.stem.split('_')
                if len(parts) >= 3:
                    file_time = datetime.strptime(f"{parts[1]}_{parts[2]}", '%Y%m%d_%H')
                    if file_time < cutoff_time:
                        file_path.unlink()
            except Exception as e:
                logger.error(f"Error deleting file {file_path}: {e}")

    def get_cancellation_analysis(self, symbol: str, hours: int = 1) -> Dict[str, Any]:
        """
        Analyze cancellation events for a symbol

        Args:
            symbol: Trading symbol
            hours: Analysis window in hours

        Returns:
            Analysis results
        """
        cutoff_time = time.time() - (hours * 3600)

        # Filter cancellations
        symbol_cancellations = [
            c for c in self.cancellation_events
            if c['symbol'] == symbol and c['timestamp'] > cutoff_time
        ]

        if not symbol_cancellations:
            return {
                'symbol': symbol,
                'cancellations_count': 0,
                'avg_volume_change': 0,
                'max_volume_change': 0,
                'price_impact_avg': 0,
                'cancellation_rate': 0
            }

        # Calculate metrics
        total_volume_change = sum(abs(c['volume_change']) for c in symbol_cancellations)
        avg_volume_change = total_volume_change / len(symbol_cancellations)
        max_volume_change = max(abs(c['volume_change']) for c in symbol_cancellations)

        price_impacts = [abs(c['price_impact']) for c in symbol_cancellations if c['price_impact']]
        avg_price_impact = sum(price_impacts) / len(price_impacts) if price_impacts else 0

        # Calculate cancellation rate per hour
        cancellation_rate = len(symbol_cancellations) / hours

        return {
            'symbol': symbol,
            'cancellations_count': len(symbol_cancellations),
            'avg_volume_change': avg_volume_change,
            'max_volume_change': max_volume_change,
            'price_impact_avg': avg_price_impact,
            'cancellation_rate': cancellation_rate,
            'cancellations': symbol_cancellations
        }

    def get_performance_stats(self) -> Dict[str, Any]:
        """Get collection performance statistics"""
        runtime = time.time() - self.start_time
        snapshots_per_second = self.snapshots_collected / runtime if runtime > 0 else 0

        return {
            'runtime_hours': runtime / 3600,
            'snapshots_collected': self.snapshots_collected,
            'cancellations_detected': self.cancellations_detected,
            'snapshots_per_second': snapshots_per_second,
            'avg_memory_mb': self._estimate_memory_usage(),
            'disk_usage_gb': self._estimate_disk_usage()
        }

    def _estimate_memory_usage(self) -> float:
        """Estimate memory usage in MB"""
        total_snapshots = sum(len(snaps) for snaps in self.snapshots.values())
        # Rough estimate: each snapshot ~10KB
        return (total_snapshots * 10) / 1024

    def _estimate_disk_usage(self) -> float:
        """Estimate disk usage in GB"""
        total_size = 0
        for file_path in self.storage_path.glob("*.json.gz"):
            total_size += file_path.stat().st_size
        return total_size / (1024 ** 3)


# Integration with main trading system
async def start_snapshot_collection(symbols: List[str]) -> OrderbookSnapshotCollector:
    """
    Start orderbook snapshot collection

    Args:
        symbols: List of symbols to track

    Returns:
        Snapshot collector instance
    """
    collector = OrderbookSnapshotCollector(
        snapshot_interval_ms=100,  # 100ms intervals
        retention_hours=24
    )

    # Start collection in background
    collection_task = asyncio.create_task(
        collector.start_collection(symbols, "wss://ws.bitget.com/v2/ws/public")
    )

    return collector
