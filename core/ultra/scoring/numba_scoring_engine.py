#!/usr/bin/env python3
"""
Numba-Optimized Scoring Engine
==============================

High-performance scoring calculations using Numba JIT compilation
for sub-millisecond execution of trading signals.
"""

import numba
import numpy as np
from typing import Tuple, List, Optional
import logging
from decimal import Decimal

logger = logging.getLogger(__name__)

# Configure Numba for maximum performance
# Use threading layer that works on all platforms
import os
if os.name == 'nt':  # Windows
    numba.config.THREADING_LAYER = 'workqueue'
else:  # Unix/Linux/macOS
    numba.config.THREADING_LAYER = 'tbb'
numba.set_num_threads(4)

@numba.jit(nopython=True, cache=True, fastmath=True)
def calculate_leverage_score_numba(max_leverage: float, min_leverage: float) -> float:
    """
    Calculate leverage score using Numba optimization

    Args:
        max_leverage: Maximum leverage available
        min_leverage: Minimum leverage available

    Returns:
        Leverage score (0-1)
    """
    if max_leverage <= 0:
        return 0.0

    # Leverage thresholds
    low_thresh = 10.0
    medium_thresh = 25.0
    high_thresh = 50.0

    if max_leverage <= low_thresh:
        return 0.1
    elif max_leverage <= medium_thresh:
        # Linear interpolation between low and medium
        ratio = (max_leverage - low_thresh) / (medium_thresh - low_thresh)
        return 0.1 + 0.3 * ratio
    elif max_leverage <= high_thresh:
        # Linear interpolation between medium and high
        ratio = (max_leverage - medium_thresh) / (high_thresh - medium_thresh)
        return 0.4 + 0.3 * ratio
    else:
        # Above high threshold
        ratio = min(1.0, (max_leverage - high_thresh) / 50.0)
        return 0.7 + 0.3 * ratio

@numba.jit(nopython=True, cache=True, fastmath=True)
def calculate_volume_score_numba(volume_24h: float) -> float:
    """
    Calculate volume score using Numba optimization

    Args:
        volume_24h: 24-hour trading volume in USDT

    Returns:
        Volume score (0-1)
    """
    if volume_24h <= 0:
        return 0.0

    # Volume thresholds
    low_thresh = 1_000_000.0  # $1M
    medium_thresh = 5_000_000.0  # $5M
    high_thresh = 20_000_000.0  # $20M

    if volume_24h <= low_thresh:
        return 0.1
    elif volume_24h <= medium_thresh:
        ratio = (volume_24h - low_thresh) / (medium_thresh - low_thresh)
        return 0.1 + 0.3 * ratio
    elif volume_24h <= high_thresh:
        ratio = (volume_24h - medium_thresh) / (high_thresh - medium_thresh)
        return 0.4 + 0.3 * ratio
    else:
        ratio = min(1.0, (volume_24h - high_thresh) / 80_000_000.0)
        return 0.7 + 0.3 * ratio

@numba.jit(nopython=True, cache=True, fastmath=True)
def calculate_rsi_numba(prices: np.ndarray, period: int = 14) -> float:
    """
    Calculate RSI using Numba optimization

    Args:
        prices: Array of prices
        period: RSI period

    Returns:
        RSI value
    """
    if len(prices) < period + 1:
        return 50.0  # Neutral

    # Calculate price changes
    changes = np.diff(prices)

    # Separate gains and losses
    gains = np.where(changes > 0, changes, 0.0)
    losses = np.where(changes < 0, -changes, 0.0)

    # Calculate average gains and losses
    avg_gain = np.mean(gains[-period:])
    avg_loss = np.mean(losses[-period:])

    # Calculate RSI
    if avg_loss == 0:
        return 100.0

    rs = avg_gain / avg_loss
    rsi = 100.0 - (100.0 / (1.0 + rs))

    return rsi

@numba.jit(nopython=True, cache=True, fastmath=True)
def calculate_momentum_score_numba(prices: np.ndarray, volumes: np.ndarray) -> float:
    """
    Calculate momentum score using Numba optimization

    Args:
        prices: Array of recent prices
        volumes: Array of recent volumes

    Returns:
        Momentum score (0-1)
    """
    if len(prices) < 10:
        return 0.5  # Neutral

    # Short-term momentum (3 periods)
    short_momentum = (prices[-1] - prices[-3]) / prices[-3]

    # Medium-term momentum (10 periods)
    medium_momentum = (prices[-1] - prices[-10]) / prices[-10]

    # Long-term momentum (20 periods if available)
    if len(prices) >= 20:
        long_momentum = (prices[-1] - prices[-20]) / prices[-20]
    else:
        long_momentum = medium_momentum

    # Volume confirmation
    recent_volume = np.mean(volumes[-3:])
    avg_volume = np.mean(volumes)
    volume_ratio = recent_volume / avg_volume if avg_volume > 0 else 1.0

    # Weighted momentum score
    momentum_score = (
        0.5 * abs(short_momentum) +
        0.3 * abs(medium_momentum) +
        0.2 * abs(long_momentum)
    )

    # Apply volume confirmation
    if volume_ratio > 1.2:
        momentum_score *= 1.1
    elif volume_ratio < 0.8:
        momentum_score *= 0.9

    # Normalize to 0-1 range
    # 3.5% movement = 1.0 score
    normalized_score = min(1.0, momentum_score / 0.035)

    return normalized_score

@numba.jit(nopython=True, cache=True, fastmath=True)
def calculate_volatility_score_numba(prices: np.ndarray) -> float:
    """
    Calculate volatility score using Numba optimization

    Args:
        prices: Array of recent prices

    Returns:
        Volatility score (0-1)
    """
    if len(prices) < 2:
        return 0.5  # Neutral

    # Calculate returns
    returns = np.diff(prices) / prices[:-1]

    # Calculate volatility (standard deviation)
    volatility = np.std(returns)

    # Convert to percentage
    volatility_pct = volatility * 100

    # Score based on volatility range
    if volatility_pct < 1.0:
        return 0.3  # Too low volatility
    elif volatility_pct < 3.0:
        # Optimal range
        ratio = (volatility_pct - 1.0) / 2.0
        return 0.3 + 0.5 * ratio
    elif volatility_pct < 10.0:
        # High but acceptable
        ratio = (volatility_pct - 3.0) / 7.0
        return 0.8 - 0.3 * ratio
    else:
        # Too volatile
        return 0.1

@numba.jit(nopython=True, cache=True, fastmath=True)
def calculate_liquidity_score_numba(bids: np.ndarray, asks: np.ndarray,
                                  bid_sizes: np.ndarray, ask_sizes: np.ndarray) -> float:
    """
    Calculate liquidity score using orderbook data

    Args:
        bids: Bid prices array
        asks: Ask prices array
        bid_sizes: Bid sizes array
        ask_sizes: Ask sizes array

    Returns:
        Liquidity score (0-1)
    """
    if len(bids) == 0 or len(asks) == 0:
        return 0.0

    # Calculate spread
    best_bid = bids[0]
    best_ask = asks[0]
    mid_price = (best_bid + best_ask) / 2
    spread_pct = (best_ask - best_bid) / mid_price

    # Calculate depth (sum of top 5 levels)
    bid_depth = np.sum(bid_sizes[:5])
    ask_depth = np.sum(ask_sizes[:5])
    total_depth = bid_depth + ask_depth

    # Score based on spread and depth
    spread_score = max(0.0, 1.0 - spread_pct * 100)  # 1% spread = 0 score
    depth_score = min(1.0, total_depth / 1_000_000)  # $1M depth = 1.0 score

    # Combined score
    liquidity_score = 0.6 * spread_score + 0.4 * depth_score

    return liquidity_score

@numba.jit(nopython=True, cache=True, fastmath=True)
def calculate_funding_rate_score_numba(funding_rate: float) -> float:
    """
    Calculate funding rate score

    Args:
        funding_rate: Current funding rate

    Returns:
        Funding rate score (0-1)
    """
    # Neutral rates (near 0%) score higher
    abs_rate = abs(funding_rate)

    if abs_rate < 0.0001:  # 0.01%
        return 0.7
    elif abs_rate < 0.001:  # 0.1%
        ratio = (abs_rate - 0.0001) / 0.0009
        return 0.7 - 0.3 * ratio
    elif abs_rate < 0.01:  # 1%
        ratio = (abs_rate - 0.001) / 0.009
        return 0.4 - 0.2 * ratio
    else:
        return 0.2  # Extreme rates

@numba.jit(nopython=True, cache=True, fastmath=True)
def calculate_composite_score_numba(
    leverage_score: float,
    volume_score: float,
    volatility_score: float,
    momentum_score: float,
    liquidity_score: float,
    funding_rate_score: float,
    risk_reward_score: float,
    sentiment_score: float,
    technical_score: float,
    fundamental_score: float,
    weights: np.ndarray
) -> Tuple[float, float]:
    """
    Calculate composite score using Numba optimization

    Args:
        Individual scores (0-1)
        weights: Array of weights for each score

    Returns:
        Tuple of (total_score, risk_adjusted_score)
    """
    # Array of individual scores
    scores = np.array([
        leverage_score,
        volume_score,
        volatility_score,
        momentum_score,
        liquidity_score,
        funding_rate_score,
        risk_reward_score,
        sentiment_score,
        technical_score,
        fundamental_score
    ])

    # Calculate weighted score
    weighted_scores = scores * weights
    total_score = np.sum(weighted_scores)

    # Risk adjustment (volatility penalty)
    volatility_penalty = (1.0 - volatility_score) * 0.2
    risk_adjusted_score = total_score * (1.0 - volatility_penalty) - volatility_penalty

    # Ensure score is within bounds
    risk_adjusted_score = max(0.0, min(1.0, risk_adjusted_score))

    return total_score, risk_adjusted_score

@numba.jit(nopython=True, cache=True, fastmath=True)
def batch_calculate_scores(
    max_leverages: np.ndarray,
    volumes: np.ndarray,
    price_arrays: np.ndarray,
    volume_arrays: np.ndarray,
    weights: np.ndarray
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Calculate scores for multiple symbols in batch

    Args:
        max_leverages: Array of max leverages
        volumes: Array of volumes
        price_arrays: 2D array of prices for each symbol
        volume_arrays: 2D array of volumes for each symbol
        weights: Score weights

    Returns:
        Tuple of (total_scores, risk_adjusted_scores)
    """
    n_symbols = len(max_leverages)
    total_scores = np.zeros(n_symbols)
    risk_adjusted_scores = np.zeros(n_symbols)

    for i in range(n_symbols):
        # Calculate individual scores
        leverage_score = calculate_leverage_score_numba(max_leverages[i], 10.0)
        volume_score = calculate_volume_score_numba(volumes[i])
        volatility_score = calculate_volatility_score_numba(price_arrays[i])
        momentum_score = calculate_momentum_score_numba(price_arrays[i], volume_arrays[i])

        # Placeholder scores for demonstration
        liquidity_score = 0.7
        funding_rate_score = 0.6
        risk_reward_score = 0.5
        sentiment_score = 0.6
        technical_score = 0.5
        fundamental_score = 0.5

        # Calculate composite score
        total, risk_adj = calculate_composite_score_numba(
            leverage_score,
            volume_score,
            volatility_score,
            momentum_score,
            liquidity_score,
            funding_rate_score,
            risk_reward_score,
            sentiment_score,
            technical_score,
            fundamental_score,
            weights
        )

        total_scores[i] = total
        risk_adjusted_scores[i] = risk_adj

    return total_scores, risk_adjusted_scores


class NumbaScoringEngine:
    """
    High-performance scoring engine using Numba JIT compilation
    """

    def __init__(self):
        """Initialize Numba scoring engine"""
        # Default weights (should sum to 1.0)
        self.weights = np.array([
            0.20,  # leverage
            0.15,  # volume
            0.10,  # volatility
            0.15,  # momentum
            0.10,  # liquidity
            0.05,  # funding_rate
            0.10,  # risk_reward
            0.05,  # sentiment
            0.05,  # technical
            0.05   # fundamental
        ])

        logger.info("🚀 Numba Scoring Engine initialized")
        logger.info(f"⚡ JIT compilation enabled for sub-millisecond scoring")

    def calculate_leverage_score(self, max_leverage: float, min_leverage: float = 10.0) -> float:
        """Calculate leverage score"""
        return calculate_leverage_score_numba(max_leverage, min_leverage)

    def calculate_volume_score(self, volume_24h: float) -> float:
        """Calculate volume score"""
        return calculate_volume_score_numba(volume_24h)

    def calculate_rsi(self, prices: List[float], period: int = 14) -> float:
        """Calculate RSI"""
        prices_array = np.array(prices, dtype=np.float64)
        return calculate_rsi_numba(prices_array, period)

    def calculate_momentum_score(self, prices: List[float], volumes: List[float]) -> float:
        """Calculate momentum score"""
        prices_array = np.array(prices, dtype=np.float64)
        volumes_array = np.array(volumes, dtype=np.float64)
        return calculate_momentum_score_numba(prices_array, volumes_array)

    def calculate_volatility_score(self, prices: List[float]) -> float:
        """Calculate volatility score"""
        prices_array = np.array(prices, dtype=np.float64)
        return calculate_volatility_score_numba(prices_array)

    def calculate_liquidity_score(self, bids: List[float], asks: List[float],
                                bid_sizes: List[float], ask_sizes: List[float]) -> float:
        """Calculate liquidity score"""
        bids_array = np.array(bids, dtype=np.float64)
        asks_array = np.array(asks, dtype=np.float64)
        bid_sizes_array = np.array(bid_sizes, dtype=np.float64)
        ask_sizes_array = np.array(ask_sizes, dtype=np.float64)
        return calculate_liquidity_score_numba(bids_array, asks_array,
                                              bid_sizes_array, ask_sizes_array)

    def calculate_funding_rate_score(self, funding_rate: float) -> float:
        """Calculate funding rate score"""
        return calculate_funding_rate_score_numba(funding_rate)

    def calculate_composite_score(self, scores: dict) -> Tuple[float, float]:
        """Calculate composite score from individual scores"""
        return calculate_composite_score_numba(
            scores.get("leverage", 0.5),
            scores.get("volume", 0.5),
            scores.get("volatility", 0.5),
            scores.get("momentum", 0.5),
            scores.get("liquidity", 0.5),
            scores.get("funding_rate", 0.5),
            scores.get("risk_reward", 0.5),
            scores.get("sentiment", 0.5),
            scores.get("technical", 0.5),
            scores.get("fundamental", 0.5),
            self.weights
        )

    def batch_calculate_scores(self, symbols_data: List[dict]) -> Tuple[List[float], List[float]]:
        """
        Calculate scores for multiple symbols in batch

        Args:
            symbols_data: List of symbol data dictionaries

        Returns:
            Tuple of (total_scores, risk_adjusted_scores)
        """
        n_symbols = len(symbols_data)

        # Prepare arrays
        max_leverages = np.zeros(n_symbols)
        volumes = np.zeros(n_symbols)

        # Price and volume history (simplified for demo)
        max_history = 50
        price_arrays = np.zeros((n_symbols, max_history))
        volume_arrays = np.zeros((n_symbols, max_history))

        # Fill arrays
        for i, data in enumerate(symbols_data):
            max_leverages[i] = data.get("max_leverage", 10.0)
            volumes[i] = data.get("volume_24h", 0.0)

            # Use recent prices if available
            prices = data.get("recent_prices", [50000.0] * max_history)
            volumes_hist = data.get("recent_volumes", [1000000.0] * max_history)

            price_arrays[i] = np.array(prices[:max_history])
            volume_arrays[i] = np.array(volumes_hist[:max_history])

        # Calculate scores
        total_scores, risk_adjusted_scores = batch_calculate_scores(
            max_leverages, volumes, price_arrays, volume_arrays, self.weights
        )

        return total_scores.tolist(), risk_adjusted_scores.tolist()

    def warm_up(self):
        """Warm up JIT compiler"""
        logger.info("🔥 Warming up Numba JIT compiler...")

        # Warm up each function
        self.calculate_leverage_score(100.0)
        self.calculate_volume_score(10000000.0)
        self.calculate_rsi([50000, 50100, 50200, 50100, 50000] * 10)
        self.calculate_momentum_score([50000, 50100, 50200], [1000, 1200, 1100])
        self.calculate_volatility_score([50000, 50100, 50200, 50100, 50000])
        self.calculate_funding_rate_score(0.0001)

        logger.info("✅ Numba JIT compiler warmed up")


# Global scoring engine
_numba_engine: Optional[NumbaScoringEngine] = None

def get_numba_engine() -> NumbaScoringEngine:
    """Get global Numba scoring engine"""
    global _numba_engine

    if _numba_engine is None:
        _numba_engine = NumbaScoringEngine()
        _numba_engine.warm_up()

    return _numba_engine
