#!/usr/bin/env python3
"""
L2 Orderbook Manager - Professional Grade Market Data
Real-time L2 orderbook with WebSocket integration for institutional trading
"""

import asyncio
import json
import time
import numpy as np
from typing import Dict, List, Optional, Tuple, Callable
from dataclasses import dataclass, field
from decimal import Decimal, getcontext
from collections import deque
import logging
import websockets
from datetime import datetime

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
    """Complete orderbook snapshot"""
    symbol: str
    bids: List[OrderBookLevel] = field(default_factory=list)
    asks: List[OrderBookLevel] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)
    sequence: int = 0

    @property
    def spread(self) -> Decimal:
        """Get bid-ask spread"""
        if not self.bids or not self.asks:
            return Decimal('0')
        return self.asks[0].price - self.bids[0].price

    @property
    def spread_pct(self) -> float:
        """Get spread as percentage"""
        if not self.bids or not self.asks:
            return 0.0
        mid_price = (self.bids[0].price + self.asks[0].price) / 2
        return float((self.spread / mid_price) * 100)

    @property
    def mid_price(self) -> Decimal:
        """Get mid price"""
        if not self.bids or not self.asks:
            return Decimal('0')
        return (self.bids[0].price + self.asks[0].price) / 2

    @property
    def weighted_bid_price(self) -> Decimal:
        """Get volume-weighted bid price (top 5 levels)"""
        if not self.bids:
            return Decimal('0')

        total_qty = sum(level.quantity for level in self.bids[:5])
        if total_qty == 0:
            return self.bids[0].price

        weighted_sum = sum(level.price * level.quantity for level in self.bids[:5])
        return weighted_sum / total_qty

    @property
    def weighted_ask_price(self) -> Decimal:
        """Get volume-weighted ask price (top 5 levels)"""
        if not self.asks:
            return Decimal('0')

        total_qty = sum(level.quantity for level in self.asks[:5])
        if total_qty == 0:
            return self.asks[0].price

        weighted_sum = sum(level.price * level.quantity for level in self.asks[:5])
        return weighted_sum / total_qty

    def get_vwap(self, side: str, depth: int = 10) -> Decimal:
        """Calculate VWAP for specified depth"""
        levels = self.bids if side == 'bid' else self.asks
        if not levels:
            return Decimal('0')

        levels = levels[:depth]
        total_qty = sum(level.quantity for level in levels)
        if total_qty == 0:
            return levels[0].price

        weighted_sum = sum(level.price * level.quantity for level in levels)
        return weighted_sum / total_qty

class L2OrderBookManager:
    """
    Professional L2 orderbook manager with real-time updates
    """

    def __init__(self, symbols: List[str], max_depth: int = 20):
        self.symbols = symbols
        self.max_depth = max_depth
        self.orderbooks: Dict[str, OrderBookSnapshot] = {}
        self.callbacks: List[Callable] = []
        self.ws = None
        self.running = False

        # Bitget WebSocket URL
        self.ws_url = "wss://ws.bitget.com/v2/ws/public"

        # Metrics tracking
        self.last_update = {}
        self.update_counts = {}

    def add_callback(self, callback: Callable):
        """Add callback for orderbook updates"""
        self.callbacks.append(callback)

    def remove_callback(self, callback: Callable):
        """Remove callback"""
        if callback in self.callbacks:
            self.callbacks.remove(callback)

    async def connect(self):
        """Connect to Bitget WebSocket"""
        logger.info(f"🔌 Connecting to L2 orderbook feed for {len(self.symbols)} symbols")

        try:
            self.ws = await websockets.connect(
                self.ws_url,
                ping_interval=20,
                ping_timeout=10,
                close_timeout=10
            )

            # Subscribe to orderbook for all symbols
            await self._subscribe_orderbooks()

            # Start message handler
            asyncio.create_task(self._message_handler())

            self.running = True
            logger.info("✅ Connected to L2 orderbook feed")

        except Exception as e:
            logger.error(f"❌ Failed to connect to orderbook feed: {e}")
            raise

    async def _subscribe_orderbooks(self):
        """Subscribe to orderbook updates"""
        # Subscribe to books5 (5-level orderbook)
        for symbol in self.symbols:
            subscribe_msg = {
                "op": "subscribe",
                "args": [{
                    "instType": "USDT-FUTURES",
                    "channel": "books5",
                    "instId": symbol
                }]
            }

            await self.ws.send(json.dumps(subscribe_msg))
            logger.info(f"📊 Subscribed to orderbook for {symbol}")

            # Small delay to avoid rate limiting
            await asyncio.sleep(0.1)

    async def _message_handler(self):
        """Handle WebSocket messages"""
        while self.running:
            try:
                message = await asyncio.wait_for(self.ws.recv(), timeout=30)
                data = json.loads(message)

                if "data" in data:
                    await self._process_orderbook_update(data)
                elif "event" in data:
                    # Handle events (e.g., subscriptions)
                    logger.debug(f"📡 Event: {data}")

            except asyncio.TimeoutError:
                logger.warning("⚠️ WebSocket timeout, attempting reconnect...")
                await self._reconnect()
            except Exception as e:
                logger.error(f"❌ Error processing orderbook message: {e}")
                await asyncio.sleep(1)

    async def _process_orderbook_update(self, data: Dict):
        """Process orderbook update"""
        try:
            channel = data.get("arg", {}).get("channel")
            symbol = data.get("arg", {}).get("instId")

            if channel != "books5" or symbol not in self.symbols:
                return

            book_data = data["data"][0]  # Bitget returns array

            # Parse bids and asks
            bids = []
            asks = []

            # Bitget format: [price, quantity, ...]
            for item in book_data.get("bids", []):
                if len(item) >= 2:
                    bids.append(OrderBookLevel(
                        price=item[0],
                        quantity=item[1]
                    ))

            for item in book_data.get("asks", []):
                if len(item) >= 2:
                    asks.append(OrderBookLevel(
                        price=item[0],
                        quantity=item[1]
                    ))

            # Create snapshot
            snapshot = OrderBookSnapshot(
                symbol=symbol,
                bids=bids[:self.max_depth],
                asks=asks[:self.max_depth],
                timestamp=float(book_data.get("ts", time.time() * 1000)) / 1000,
                sequence=int(book_data.get("checksum", 0))
            )

            # Update orderbook
            self.orderbooks[symbol] = snapshot

            # Update metrics
            self.last_update[symbol] = time.time()
            self.update_counts[symbol] = self.update_counts.get(symbol, 0) + 1

            # Notify callbacks
            for callback in self.callbacks:
                try:
                    await callback(symbol, snapshot)
                except Exception as e:
                    logger.error(f"❌ Callback error: {e}")

        except Exception as e:
            logger.error(f"❌ Error processing orderbook update: {e}")

    async def _reconnect(self):
        """Reconnect to WebSocket"""
        logger.info("🔄 Attempting to reconnect...")
        try:
            if self.ws:
                await self.ws.close()
            await self.connect()
        except Exception as e:
            logger.error(f"❌ Reconnect failed: {e}")
            await asyncio.sleep(5)

    def get_orderbook(self, symbol: str) -> Optional[OrderBookSnapshot]:
        """Get current orderbook for symbol"""
        return self.orderbooks.get(symbol)

    def get_spread(self, symbol: str) -> Tuple[Decimal, float]:
        """Get spread for symbol"""
        book = self.orderbooks.get(symbol)
        if not book:
            return Decimal('0'), 0.0
        return book.spread, book.spread_pct

    def get_market_depth(self, symbol: str, side: str, depth: int = 10) -> Decimal:
        """Get market depth (cumulative volume)"""
        book = self.orderbooks.get(symbol)
        if not book:
            return Decimal('0')

        levels = book.bids if side == 'bid' else book.asks
        levels = levels[:depth]

        return sum(level.quantity for level in levels)

    def get_liquidity_score(self, symbol: str) -> float:
        """Calculate liquidity score based on orderbook depth"""
        book = self.orderbooks.get(symbol)
        if not book:
            return 0.0

        # Calculate total volume in top 10 levels
        bid_volume = sum(level.quantity * level.price for level in book.bids[:10])
        ask_volume = sum(level.quantity * level.price for level in book.asks[:10])
        total_volume = float(bid_volume + ask_volume)

        # Normalize to 0-1 scale (logarithmic)
        if total_volume <= 0:
            return 0.0

        # Score based on volume: $100k = 0.5, $1M = 0.8, $10M = 1.0
        if total_volume < 100000:
            return total_volume / 200000
        elif total_volume < 1000000:
            return 0.5 + (total_volume - 100000) / 2250000
        else:
            return 0.8 + min(0.2, np.log10(total_volume / 1000000) / 2)

    def get_order_imbalance(self, symbol: str, depth: int = 5) -> float:
        """Calculate order imbalance (-1 to 1)"""
        book = self.orderbooks.get(symbol)
        if not book:
            return 0.0

        bid_volume = sum(level.quantity for level in book.bids[:depth])
        ask_volume = sum(level.quantity for level in book.asks[:depth])

        if bid_volume + ask_volume == 0:
            return 0.0

        return float((bid_volume - ask_volume) / (bid_volume + ask_volume))

    async def disconnect(self):
        """Disconnect from WebSocket"""
        self.running = False
        if self.ws:
            await self.ws.close()
        logger.info("🔌 Disconnected from orderbook feed")

    def get_status(self) -> Dict:
        """Get connection status and metrics"""
        return {
            "connected": self.running,
            "symbols": len(self.symbols),
            "orderbooks": len(self.orderbooks),
            "last_updates": self.last_update,
            "update_counts": self.update_counts
        }


class OrderBookAnalyzer:
    """
    Advanced orderbook analysis for trading decisions
    """

    @staticmethod
    def detect_large_orders(book: OrderBookSnapshot, threshold: float = 100000) -> List[Dict]:
        """Detect large orders above threshold USD value"""
        large_orders = []

        # Check bids
        for i, level in enumerate(book.bids):
            usd_value = float(level.price * level.quantity)
            if usd_value >= threshold:
                large_orders.append({
                    "side": "bid",
                    "level": i,
                    "price": float(level.price),
                    "quantity": float(level.quantity),
                    "usd_value": usd_value
                })

        # Check asks
        for i, level in enumerate(book.asks):
            usd_value = float(level.price * level.quantity)
            if usd_value >= threshold:
                large_orders.append({
                    "side": "ask",
                    "level": i,
                    "price": float(level.price),
                    "quantity": float(level.quantity),
                    "usd_value": usd_value
                })

        return large_orders

    @staticmethod
    def calculate_vwap_deviation(book: OrderBookSnapshot, current_price: Decimal) -> float:
        """Calculate deviation from VWAP"""
        bid_vwap = book.get_vwap('bid', 10)
        ask_vwap = book.get_vwap('ask', 10)
        mid_vwap = (bid_vwap + ask_vwap) / 2

        if mid_vwap == 0:
            return 0.0

        return float(((current_price - mid_vwap) / mid_vwap) * 100)

    @staticmethod
    def detect_spoofing(book: OrderBookSnapshot) -> Dict:
        """Detect potential spoofing (large orders that disappear)"""
        # This would require historical orderbook data
        # For now, return basic analysis
        return {
            "potential_spoof": False,
            "analysis": "Requires historical data tracking"
        }

    @staticmethod
    def get_optimal_order_size(book: OrderBookSnapshot, side: str,
                             max_slippage_pct: float = 0.1) -> Decimal:
        """Calculate optimal order size to minimize slippage"""
        levels = book.bids if side == "sell" else book.asks

        if not levels:
            return Decimal('0')

        # Calculate cumulative quantity until slippage threshold
        base_price = levels[0].price
        max_price = base_price * (1 + Decimal(str(max_slippage_pct / 100)))

        total_qty = Decimal('0')
        for level in levels:
            if side == "sell" and level.price >= max_price:
                break
            elif side == "buy" and level.price <= max_price:
                break
            total_qty += level.quantity

        return total_qty
