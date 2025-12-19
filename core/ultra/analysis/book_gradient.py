"""
Book Gradient Analysis Module
Calculates order book gradient and liquidity distribution for predictive signals
"""

import asyncio
import time
import numpy as np
from decimal import Decimal, getcontext
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)

@dataclass
class BookGradientMetrics:
    """Book gradient analysis metrics"""
    symbol: str
    bid_gradient: Decimal  # Price change per volume unit on bid side
    ask_gradient: Decimal  # Price change per volume unit on ask side
    gradient_imbalance: Decimal  # Difference between bid and ask gradients
    liquidity_score: Decimal  # Overall liquidity assessment (0-1)
    depth_ratio: Decimal  # Ratio of bid depth to ask depth
    spread_tightness: Decimal  # Spread as percentage of price
    volume_distribution: Dict[str, Any]  # Volume at different levels
    signal_strength: Decimal  # 0-1, higher = stronger signal
    timestamp: float

class BookGradientAnalyzer:
    """
    Analyzes order book gradients to identify liquidity imbalances
    and potential price movements
    """

    def __init__(self, depth_levels: int = 20):
        self.depth_levels = depth_levels
        self.gradient_history = {}
        getcontext().prec = 28

    def calculate_gradient(self, orderbook: Dict[str, Any]) -> BookGradientMetrics:
        """
        Calculate book gradient metrics from orderbook

        Args:
            orderbook: Orderbook with bids and asks

        Returns:
            BookGradientMetrics with calculated values
        """
        start_time = time.time()

        try:
            bids = orderbook.get('bids', [])
            asks = orderbook.get('asks', [])

            if not bids or not asks:
                return self._empty_metrics(orderbook.get('symbol', 'UNKNOWN'))

            # Calculate bid gradient (price slippage per volume)
            bid_gradient, bid_depth = self._calculate_side_gradient(bids, is_bid=True)

            # Calculate ask gradient
            ask_gradient, ask_depth = self._calculate_side_gradient(asks, is_bid=False)

            # Calculate gradient imbalance
            gradient_imbalance = bid_gradient - ask_gradient

            # Calculate liquidity score (inverse of average gradient)
            avg_gradient = (abs(bid_gradient) + abs(ask_gradient)) / 2
            liquidity_score = max(Decimal('1') - (avg_gradient * 1000), Decimal('0'))

            # Calculate depth ratio
            depth_ratio = bid_depth / ask_depth if ask_depth > 0 else Decimal('0')

            # Calculate spread tightness
            best_bid = Decimal(str(bids[0][0]))
            best_ask = Decimal(str(asks[0][0]))
            mid_price = (best_bid + best_ask) / 2
            spread = best_ask - best_bid
            spread_tightness = (spread / mid_price) * 100

            # Analyze volume distribution
            volume_distribution = self._analyze_volume_distribution(bids, asks)

            # Calculate signal strength
            signal_strength = self._calculate_gradient_signal(
                gradient_imbalance, depth_ratio, liquidity_score
            )

            metrics = BookGradientMetrics(
                symbol=orderbook.get('symbol', 'UNKNOWN'),
                bid_gradient=bid_gradient,
                ask_gradient=ask_gradient,
                gradient_imbalance=gradient_imbalance,
                liquidity_score=liquidity_score,
                depth_ratio=depth_ratio,
                spread_tightness=spread_tightness,
                volume_distribution=volume_distribution,
                signal_strength=signal_strength,
                timestamp=time.time()
            )

            # Store for trend analysis
            self._store_gradient_history(metrics)

            calculation_time = (time.time() - start_time) * 1000
            logger.debug(f"Book gradient calculated for {metrics.symbol} in {calculation_time:.2f}ms")

            return metrics

        except Exception as e:
            logger.error(f"Error calculating book gradient: {e}")
            return self._empty_metrics(orderbook.get('symbol', 'UNKNOWN'))

    def _calculate_side_gradient(self, side: List[List[str]], is_bid: bool) -> Tuple[Decimal, Decimal]:
        """
        Calculate gradient for one side of the book

        Args:
            side: List of [price, quantity] pairs
            is_bid: True for bids, False for asks

        Returns:
            Tuple of (gradient, total_depth)
        """
        if len(side) < 2:
            return Decimal('0'), Decimal('0')

        # Calculate cumulative volume and price changes
        volumes = []
        prices = []
        cumulative_volume = Decimal('0')

        for level in side[:self.depth_levels]:
            price = Decimal(str(level[0]))
            volume = Decimal(str(level[1]))
            cumulative_volume += volume
            volumes.append(float(cumulative_volume))
            prices.append(float(price))

        if len(volumes) < 2:
            return Decimal('0'), Decimal('0')

        # Calculate gradient using linear regression
        # Price change per unit of volume
        volumes_array = np.array(volumes)
        prices_array = np.array(prices)

        # Fit linear regression
        gradient = np.polyfit(volumes_array, prices_array, 1)[0]

        return Decimal(str(gradient)), Decimal(str(cumulative_volume))

    def _analyze_volume_distribution(self, bids: List[List[str]], asks: List[List[str]]) -> Dict[str, Any]:
        """
        Analyze how volume is distributed across price levels

        Returns:
            Dictionary with volume distribution metrics
        """
        # Calculate volume at different depth levels
        bid_volume_5 = sum(Decimal(str(level[1])) for level in bids[:5])
        bid_volume_10 = sum(Decimal(str(level[1])) for level in bids[:10])
        bid_volume_20 = sum(Decimal(str(level[1])) for level in bids[:20])

        ask_volume_5 = sum(Decimal(str(level[1])) for level in asks[:5])
        ask_volume_10 = sum(Decimal(str(level[1])) for level in asks[:10])
        ask_volume_20 = sum(Decimal(str(level[1])) for level in asks[:20])

        # Calculate concentration (how much volume is near the top)
        bid_concentration = bid_volume_5 / max(bid_volume_20, Decimal('1'))
        ask_concentration = ask_volume_5 / max(ask_volume_20, Decimal('1'))

        return {
            'bid_volume_5': float(bid_volume_5),
            'bid_volume_10': float(bid_volume_10),
            'bid_volume_20': float(bid_volume_20),
            'ask_volume_5': float(ask_volume_5),
            'ask_volume_10': float(ask_volume_10),
            'ask_volume_20': float(ask_volume_20),
            'bid_concentration': float(bid_concentration),
            'ask_concentration': float(ask_concentration),
            'volume_imbalance_5': float(bid_volume_5 - ask_volume_5),
            'volume_imbalance_10': float(bid_volume_10 - ask_volume_10),
            'volume_imbalance_20': float(bid_volume_20 - ask_volume_20)
        }

    def _calculate_gradient_signal(self, imbalance: Decimal, depth_ratio: Decimal,
                                 liquidity_score: Decimal) -> Decimal:
        """
        Calculate signal strength from gradient metrics

        Args:
            imbalance: Gradient imbalance
            depth_ratio: Bid to ask depth ratio
            liquidity_score: Overall liquidity score

        Returns:
            Signal strength between 0 and 1
        """
        # Imbalance signal (stronger imbalance = stronger signal)
        imbalance_signal = min(abs(imbalance) * 1000, Decimal('1'))

        # Depth ratio signal (extreme ratios indicate imbalance)
        depth_signal = Decimal('0')
        if depth_ratio > Decimal('1.5'):  # More bids than asks
            depth_signal = min((depth_ratio - Decimal('1')) / 2, Decimal('1'))
        elif depth_ratio < Decimal('0.67'):  # More asks than bids
            depth_signal = min((Decimal('1') - depth_ratio) / 2, Decimal('1'))

        # Liquidity filter (low liquidity = less reliable)
        liquidity_factor = liquidity_score

        # Combine signals
        combined_signal = (imbalance_signal * Decimal('0.5') +
                          depth_signal * Decimal('0.3') +
                          liquidity_factor * Decimal('0.2'))

        return min(combined_signal, Decimal('1'))

    def _store_gradient_history(self, metrics: BookGradientMetrics):
        """Store gradient metrics for trend analysis"""
        symbol = metrics.symbol

        if symbol not in self.gradient_history:
            self.gradient_history[symbol] = []

        self.gradient_history[symbol].append(metrics)

        # Keep only last 500 entries per symbol
        if len(self.gradient_history[symbol]) > 500:
            self.gradient_history[symbol] = self.gradient_history[symbol][-500:]

    def _empty_metrics(self, symbol: str) -> BookGradientMetrics:
        """Return empty metrics for error cases"""
        return BookGradientMetrics(
            symbol=symbol,
            bid_gradient=Decimal('0'),
            ask_gradient=Decimal('0'),
            gradient_imbalance=Decimal('0'),
            liquidity_score=Decimal('0'),
            depth_ratio=Decimal('0'),
            spread_tightness=Decimal('0'),
            volume_distribution={},
            signal_strength=Decimal('0'),
            timestamp=time.time()
        )

    def get_gradient_signal(self, symbol: str, min_liquidity: Decimal = Decimal('0.3')) -> Dict[str, Any]:
        """
        Get trading signal based on book gradient

        Args:
            symbol: Trading symbol
            min_liquidity: Minimum liquidity score required

        Returns:
            Signal dictionary with direction and strength
        """
        if symbol not in self.gradient_history or not self.gradient_history[symbol]:
            return {'direction': 'NEUTRAL', 'strength': 0, 'confidence': 0}

        latest = self.gradient_history[symbol][-1]

        # Liquidity filter
        if latest.liquidity_score < min_liquidity:
            return {'direction': 'NEUTRAL', 'strength': 0, 'confidence': 0}

        # Determine direction from gradient imbalance
        if latest.gradient_imbalance > Decimal('0.001'):
            # Bid gradient steeper = buying pressure
            direction = 'LONG'
        elif latest.gradient_imbalance < Decimal('-0.001'):
            # Ask gradient steeper = selling pressure
            direction = 'SHORT'
        else:
            direction = 'NEUTRAL'

        return {
            'direction': direction,
            'strength': float(latest.signal_strength),
            'confidence': float(latest.liquidity_score),
            'gradient_imbalance': float(latest.gradient_imbalance),
            'depth_ratio': float(latest.depth_ratio),
            'timestamp': latest.timestamp
        }


# Integration with main trading system
async def analyze_book_gradient(orderbook_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Async wrapper for book gradient analysis

    Args:
        orderbook_data: Orderbook data from WebSocket

    Returns:
        Analysis results for trading decisions
    """
    analyzer = BookGradientAnalyzer()
    metrics = analyzer.calculate_gradient(orderbook_data)
    signal = analyzer.get_gradient_signal(metrics.symbol)

    return {
        'gradient_metrics': metrics,
        'signal': signal,
        'analysis_time': time.time()
    }
