"""
Microprice Divergence Analysis Module
Implements real-time microprice calculation and divergence detection
"""

import asyncio
import time
from decimal import Decimal, getcontext
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)

@dataclass
class MicropriceMetrics:
    """Microprice divergence metrics"""
    symbol: str
    mid_price: Decimal
    microprice: Decimal
    divergence_bps: Decimal
    divergence_percent: Decimal
    bid_weighted_price: Decimal
    ask_weighted_price: Decimal
    bid_volume: Decimal
    ask_volume: Decimal
    timestamp: float
    signal_strength: Decimal  # 0-1, higher = stronger divergence

class MicropriceDivergenceAnalyzer:
    """
    Analyzes microprice divergence for predictive trading signals

    Microprice = volume-weighted mid price
    Divergence from mid price indicates order flow imbalance
    """

    def __init__(self, min_volume_threshold: Decimal = Decimal('10000')):
        self.min_volume_threshold = min_volume_threshold
        self.divergence_history = {}  # Track divergence over time
        getcontext().prec = 28

    def calculate_microprice(self, orderbook: Dict[str, Any]) -> MicropriceMetrics:
        """
        Calculate microprice and divergence from orderbook data

        Args:
            orderbook: Orderbook with bids and asks
                      Format: {'bids': [[price, qty], ...], 'asks': [[price, qty], ...]}

        Returns:
            MicropriceMetrics with calculated values
        """
        start_time = time.time()

        try:
            bids = orderbook.get('bids', [])
            asks = orderbook.get('asks', [])

            if not bids or not asks:
                return self._empty_metrics(orderbook.get('symbol', 'UNKNOWN'))

            # Get best bid and ask
            best_bid = Decimal(str(bids[0][0]))
            best_ask = Decimal(str(asks[0][0]))
            mid_price = (best_bid + best_ask) / Decimal('2')

            # Calculate volume-weighted prices
            bid_weighted_price, bid_volume = self._calculate_weighted_price(bids, is_bid=True)
            ask_weighted_price, ask_volume = self._calculate_weighted_price(asks, is_bid=False)

            # Calculate microprice (weighted average of bid and ask weighted prices)
            total_volume = bid_volume + ask_volume
            if total_volume == 0:
                microprice = mid_price
            else:
                microprice = (bid_weighted_price * bid_volume + ask_weighted_price * ask_volume) / total_volume

            # Calculate divergence
            divergence = microprice - mid_price
            divergence_bps = (divergence / mid_price) * Decimal('10000')  # Basis points
            divergence_percent = (divergence / mid_price) * Decimal('100')

            # Calculate signal strength (0-1 scale)
            signal_strength = self._calculate_signal_strength(divergence_bps, total_volume)

            metrics = MicropriceMetrics(
                symbol=orderbook.get('symbol', 'UNKNOWN'),
                mid_price=mid_price,
                microprice=microprice,
                divergence_bps=divergence_bps,
                divergence_percent=divergence_percent,
                bid_weighted_price=bid_weighted_price,
                ask_weighted_price=ask_weighted_price,
                bid_volume=bid_volume,
                ask_volume=ask_volume,
                timestamp=time.time(),
                signal_strength=signal_strength
            )

            # Store in history for trend analysis
            self._store_divergence_history(metrics)

            calculation_time = (time.time() - start_time) * 1000
            logger.debug(f"Microprice calculated for {metrics.symbol} in {calculation_time:.2f}ms")

            return metrics

        except Exception as e:
            logger.error(f"Error calculating microprice: {e}")
            return self._empty_metrics(orderbook.get('symbol', 'UNKNOWN'))

    def _calculate_weighted_price(self, side: List[List[str]], is_bid: bool) -> Tuple[Decimal, Decimal]:
        """
        Calculate volume-weighted average price for one side

        Args:
            side: List of [price, quantity] pairs
            is_bid: True for bids, False for asks

        Returns:
            Tuple of (weighted_price, total_volume)
        """
        total_value = Decimal('0')
        total_volume = Decimal('0')

        for level in side[:10]:  # Use top 10 levels
            price = Decimal(str(level[0]))
            volume = Decimal(str(level[1]))

            total_value += price * volume
            total_volume += volume

        if total_volume == 0:
            return Decimal('0'), Decimal('0')

        return total_value / total_volume, total_volume

    def _calculate_signal_strength(self, divergence_bps: Decimal, volume: Decimal) -> Decimal:
        """
        Calculate signal strength based on divergence magnitude and volume

        Args:
            divergence_bps: Divergence in basis points
            volume: Total volume at top levels

        Returns:
            Signal strength between 0 and 1
        """
        # Volume threshold filter
        if volume < self.min_volume_threshold:
            return Decimal('0')

        # Divergence strength (stronger divergence = stronger signal)
        abs_divergence = abs(divergence_bps)

        # Normalize divergence (typical range: 0-10 bps)
        divergence_strength = min(abs_divergence / Decimal('10'), Decimal('1'))

        # Volume factor (higher volume = more reliable)
        volume_factor = min(volume / self.min_volume_threshold / Decimal('10'), Decimal('1'))

        # Combine factors
        signal_strength = divergence_strength * volume_factor

        return min(signal_strength, Decimal('1'))

    def _store_divergence_history(self, metrics: MicropriceMetrics):
        """Store divergence metrics for trend analysis"""
        symbol = metrics.symbol

        if symbol not in self.divergence_history:
            self.divergence_history[symbol] = []

        self.divergence_history[symbol].append(metrics)

        # Keep only last 1000 entries per symbol
        if len(self.divergence_history[symbol]) > 1000:
            self.divergence_history[symbol] = self.divergence_history[symbol][-1000:]

    def _empty_metrics(self, symbol: str) -> MicropriceMetrics:
        """Return empty metrics for error cases"""
        return MicropriceMetrics(
            symbol=symbol,
            mid_price=Decimal('0'),
            microprice=Decimal('0'),
            divergence_bps=Decimal('0'),
            divergence_percent=Decimal('0'),
            bid_weighted_price=Decimal('0'),
            ask_weighted_price=Decimal('0'),
            bid_volume=Decimal('0'),
            ask_volume=Decimal('0'),
            timestamp=time.time(),
            signal_strength=Decimal('0')
        )

    def get_divergence_signal(self, symbol: str, threshold_bps: Decimal = Decimal('2')) -> Dict[str, Any]:
        """
        Get trading signal based on microprice divergence

        Args:
            symbol: Trading symbol
            threshold_bps: Minimum divergence threshold in basis points

        Returns:
            Signal dictionary with direction and strength
        """
        if symbol not in self.divergence_history or not self.divergence_history[symbol]:
            return {'direction': 'NEUTRAL', 'strength': 0, 'confidence': 0}

        latest = self.divergence_history[symbol][-1]

        # Check if divergence exceeds threshold
        if abs(latest.divergence_bps) < threshold_bps:
            return {'direction': 'NEUTRAL', 'strength': 0, 'confidence': 0}

        # Determine direction
        if latest.divergence_bps > 0:
            direction = 'LONG'  # Microprice above mid price = buying pressure
        else:
            direction = 'SHORT'  # Microprice below mid price = selling pressure

        # Calculate confidence based on signal strength
        confidence = float(latest.signal_strength)

        return {
            'direction': direction,
            'strength': float(latest.signal_strength),
            'confidence': confidence,
            'divergence_bps': float(latest.divergence_bps),
            'timestamp': latest.timestamp
        }

    def get_divergence_trend(self, symbol: str, periods: int = 10) -> Dict[str, Any]:
        """
        Analyze divergence trend over recent periods

        Args:
            symbol: Trading symbol
            periods: Number of recent periods to analyze

        Returns:
            Trend analysis dictionary
        """
        if symbol not in self.divergence_history:
            return {'trend': 'NEUTRAL', 'momentum': 0}

        history = self.divergence_history[symbol][-periods:]

        if len(history) < 2:
            return {'trend': 'NEUTRAL', 'momentum': 0}

        # Calculate trend
        divergences = [m.divergence_bps for m in history]
        recent_avg = sum(divergences[-5:]) / min(5, len(divergences))
        older_avg = sum(divergences[:-5]) / max(1, len(divergences) - 5)

        momentum = recent_avg - older_avg

        if momentum > Decimal('0.5'):
            trend = 'INCREASING'
        elif momentum < Decimal('-0.5'):
            trend = 'DECREASING'
        else:
            trend = 'STABLE'

        return {
            'trend': trend,
            'momentum': float(momentum),
            'recent_divergence': float(recent_avg),
            'older_divergence': float(older_avg)
        }


# Integration with main trading system
async def analyze_microprice_divergence(orderbook_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Async wrapper for microprice analysis

    Args:
        orderbook_data: Orderbook data from WebSocket

    Returns:
        Analysis results for trading decisions
    """
    analyzer = MicropriceDivergenceAnalyzer()
    metrics = analyzer.calculate_microprice(orderbook_data)
    signal = analyzer.get_divergence_signal(metrics.symbol)
    trend = analyzer.get_divergence_trend(metrics.symbol)

    return {
        'microprice_metrics': metrics,
        'signal': signal,
        'trend': trend,
        'analysis_time': time.time()
    }
