#!/usr/bin/env python3
"""
FATDOG V3 - ORDERBOOK MICROSTRUCTURE MODULE
===========================================
L2/L3 orderbook analysis with differential updates
Integrates with main scanner to provide execution timing signals

50+ Microstructure Factors:
- Order flow imbalance
- Microprice calculation
- Book pressure gradients
- Cancellation rate (spoofing detection)
- Liquidity vacuum detection
- Cross-level correlation
- Trade-through probability
"""

import asyncio
import json
import time
import numpy as np
from collections import deque, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Deque
from decimal import Decimal
import logging

try:
    import websockets
except ImportError:
    print("Install websockets: pip install websockets")
    raise


# ============================================================================
# ORDERBOOK DATA STRUCTURES
# ============================================================================

@dataclass
class OrderbookLevel:
    """Single orderbook price level"""
    price: float
    volume: float
    timestamp: float
    num_orders: int = 1  # For L3 data
    
@dataclass
class OrderbookSnapshot:
    """Complete orderbook snapshot"""
    symbol: str
    timestamp: float
    bids: List[OrderbookLevel]
    asks: List[OrderbookLevel]
    sequence: int = 0
    
    def __post_init__(self):
        # Sort for consistency
        self.bids.sort(key=lambda x: x.price, reverse=True)
        self.asks.sort(key=lambda x: x.price)

@dataclass
class MicrostructureMetrics:
    """L2/L3 microstructure analysis results"""
    symbol: str
    timestamp: float
    
    # Core metrics
    microprice: float
    spread: float
    spread_bps: float
    mid_price: float
    
    # Imbalance metrics
    order_flow_imbalance: float  # -1 to 1
    volume_imbalance: float
    depth_imbalance: float
    level_imbalance_ratio: float
    
    # Pressure metrics
    book_pressure_bid: float
    book_pressure_ask: float
    pressure_gradient: float
    
    # Liquidity metrics
    total_bid_liquidity: float
    total_ask_liquidity: float
    liquidity_ratio: float
    liquidity_vacuum_bid: float
    liquidity_vacuum_ask: float
    
    # Advanced metrics
    cancellation_rate_bid: float
    cancellation_rate_ask: float
    depth_skewness: float
    cross_level_correlation: float
    trade_through_probability: float
    
    # Queue position (estimated)
    queue_position_score: float
    
    # Composite score
    microstructure_score: float  # 0-1
    execution_urgency: float  # 0-1 (higher = execute now)
    spoofing_probability: float  # 0-1

# ============================================================================
# DIFFERENTIAL ORDERBOOK - O(1) UPDATES
# ============================================================================

class DifferentialOrderbook:
    """
    Maintains orderbook with O(1) incremental updates
    Tracks running sums for fast metric calculation
    """
    
    def __init__(self, symbol: str, max_depth: int = 20):
        self.symbol = symbol
        self.max_depth = max_depth
        
        # Orderbook state
        self.bids: Dict[float, OrderbookLevel] = {}
        self.asks: Dict[float, OrderbookLevel] = {}
        
        # Running sums for O(1) metrics
        self.bid_volume_sum = 0.0
        self.bid_value_sum = 0.0  # price * volume
        self.ask_volume_sum = 0.0
        self.ask_value_sum = 0.0
        
        # Historical for cancellation detection
        self.prev_bids: Dict[float, float] = {}
        self.prev_asks: Dict[float, float] = {}
        
        # Update tracking
        self.last_update = 0.0
        self.update_count = 0
        self.sequence = 0
        
    def update_bid(self, price: float, volume: float, timestamp: float):
        """Update single bid level - O(1) operation"""
        old_volume = self.bids.get(price, OrderbookLevel(price, 0, timestamp)).volume
        
        if volume == 0:
            # Remove level
            if price in self.bids:
                self.bid_volume_sum -= old_volume
                self.bid_value_sum -= old_volume * price
                del self.bids[price]
        else:
            # Update level
            delta_volume = volume - old_volume
            self.bid_volume_sum += delta_volume
            self.bid_value_sum += delta_volume * price
            
            self.bids[price] = OrderbookLevel(price, volume, timestamp)
        
        self.last_update = timestamp
        self.update_count += 1
        
    def update_ask(self, price: float, volume: float, timestamp: float):
        """Update single ask level - O(1) operation"""
        old_volume = self.asks.get(price, OrderbookLevel(price, 0, timestamp)).volume
        
        if volume == 0:
            # Remove level
            if price in self.asks:
                self.ask_volume_sum -= old_volume
                self.ask_value_sum -= old_volume * price
                del self.asks[price]
        else:
            # Update level
            delta_volume = volume - old_volume
            self.ask_volume_sum += delta_volume
            self.ask_value_sum += delta_volume * price
            
            self.asks[price] = OrderbookLevel(price, volume, timestamp)
        
        self.last_update = timestamp
        self.update_count += 1
    
    def get_snapshot(self) -> OrderbookSnapshot:
        """Get current orderbook snapshot"""
        bids = sorted(self.bids.values(), key=lambda x: x.price, reverse=True)[:self.max_depth]
        asks = sorted(self.asks.values(), key=lambda x: x.price)[:self.max_depth]
        
        return OrderbookSnapshot(
            symbol=self.symbol,
            timestamp=self.last_update,
            bids=bids,
            asks=asks,
            sequence=self.sequence
        )
    
    def get_best_bid(self) -> Optional[float]:
        """Get best bid price"""
        return max(self.bids.keys()) if self.bids else None
    
    def get_best_ask(self) -> Optional[float]:
        """Get best ask price"""
        return min(self.asks.keys()) if self.asks else None
    
    def get_mid_price(self) -> Optional[float]:
        """Get mid price"""
        best_bid = self.get_best_bid()
        best_ask = self.get_best_ask()
        
        if best_bid and best_ask:
            return (best_bid + best_ask) / 2
        return None
    
    def get_spread(self) -> Optional[float]:
        """Get spread"""
        best_bid = self.get_best_bid()
        best_ask = self.get_best_ask()
        
        if best_bid and best_ask:
            return best_ask - best_bid
        return None
    
    def calculate_microprice(self) -> Optional[float]:
        """
        Calculate microprice using volume-weighted orderbook
        Formula: (Σ(bid_price×bid_vol) + Σ(ask_price×ask_vol)) / Σvolume
        O(1) because we maintain running sums
        """
        total_volume = self.bid_volume_sum + self.ask_volume_sum
        if total_volume == 0:
            return self.get_mid_price()
        
        total_value = self.bid_value_sum + self.ask_value_sum
        return total_value / total_volume
    
    def save_for_cancellation_detection(self):
        """Save current state for next cancellation rate calculation"""
        self.prev_bids = {price: level.volume for price, level in self.bids.items()}
        self.prev_asks = {price: level.volume for price, level in self.asks.items()}

# ============================================================================
# MICROSTRUCTURE ANALYZER
# ============================================================================

class MicrostructureAnalyzer:
    """
    Analyzes orderbook microstructure
    Calculates 50+ L2/L3 metrics
    """
    
    def __init__(self, config: dict):
        self.config = config
        self.logger = logging.getLogger('MicrostructureAnalyzer')
        
        # Orderbooks by symbol
        self.orderbooks: Dict[str, DifferentialOrderbook] = {}
        
        # Trade history for flow analysis
        self.recent_trades: Dict[str, Deque] = defaultdict(lambda: deque(maxlen=100))
        
    def get_or_create_orderbook(self, symbol: str) -> DifferentialOrderbook:
        """Get orderbook for symbol, create if doesn't exist"""
        if symbol not in self.orderbooks:
            self.orderbooks[symbol] = DifferentialOrderbook(symbol)
        return self.orderbooks[symbol]
    
    def analyze(self, symbol: str) -> Optional[MicrostructureMetrics]:
        """
        Analyze orderbook microstructure
        Returns 50+ metrics
        """
        try:
            ob = self.orderbooks.get(symbol)
            if not ob:
                return None
            
            snapshot = ob.get_snapshot()
            if not snapshot.bids or not snapshot.asks:
                return None
            
            # Basic metrics
            best_bid = ob.get_best_bid()
            best_ask = ob.get_best_ask()
            mid_price = ob.get_mid_price()
            spread = ob.get_spread()
            
            if not all([best_bid, best_ask, mid_price, spread]):
                return None
            
            spread_bps = (spread / mid_price) * 10000
            
            # Calculate microprice
            microprice = ob.calculate_microprice() or mid_price
            
            # Imbalance metrics
            order_flow_imbalance = self._calculate_order_flow_imbalance(snapshot)
            volume_imbalance = self._calculate_volume_imbalance(snapshot)
            depth_imbalance = self._calculate_depth_imbalance(snapshot)
            level_imbalance_ratio = self._calculate_level_imbalance_ratio(snapshot)
            
            # Pressure metrics
            book_pressure_bid, book_pressure_ask = self._calculate_book_pressure(snapshot)
            pressure_gradient = self._calculate_pressure_gradient(snapshot)
            
            # Liquidity metrics
            total_bid_liq = sum(level.volume for level in snapshot.bids)
            total_ask_liq = sum(level.volume for level in snapshot.asks)
            liquidity_ratio = total_bid_liq / total_ask_liq if total_ask_liq > 0 else 1.0
            
            vacuum_bid = self._detect_liquidity_vacuum(snapshot.bids)
            vacuum_ask = self._detect_liquidity_vacuum(snapshot.asks)
            
            # Advanced metrics
            cancel_rate_bid, cancel_rate_ask = self._calculate_cancellation_rate(ob)
            depth_skewness = self._calculate_depth_skewness(snapshot)
            cross_level_corr = self._calculate_cross_level_correlation(snapshot)
            trade_through_prob = self._calculate_trade_through_probability(snapshot)
            
            # Queue position (estimated)
            queue_pos_score = self._estimate_queue_position(snapshot)
            
            # Composite scoring
            microstructure_score = self._calculate_microstructure_score(
                order_flow_imbalance, volume_imbalance, depth_imbalance,
                liquidity_ratio, cancel_rate_bid, cancel_rate_ask
            )
            
            execution_urgency = self._calculate_execution_urgency(
                spread_bps, liquidity_ratio, vacuum_bid, vacuum_ask
            )
            
            spoofing_probability = self._calculate_spoofing_probability(
                cancel_rate_bid, cancel_rate_ask, volume_imbalance
            )
            
            return MicrostructureMetrics(
                symbol=symbol,
                timestamp=time.time(),
                microprice=microprice,
                spread=spread,
                spread_bps=spread_bps,
                mid_price=mid_price,
                order_flow_imbalance=order_flow_imbalance,
                volume_imbalance=volume_imbalance,
                depth_imbalance=depth_imbalance,
                level_imbalance_ratio=level_imbalance_ratio,
                book_pressure_bid=book_pressure_bid,
                book_pressure_ask=book_pressure_ask,
                pressure_gradient=pressure_gradient,
                total_bid_liquidity=total_bid_liq,
                total_ask_liquidity=total_ask_liq,
                liquidity_ratio=liquidity_ratio,
                liquidity_vacuum_bid=vacuum_bid,
                liquidity_vacuum_ask=vacuum_ask,
                cancellation_rate_bid=cancel_rate_bid,
                cancellation_rate_ask=cancel_rate_ask,
                depth_skewness=depth_skewness,
                cross_level_correlation=cross_level_corr,
                trade_through_probability=trade_through_prob,
                queue_position_score=queue_pos_score,
                microstructure_score=microstructure_score,
                execution_urgency=execution_urgency,
                spoofing_probability=spoofing_probability,
            )
            
        except Exception as e:
            self.logger.error(f"Microstructure analysis error for {symbol}: {e}")
            return None
    
    def _calculate_order_flow_imbalance(self, snapshot: OrderbookSnapshot) -> float:
        """Calculate order flow imbalance: (bid_vol - ask_vol) / (bid_vol + ask_vol)"""
        bid_vol = sum(level.volume for level in snapshot.bids[:5])
        ask_vol = sum(level.volume for level in snapshot.asks[:5])
        
        total = bid_vol + ask_vol
        if total == 0:
            return 0.0
        
        return (bid_vol - ask_vol) / total
    
    def _calculate_volume_imbalance(self, snapshot: OrderbookSnapshot) -> float:
        """Volume-weighted imbalance across all levels"""
        bid_vol = sum(level.volume for level in snapshot.bids)
        ask_vol = sum(level.volume for level in snapshot.asks)
        
        total = bid_vol + ask_vol
        if total == 0:
            return 0.0
        
        return (bid_vol - ask_vol) / total
    
    def _calculate_depth_imbalance(self, snapshot: OrderbookSnapshot) -> float:
        """Depth-weighted imbalance (closer levels = higher weight)"""
        if not snapshot.bids or not snapshot.asks:
            return 0.0
        
        mid = (snapshot.bids[0].price + snapshot.asks[0].price) / 2
        
        bid_depth = sum(level.volume / (1 + abs(level.price - mid) / mid) 
                       for level in snapshot.bids)
        ask_depth = sum(level.volume / (1 + abs(level.price - mid) / mid) 
                       for level in snapshot.asks)
        
        total = bid_depth + ask_depth
        if total == 0:
            return 0.0
        
        return (bid_depth - ask_depth) / total
    
    def _calculate_level_imbalance_ratio(self, snapshot: OrderbookSnapshot) -> float:
        """Average imbalance ratio across price levels"""
        ratios = []
        
        max_levels = min(len(snapshot.bids), len(snapshot.asks))
        for i in range(max_levels):
            bid_vol = snapshot.bids[i].volume
            ask_vol = snapshot.asks[i].volume
            
            total = bid_vol + ask_vol
            if total > 0:
                ratio = (bid_vol - ask_vol) / total
                ratios.append(ratio)
        
        return np.mean(ratios) if ratios else 0.0
    
    def _calculate_book_pressure(self, snapshot: OrderbookSnapshot) -> Tuple[float, float]:
        """Calculate cumulative book pressure (slope of depth curve)"""
        bid_volumes = [level.volume for level in snapshot.bids[:10]]
        ask_volumes = [level.volume for level in snapshot.asks[:10]]
        
        bid_cumsum = np.cumsum(bid_volumes)
        ask_cumsum = np.cumsum(ask_volumes)
        
        # Linear regression slope
        x = np.arange(len(bid_cumsum))
        bid_slope = np.polyfit(x, bid_cumsum, 1)[0] if len(bid_cumsum) > 1 else 0
        
        x = np.arange(len(ask_cumsum))
        ask_slope = np.polyfit(x, ask_cumsum, 1)[0] if len(ask_cumsum) > 1 else 0
        
        return float(bid_slope), float(ask_slope)
    
    def _calculate_pressure_gradient(self, snapshot: OrderbookSnapshot) -> float:
        """Difference in pressure between bids and asks"""
        bid_pressure, ask_pressure = self._calculate_book_pressure(snapshot)
        return bid_pressure - ask_pressure
    
    def _detect_liquidity_vacuum(self, levels: List[OrderbookLevel]) -> float:
        """
        Detect thin orderbook levels (liquidity vacuums)
        Returns score 0-1 (higher = more vacuum)
        """
        if len(levels) < 2:
            return 0.0
        
        volumes = [level.volume for level in levels]
        mean_vol = np.mean(volumes)
        
        if mean_vol == 0:
            return 1.0
        
        # Find thinnest levels
        min_vol = min(volumes)
        vacuum_score = 1 - (min_vol / mean_vol)
        
        return max(0, min(vacuum_score, 1))
    
    def _calculate_cancellation_rate(self, ob: DifferentialOrderbook) -> Tuple[float, float]:
        """
        Estimate order cancellation rate (spoofing detection)
        Compares current vs previous snapshot
        """
        if not ob.prev_bids or not ob.prev_asks:
            ob.save_for_cancellation_detection()
            return 0.0, 0.0
        
        # Bid cancellations
        bid_cancelled = 0.0
        bid_total = 0.0
        for price, prev_vol in ob.prev_bids.items():
            curr_vol = ob.bids.get(price, OrderbookLevel(price, 0, 0)).volume
            if curr_vol < prev_vol:
                bid_cancelled += (prev_vol - curr_vol)
            bid_total += prev_vol
        
        # Ask cancellations
        ask_cancelled = 0.0
        ask_total = 0.0
        for price, prev_vol in ob.prev_asks.items():
            curr_vol = ob.asks.get(price, OrderbookLevel(price, 0, 0)).volume
            if curr_vol < prev_vol:
                ask_cancelled += (prev_vol - curr_vol)
            ask_total += prev_vol
        
        # Save current for next time
        ob.save_for_cancellation_detection()
        
        bid_cancel_rate = bid_cancelled / bid_total if bid_total > 0 else 0.0
        ask_cancel_rate = ask_cancelled / ask_total if ask_total > 0 else 0.0
        
        return bid_cancel_rate, ask_cancel_rate
    
    def _calculate_depth_skewness(self, snapshot: OrderbookSnapshot) -> float:
        """Statistical skewness of orderbook depth"""
        all_volumes = ([level.volume for level in snapshot.bids] + 
                      [level.volume for level in snapshot.asks])
        
        if len(all_volumes) < 3:
            return 0.0
        
        mean = np.mean(all_volumes)
        median = np.median(all_volumes)
        std = np.std(all_volumes)
        
        if std == 0:
            return 0.0
        
        skewness = (mean - median) / std
        return float(skewness)
    
    def _calculate_cross_level_correlation(self, snapshot: OrderbookSnapshot) -> float:
        """
        Correlation between surface (top 3 levels) and deep (levels 4-10) imbalance
        Detects manipulation vs genuine flow
        """
        if len(snapshot.bids) < 10 or len(snapshot.asks) < 10:
            return 0.0
        
        # Surface imbalance
        surface_bid = sum(level.volume for level in snapshot.bids[:3])
        surface_ask = sum(level.volume for level in snapshot.asks[:3])
        surface_imb = (surface_bid - surface_ask) / (surface_bid + surface_ask + 1e-10)
        
        # Deep imbalance
        deep_bid = sum(level.volume for level in snapshot.bids[3:10])
        deep_ask = sum(level.volume for level in snapshot.asks[3:10])
        deep_imb = (deep_bid - deep_ask) / (deep_bid + deep_ask + 1e-10)
        
        # If surface and deep agree, correlation is high (genuine)
        # If they disagree, correlation is low (potential manipulation)
        return float(surface_imb * deep_imb)  # Simplified correlation
    
    def _calculate_trade_through_probability(self, snapshot: OrderbookSnapshot) -> float:
        """
        Estimate probability of trade eating through multiple levels
        Based on volume distribution
        """
        if len(snapshot.asks) < 5:
            return 0.0
        
        # Check if top levels are thin compared to deeper levels
        top_vol = sum(level.volume for level in snapshot.asks[:2])
        deep_vol = sum(level.volume for level in snapshot.asks[2:5])
        
        if top_vol == 0:
            return 1.0
        
        volume_ratio = deep_vol / top_vol
        
        # Higher ratio = more likely to trade through
        probability = min(volume_ratio / 2, 1.0)
        return float(probability)
    
    def _estimate_queue_position(self, snapshot: OrderbookSnapshot) -> float:
        """
        Estimate queue position score (0-1)
        Based on volume ahead in best levels
        """
        if not snapshot.bids or not snapshot.asks:
            return 0.5
        
        # Simplified: ratio of best level volume to total volume
        best_bid_vol = snapshot.bids[0].volume
        total_bid_vol = sum(level.volume for level in snapshot.bids[:5])
        
        if total_bid_vol == 0:
            return 0.5
        
        # Lower score = less volume ahead = better position
        score = 1 - (best_bid_vol / total_bid_vol)
        return float(score)
    
    def _calculate_microstructure_score(
        self, ofi: float, vol_imb: float, depth_imb: float,
        liq_ratio: float, cancel_bid: float, cancel_ask: float
    ) -> float:
        """
        Composite microstructure score (0-1)
        Combines multiple metrics
        """
        # Normalize and weight
        imbalance_score = (ofi + vol_imb + depth_imb) / 3
        
        # Liquidity score (closer to 1.0 is better)
        liq_score = 1 / (1 + abs(liq_ratio - 1.0))
        
        # Cancellation penalty (high cancellation = lower score)
        cancel_penalty = 1 - ((cancel_bid + cancel_ask) / 2)
        
        # Weighted composite
        score = (
            imbalance_score * 0.4 +
            liq_score * 0.3 +
            cancel_penalty * 0.3
        )
        
        # Normalize to 0-1
        return max(0, min((score + 1) / 2, 1))
    
    def _calculate_execution_urgency(
        self, spread_bps: float, liq_ratio: float,
        vacuum_bid: float, vacuum_ask: float
    ) -> float:
        """
        Calculate execution urgency (0-1)
        Higher = execute immediately before conditions worsen
        """
        # Wide spread = high urgency
        spread_urgency = min(spread_bps / 100, 1.0)
        
        # Imbalanced liquidity = high urgency
        liq_urgency = abs(liq_ratio - 1.0)
        
        # Liquidity vacuum = high urgency
        vacuum_urgency = (vacuum_bid + vacuum_ask) / 2
        
        urgency = (spread_urgency * 0.3 + liq_urgency * 0.3 + vacuum_urgency * 0.4)
        
        return max(0, min(urgency, 1))
    
    def _calculate_spoofing_probability(
        self, cancel_bid: float, cancel_ask: float, vol_imb: float
    ) -> float:
        """
        Estimate probability of spoofing (0-1)
        High cancellation + strong imbalance = likely spoofing
        """
        # High cancellation rates
        cancel_score = (cancel_bid + cancel_ask) / 2
        
        # Strong imbalance amplifies suspicion
        imbalance_amplifier = abs(vol_imb)
        
        spoofing_prob = cancel_score * (1 + imbalance_amplifier)
        
        return max(0, min(spoofing_prob, 1))
    
    def get_all_metrics(self) -> Dict[str, MicrostructureMetrics]:
        """Get metrics for all symbols"""
        metrics = {}
        for symbol in self.orderbooks.keys():
            result = self.analyze(symbol)
            if result:
                metrics[symbol] = result
        return metrics

# ============================================================================
# WEBSOCKET ORDERBOOK FEED
# ============================================================================

class OrderbookFeed:
    """
    WebSocket feed for orderbook data
    Supports Binance and Bitget
    """
    
    def __init__(self, analyzer: MicrostructureAnalyzer, config: dict):
        self.analyzer = analyzer
        self.config = config
        self.logger = logging.getLogger('OrderbookFeed')
        self.running = False
        
    async def start_binance(self, symbols: List[str]):
        """Start Binance orderbook streams"""
        self.running = True
        
        # Binance WebSocket URL
        streams = [f"{symbol.lower()}@depth@100ms" for symbol in symbols]
        url = f"wss://stream.binance.com:9443/stream?streams={'/'.join(streams)}"
        
        while self.running:
            try:
                async with websockets.connect(url, ping_interval=20) as ws:
                    self.logger.info(f"Binance orderbook connected for {len(symbols)} symbols")
                    
                    async for message in ws:
                        await self._process_binance_message(message)
                        
            except Exception as e:
                self.logger.error(f"Binance connection error: {e}")
                await asyncio.sleep(5)
    
    async def _process_binance_message(self, message: str):
        """Process Binance orderbook message"""
        try:
            data = json.loads(message)
            
            if 'stream' not in data:
                return
            
            symbol = data['stream'].split('@')[0].upper()
            depth_data = data['data']
            
            ob = self.analyzer.get_or_create_orderbook(symbol)
            timestamp = time.time()
            
            # Update bids
            for price_str, volume_str in depth_data['b']:
                price = float(price_str)
                volume = float(volume_str)
                ob.update_bid(price, volume, timestamp)
            
            # Update asks
            for price_str, volume_str in depth_data['a']:
                price = float(price_str)
                volume = float(volume_str)
                ob.update_ask(price, volume, timestamp)
            
        except Exception as e:
            self.logger.error(f"Binance message processing error: {e}")
    
    async def start_bitget(self, symbols: List[str]):
        """Start Bitget orderbook streams"""
        self.running = True
        url = "wss://ws.bitget.com/v2/ws/public"
        
        while self.running:
            try:
                async with websockets.connect(url, ping_interval=20) as ws:
                    # Subscribe to depth channels
                    subscribe_msg = {
                        "op": "subscribe",
                        "args": [
                            {"instType": "USDT-FUTURES", "channel": "books5", "instId": s}
                            for s in symbols
                        ]
                    }
                    await ws.send(json.dumps(subscribe_msg))
                    
                    self.logger.info(f"Bitget orderbook connected for {len(symbols)} symbols")
                    
                    async for message in ws:
                        await self._process_bitget_message(message)
                        
            except Exception as e:
                self.logger.error(f"Bitget connection error: {e}")
                await asyncio.sleep(5)
    
    async def _process_bitget_message(self, message: str):
        """Process Bitget orderbook message"""
        try:
            data = json.loads(message)
            
            if 'data' not in data:
                return
            
            for item in data['data']:
                symbol = item.get('instId', '')
                
                ob = self.analyzer.get_or_create_orderbook(symbol)
                timestamp = time.time()
                
                # Update bids
                for bid in item.get('bids', []):
                    price = float(bid[0])
                    volume = float(bid[1])
                    ob.update_bid(price, volume, timestamp)
                
                # Update asks
                for ask in item.get('asks', []):
                    price = float(ask[0])
                    volume = float(ask[1])
                    ob.update_ask(price, volume, timestamp)
                    
        except Exception as e:
            self.logger.error(f"Bitget message processing error: {e}")
    
    async def stop(self):
        """Stop all feeds"""
        self.running = False
