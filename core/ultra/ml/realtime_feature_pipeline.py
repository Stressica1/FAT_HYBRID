#!/usr/bin/env python3
"""
Real-time Feature Pipeline
═══════════════════════════════════════════════════════════════════════════════
Connects to live Bitget orderbook data and extracts institutional-grade features
for real-time TP/SL prediction.

This pipeline:
1. Subscribes to live orderbook updates via WebSocket
2. Maintains rolling windows of trade and orderbook data
3. Calculates microstructure features in real-time
4. Provides feature updates to the TP/SL predictor
"""

import asyncio
import logging
import numpy as np
import time
from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Optional, Callable, Any

import websockets
import json

from src.ultra.ml.market_microstructure_features import (
    MicrostructureFeatureExtractor,
    TradeData,
    OrderBookSnapshot,
)

logger = logging.getLogger(__name__)


@dataclass
class FeatureUpdate:
    """Container for feature updates."""

    symbol: str
    timestamp: float
    features: Dict[str, Any]
    prediction_ready: bool


class BitgetWebSocketClient:
    """WebSocket client for real-time Bitget data."""

    def __init__(self):
        self.ws_url = "wss://ws.bitget.com/spot/v1/stream"
        self.ws = None
        self.subscribed_symbols = set()
        self.callbacks: Dict[str, List[Callable]] = {
            "orderbook": [],
            "trade": [],
            "error": [],
        }

    async def connect(self):
        """Connect to Bitget WebSocket."""
        try:
            self.ws = await websockets.connect(self.ws_url)
            logger.info("✅ Connected to Bitget WebSocket")

            # Start message handler
            asyncio.create_task(self._message_handler())

        except Exception as e:
            logger.error(f"❌ WebSocket connection failed: {e}")
            raise

    async def subscribe_orderbook(self, symbol: str, callback: Callable):
        """Subscribe to orderbook updates."""
        if not self.ws:
            await self.connect()

        if symbol not in self.subscribed_symbols:
            subscribe_msg = {
                "op": "subscribe",
                "args": [{"instType": "SPOT", "channel": "books", "instId": symbol}],
            }

            await self.ws.send(json.dumps(subscribe_msg))
            self.subscribed_symbols.add(symbol)
            logger.info(f"📊 Subscribed to orderbook for {symbol}")

        self.callbacks["orderbook"].append(callback)

    async def subscribe_trades(self, symbol: str, callback: Callable):
        """Subscribe to trade updates."""
        if not self.ws:
            await self.connect()

        if symbol not in self.subscribed_symbols:
            subscribe_msg = {
                "op": "subscribe",
                "args": [{"instType": "SPOT", "channel": "trades", "instId": symbol}],
            }

            await self.ws.send(json.dumps(subscribe_msg))
            self.subscribed_symbols.add(symbol)
            logger.info(f"📈 Subscribed to trades for {symbol}")

        self.callbacks["trade"].append(callback)

    async def _message_handler(self):
        """Handle incoming WebSocket messages."""
        try:
            async for message in self.ws:
                data = json.loads(message)

                if "data" in data:
                    channel = data.get("arg", {}).get("channel")

                    if channel == "books":
                        for callback in self.callbacks["orderbook"]:
                            await callback(data)
                    elif channel == "trades":
                        for callback in self.callbacks["trade"]:
                            await callback(data)

        except websockets.exceptions.ConnectionClosed:
            logger.warning("⚠️ WebSocket connection closed")
            # Auto-reconnect
            await self.connect()
        except Exception as e:
            logger.error(f"❌ Message handler error: {e}")
            for callback in self.callbacks["error"]:
                await callback(e)

    async def close(self):
        """Close WebSocket connection."""
        if self.ws:
            await self.ws.close()
            logger.info("🔌 WebSocket connection closed")


class RealtimeFeaturePipeline:
    """
    Real-time feature extraction pipeline for TP/SL prediction.
    """

    def __init__(self, symbols: List[str]):
        self.symbols = symbols
        self.ws_client = BitgetWebSocketClient()
        self.feature_extractor = MicrostructureFeatureExtractor()

        # Data storage
        self.orderbooks: Dict[str, OrderBookSnapshot] = {}
        self.recent_trades: Dict[str, deque] = {
            symbol: deque(maxlen=100) for symbol in symbols
        }

        # Feature update callbacks
        self.feature_callbacks: List[Callable[[FeatureUpdate], None]] = []

        # State tracking
        self.is_running = False
        self.last_update_time = 0.0

    async def start(self):
        """Start the real-time pipeline."""
        if self.is_running:
            logger.warning("⚠️ Pipeline already running")
            return

        logger.info(f"🚀 Starting real-time feature pipeline for {self.symbols}")

        # Connect to WebSocket
        await self.ws_client.connect()

        # Subscribe to data feeds
        for symbol in self.symbols:
            await self.ws_client.subscribe_orderbook(
                symbol, self._handle_orderbook_update
            )
            await self.ws_client.subscribe_trades(symbol, self._handle_trade_update)

        self.is_running = True

        # Start feature calculation loop
        asyncio.create_task(self._feature_calculation_loop())

    async def stop(self):
        """Stop the pipeline."""
        self.is_running = False
        await self.ws_client.close()
        logger.info("🛑 Real-time feature pipeline stopped")

    def add_feature_callback(self, callback: Callable[[FeatureUpdate], None]):
        """Add callback for feature updates."""
        self.feature_callbacks.append(callback)

    async def _handle_orderbook_update(self, data: Dict):
        """Handle orderbook update from WebSocket."""
        try:
            symbol = data["arg"]["instId"]
            book_data = data["data"][0]  # Bitget returns array

            # Parse orderbook
            bids = [(float(b[0]), float(b[1])) for b in book_data["bids"]]
            asks = [(float(a[0]), float(a[1])) for a in book_data["asks"]]

            # Create snapshot
            snapshot = OrderBookSnapshot(bids=bids, asks=asks, timestamp=time.time())

            self.orderbooks[symbol] = snapshot

        except Exception as e:
            logger.error(f"❌ Orderbook update error: {e}")

    async def _handle_trade_update(self, data: Dict):
        """Handle trade update from WebSocket."""
        try:
            symbol = data["arg"]["instId"]
            trades_data = data["data"]

            for trade in trades_data:
                trade_data = TradeData(
                    price=float(trade["price"]),
                    volume=float(trade["size"]),
                    timestamp=time.time(),
                    side=trade.get("side"),  # May not be available
                )

                self.recent_trades[symbol].append(trade_data)

        except Exception as e:
            logger.error(f"❌ Trade update error: {e}")

    async def _feature_calculation_loop(self):
        """Main loop for calculating features."""
        while self.is_running:
            try:
                current_time = time.time()

                # Calculate features every second
                if current_time - self.last_update_time >= 1.0:
                    for symbol in self.symbols:
                        if symbol in self.orderbooks and self.recent_trades[symbol]:
                            # Extract features
                            features = self.feature_extractor.extract_features(
                                orderbook=self.orderbooks[symbol],
                                recent_trades=list(self.recent_trades[symbol]),
                            )

                            if features:
                                # Create update
                                update = FeatureUpdate(
                                    symbol=symbol,
                                    timestamp=current_time,
                                    features=features,
                                    prediction_ready=True,
                                )

                                # Notify callbacks
                                for callback in self.feature_callbacks:
                                    try:
                                        callback(update)
                                    except Exception as e:
                                        logger.error(f"❌ Callback error: {e}")

                    self.last_update_time = current_time

                await asyncio.sleep(0.1)  # 100ms check interval

            except Exception as e:
                logger.error(f"❌ Feature calculation error: {e}")
                await asyncio.sleep(1)  # Wait before retry

    def get_current_features(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Get current features for a symbol."""
        if symbol not in self.orderbooks or not self.recent_trades[symbol]:
            return None

        return self.feature_extractor.extract_features(
            orderbook=self.orderbooks[symbol],
            recent_trades=list(self.recent_trades[symbol]),
        )


class FeatureBuffer:
    """
    Buffers features for training data collection.
    """

    def __init__(self, max_size: int = 10000):
        self.max_size = max_size
        self.buffer: deque = deque(maxlen=max_size)

    def add_features(self, features: Dict[str, Any], symbol: str):
        """Add features to buffer."""
        self.buffer.append(
            {"features": features, "symbol": symbol, "timestamp": time.time()}
        )

    def get_training_data(self, symbol: Optional[str] = None) -> List[Dict]:
        """Get buffered features for training."""
        if symbol:
            return [item for item in self.buffer if item["symbol"] == symbol]
        return list(self.buffer)

    def clear(self):
        """Clear the buffer."""
        self.buffer.clear()

    def save_to_file(self, filepath: str):
        """Save buffer to file."""
        import pickle

        with open(filepath, "wb") as f:
            pickle.dump(list(self.buffer), f)

        logger.info(f"💾 Saved {len(self.buffer)} feature samples to {filepath}")


# Example usage
async def main():
    """Example of using the real-time feature pipeline."""

    # Create pipeline for BTC and ETH
    pipeline = RealtimeFeaturePipeline(["BTCUSDT", "ETHUSDT"])

    # Create feature buffer for training data
    buffer = FeatureBuffer()

    # Add callback to collect features
    def feature_collector(update: FeatureUpdate):
        buffer.add_features(update.features, update.symbol)
        logger.info(f"📊 Features for {update.symbol}: {len(update.features)} features")

    pipeline.add_feature_callback(feature_collector)

    # Start pipeline
    await pipeline.start()

    try:
        # Run for 5 minutes to collect data
        logger.info("⏳ Collecting features for 5 minutes...")
        await asyncio.sleep(300)

        # Save collected data
        buffer.save_to_file("training_features.pkl")

    finally:
        await pipeline.stop()


if __name__ == "__main__":
    asyncio.run(main())
