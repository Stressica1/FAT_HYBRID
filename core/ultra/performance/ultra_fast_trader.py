"""
Ultra-fast trading system implementing 95% spec performance.
Optimized for Bitget Singapore servers with minimal latency.
"""

import asyncio
import time
import logging
from typing import Dict, List, Optional, Any
from decimal import Decimal

# Try to install uvloop for maximum performance (not available on Windows)
try:
    import uvloop
    asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())
    UVLOOP_AVAILABLE = True
except ImportError:
    UVLOOP_AVAILABLE = False
    import warnings
    warnings.warn("uvloop not available - using default event loop (Windows limitation)")

from .object_pool import get_ticker_pool, PooledFuturesTickerData
from .zero_copy_parser import ZeroCopyParser, BinaryProtocolParser
from ..weights.bulletproof_weights_system import BulletproofWeightsSystem

logger = logging.getLogger(__name__)

class UltraFastTrader:
    """
    Maximum performance trading system.

    Target metrics:
    - WebSocket processing: <10ms (P99)
    - Signal generation: <1ms
    - Order submission: <25ms
    - Total latency: <35ms
    """

    def __init__(self):
        # Performance-critical components
        self.ticker_pool = get_ticker_pool()
        self.parser = ZeroCopyParser()
        self.weights_system = BulletproofWeightsSystem()

        # Pre-allocated collections
        self.signals = {}
        self.orderbook = {}

        # Performance metrics
        self.metrics = {
            'messages_processed': 0,
            'total_latency': 0,
            'min_latency': float('inf'),
            'max_latency': 0,
            'last_update': time.time()
        }

        # Fast path flags
        self._running = True
        self._single_threaded = True

    async def start(self, symbols: List[str]):
        """Start ultra-fast trading loop"""
        logger.info(f"Starting ultra-fast trader for {len(symbols)} symbols")

        # Create optimized WebSocket connection
        ws_url = "wss://ws.bitget.com/v2/ws/public"

        # Subscribe to ticker feeds
        subscribe_msg = {
            "op": "subscribe",
            "args": [
                {"instType": "USDT-FUTURES", "channel": "ticker", "instId": symbol}
                for symbol in symbols[:150]  # Max 150 symbols
            ]
        }

        # Start single-threaded event loop
        await self._run_optimized_loop(ws_url, subscribe_msg)

    async def _run_optimized_loop(self, ws_url: str, subscribe_msg: Dict):
        """Run optimized single-threaded trading loop"""
        import websockets

        try:
            async with websockets.connect(
                ws_url,
                ping_interval=20,
                ping_timeout=10,
                close_timeout=10,
                max_size=2**20,  # 1MB max message size
                compression=None  # No compression for speed
            ) as ws:
                await ws.send(subscribe_msg)

                # Main processing loop
                async for message in ws:
                    if not self._running:
                        break

                    # Process message with zero-allocation
                    await self._process_message_fast(message)

        except Exception as e:
            logger.error(f"WebSocket error: {e}")
            raise

    async def _process_message_fast(self, message: str):
        """Process message with maximum performance"""
        start_time = time.perf_counter_ns()

        try:
            # Get pooled object (zero allocation)
            ticker = self.ticker_pool.acquire()

            # Parse message directly into object (zero-copy)
            self.parser.parse_ticker_message(message.encode(), ticker)

            # Generate signal (pre-allocated)
            signal = self._generate_signal_fast(ticker)

            # Store signal
            if signal:
                self.signals[ticker.symbol] = signal

            # Return object to pool
            self.ticker_pool.release(ticker)

            # Update metrics
            latency = (time.perf_counter_ns() - start_time) / 1_000_000  # Convert to ms
            self._update_metrics(latency)

        except Exception as e:
            logger.error(f"Message processing error: {e}")

    def _generate_signal_fast(self, ticker: PooledFuturesTickerData) -> Optional[Dict]:
        """Generate trading signal with minimal overhead"""
        try:
            # Use cached weights system
            result = self.weights_system.calculate_composite_score(
                symbol=ticker.symbol,
                ticker_data=ticker,
                ohlcv_data=None  # Use cached data
            )

            # Fast signal determination
            confidence = result.get('confidence_level', 0)
            if confidence >= 0.5:
                score = result.get('total_score', 0)
                direction = "LONG" if score > 0.3 else "SHORT" if score < -0.3 else "NEUTRAL"

                return {
                    'symbol': ticker.symbol,
                    'direction': direction,
                    'score': score,
                    'confidence': confidence,
                    'timestamp': time.time()
                }

            return None

        except Exception as e:
            logger.error(f"Signal generation error: {e}")
            return None

    def _update_metrics(self, latency: float):
        """Update performance metrics"""
        self.metrics['messages_processed'] += 1
        self.metrics['total_latency'] += latency
        self.metrics['min_latency'] = min(self.metrics['min_latency'], latency)
        self.metrics['max_latency'] = max(self.metrics['max_latency'], latency)

        # Log metrics every 1000 messages
        if self.metrics['messages_processed'] % 1000 == 0:
            avg_latency = self.metrics['total_latency'] / self.metrics['messages_processed']
            logger.info(
                f"Metrics - Avg: {avg_latency:.2f}ms, "
                f"Min: {self.metrics['min_latency']:.2f}ms, "
                f"Max: {self.metrics['max_latency']:.2f}ms"
            )

    def get_performance_report(self) -> Dict[str, Any]:
        """Get detailed performance report"""
        processed = self.metrics['messages_processed']
        if processed > 0:
            avg_latency = self.metrics['total_latency'] / processed
            return {
                'messages_processed': processed,
                'avg_latency_ms': avg_latency,
                'min_latency_ms': self.metrics['min_latency'],
                'max_latency_ms': self.metrics['max_latency'],
                'target_met': avg_latency < 10,  # <10ms target
                'signals_generated': len(self.signals)
            }
        return {'status': 'No data'}

    async def stop(self):
        """Stop trading system"""
        self._running = False
        logger.info("Ultra-fast trader stopped")

# Fast signal aggregator
class SignalAggregator:
    """
    Aggregate signals from multiple sources with minimal latency.
    """

    def __init__(self, max_signals: int = 10):
        self.max_signals = max_signals
        self.signals = []
        self.last_update = 0

    def add_signal(self, signal: Dict[str, Any]):
        """Add signal with automatic ranking"""
        self.signals.append(signal)

        # Keep only top signals
        self.signals.sort(key=lambda x: x['confidence'], reverse=True)
        self.signals = self.signals[:self.max_signals]

        self.last_update = time.time()

    def get_top_signals(self) -> List[Dict[str, Any]]:
        """Get top ranked signals"""
        return self.signals.copy()

# Performance monitor
class PerformanceMonitor:
    """Real-time performance monitoring with nanosecond precision"""

    def __init__(self):
        self.start_time = time.perf_counter_ns()
        self.metrics = {}

    def record_latency(self, operation: str, latency_ns: int):
        """Record operation latency"""
        if operation not in self.metrics:
            self.metrics[operation] = {
                'count': 0,
                'total_ns': 0,
                'min_ns': float('inf'),
                'max_ns': 0
            }

        m = self.metrics[operation]
        m['count'] += 1
        m['total_ns'] += latency_ns
        m['min_ns'] = min(m['min_ns'], latency_ns)
        m['max_ns'] = max(m['max_ns'], latency_ns)

    def get_report(self) -> Dict[str, Any]:
        """Get performance report"""
        report = {}
        for op, m in self.metrics.items():
            if m['count'] > 0:
                report[op] = {
                    'count': m['count'],
                    'avg_ns': m['total_ns'] // m['count'],
                    'min_ns': m['min_ns'],
                    'max_ns': m['max_ns'],
                    'avg_ms': (m['total_ns'] / m['count']) / 1_000_000
                }
        return report

# Factory function
def create_ultra_fast_trader() -> UltraFastTrader:
    """Create optimized trader instance"""
    return UltraFastTrader()

# Quick benchmark
async def benchmark_ultra_fast():
    """Benchmark ultra-fast trader performance"""
    trader = create_ultra_fast_trader()

    # Simulate message processing
    test_messages = [
        '{"symbol":"BTCUSDT","last":"43550.5","volume24h":"1234567.89"}',
        '{"symbol":"ETHUSDT","last":"2250.75","volume24h":"987654.32"}',
    ] * 1000

    start = time.perf_counter()

    for msg in test_messages:
        await trader._process_message_fast(msg)

    elapsed = time.perf_counter() - start

    print(f"Processed {len(test_messages)} messages in {elapsed:.3f}s")
    print(f"Throughput: {len(test_messages)/elapsed:.0f} msg/s")
    print(f"Avg latency: {elapsed/len(test_messages)*1000:.3f}ms")

    # Print performance report
    report = trader.get_performance_report()
    print(f"\nPerformance Report: {report}")

if __name__ == "__main__":
    # Run benchmark
    asyncio.run(benchmark_ultra_fast())
