#!/usr/bin/env python3
"""
FATDOG V3 - ORDERBOOK INTEGRATION LAYER
========================================
Integrates L2/L3 microstructure analysis with existing FATDOG scoring
Enhances trading signals with orderbook metrics
"""

import asyncio
import time
import logging
from typing import Dict, List, Optional, Tuple
from decimal import Decimal
from dataclasses import dataclass

# Import existing FATDOG components
from .orderbook_microstructure import (
    MicrostructureAnalyzer,
    MicrostructureMetrics,
    OrderbookFeed,
)
from ..weights.bulletproof_weights_system import WeightCalculator, WeightConfig

logger = logging.getLogger(__name__)

@dataclass
class EnhancedTradingSignal:
    """Enhanced trading signal with orderbook insights"""
    symbol: str
    base_score: float  # Original FATDOG score
    microstructure_score: float  # Orderbook score
    combined_score: float  # Final weighted score
    confidence: float
    execution_urgency: float  # 0-1, higher = execute now
    spoofing_probability: float  # 0-1, higher = likely spoofing
    microprice: float  # Volume-weighted price
    spread_bps: float  # Spread in basis points
    order_flow_imbalance: float  # -1 to 1
    liquidity_ratio: float
    recommendation: str  # BUY, SELL, HOLD, AVOID

class OrderbookIntegration:
    """
    Integrates orderbook microstructure analysis with FATDOG scoring
    Provides enhanced trading signals with execution timing
    """

    def __init__(self, config: dict):
        self.config = config
        self.logger = logging.getLogger('OrderbookIntegration')

        # Initialize microstructure analyzer
        self.micro_analyzer = MicrostructureAnalyzer(config)

        # Initialize orderbook feed
        self.orderbook_feed = OrderbookFeed(self.micro_analyzer, config)

        # Weight calculator for base scores
        self.weight_calc = WeightCalculator()

        # Integration weights
        self.base_score_weight = Decimal(str(config.get('base_score_weight', '0.7')))
        self.microstructure_weight = Decimal(str(config.get('microstructure_weight', '0.3')))

        # Thresholds
        self.min_confidence = Decimal(str(config.get('min_confidence', '0.5')))
        self.high_urgency_threshold = Decimal(str(config.get('high_urgency_threshold', '0.7')))
        self.spoofing_threshold = Decimal(str(config.get('spoofing_threshold', '0.8')))

        # Running state
        self.running = False
        self.last_analysis = {}

    async def start(self, symbols: List[str]):
        """Start orderbook feeds for given symbols"""
        self.running = True
        self.symbols = symbols

        # Start both Binance and Bitget feeds
        tasks = [
            self.orderbook_feed.start_bitget(symbols),
            # self.orderbook_feed.start_binance(symbols),  # Optional: enable Binance too
        ]

        self.logger.info(f"Starting orderbook integration for {len(symbols)} symbols")
        await asyncio.gather(*tasks, return_exceptions=True)

    async def stop(self):
        """Stop all feeds"""
        self.running = False
        await self.orderbook_feed.stop()
        self.logger.info("Orderbook integration stopped")

    def analyze_symbol(self, symbol: str, base_score: float,
                      ticker_data=None, ohlcv_data=None) -> Optional[EnhancedTradingSignal]:
        """
        Analyze a symbol with enhanced orderbook insights
        """
        try:
            # Get microstructure metrics
            micro_metrics = self.micro_analyzer.analyze(symbol)
            if not micro_metrics:
                # Fallback to base score only
                return self._create_fallback_signal(symbol, base_score)

            # Calculate combined score
            combined_score = self._calculate_combined_score(base_score, micro_metrics.microstructure_score)

            # Determine recommendation
            recommendation = self._get_recommendation(
                combined_score,
                micro_metrics.execution_urgency,
                micro_metrics.spoofing_probability,
                micro_metrics.order_flow_imbalance
            )

            # Create enhanced signal
            signal = EnhancedTradingSignal(
                symbol=symbol,
                base_score=base_score,
                microstructure_score=micro_metrics.microstructure_score,
                combined_score=combined_score,
                confidence=min(combined_score, 1.0),
                execution_urgency=micro_metrics.execution_urgency,
                spoofing_probability=micro_metrics.spoofing_probability,
                microprice=micro_metrics.microprice,
                spread_bps=micro_metrics.spread_bps,
                order_flow_imbalance=micro_metrics.order_flow_imbalance,
                liquidity_ratio=micro_metrics.liquidity_ratio,
                recommendation=recommendation
            )

            # Cache analysis
            self.last_analysis[symbol] = {
                'timestamp': time.time(),
                'signal': signal
            }

            return signal

        except Exception as e:
            self.logger.error(f"Error analyzing {symbol}: {e}")
            return self._create_fallback_signal(symbol, base_score)

    def _calculate_combined_score(self, base_score: float, micro_score: float) -> float:
        """Calculate weighted combined score"""
        base = Decimal(str(base_score))
        micro = Decimal(str(micro_score))

        combined = (base * self.base_score_weight) + (micro * self.microstructure_weight)
        return float(combined)

    def _get_recommendation(self, score: float, urgency: float,
                          spoofing: float, flow_imbalance: float) -> str:
        """Get trading recommendation based on all factors"""

        # High spoofing probability - avoid
        if spoofing > self.spoofing_threshold:
            return "AVOID"

        # Low score - hold
        if score < self.min_confidence:
            return "HOLD"

        # Check order flow for direction
        if flow_imbalance > 0.2:  # Strong bid imbalance
            return "BUY"
        elif flow_imbalance < -0.2:  # Strong ask imbalance
            return "SELL"
        else:
            # Neutral flow - use score
            return "BUY" if score > 0.7 else "HOLD"

    def _create_fallback_signal(self, symbol: str, base_score: float) -> EnhancedTradingSignal:
        """Create fallback signal when orderbook data unavailable"""
        return EnhancedTradingSignal(
            symbol=symbol,
            base_score=base_score,
            microstructure_score=0.5,  # Neutral
            combined_score=base_score,
            confidence=min(base_score, 1.0),
            execution_urgency=0.5,  # Neutral
            spoofing_probability=0.0,  # No data
            microprice=0.0,
            spread_bps=0.0,
            order_flow_imbalance=0.0,
            liquidity_ratio=1.0,
            recommendation="BUY" if base_score > 0.7 else "HOLD"
        )

    def get_all_signals(self, base_scores: Dict[str, float]) -> Dict[str, EnhancedTradingSignal]:
        """Get enhanced signals for all symbols"""
        signals = {}

        for symbol, base_score in base_scores.items():
            signal = self.analyze_symbol(symbol, base_score)
            if signal:
                signals[symbol] = signal

        return signals

    def get_top_signals(self, base_scores: Dict[str, float],
                       top_n: int = 10) -> List[EnhancedTradingSignal]:
        """Get top N enhanced trading signals"""
        signals = self.get_all_signals(base_scores)

        # Filter by minimum confidence
        valid_signals = [s for s in signals.values()
                       if s.confidence >= self.min_confidence
                       and s.recommendation != "AVOID"]

        # Sort by combined score
        valid_signals.sort(key=lambda x: x.combined_score, reverse=True)

        return valid_signals[:top_n]

    def get_urgent_signals(self, base_scores: Dict[str, float]) -> List[EnhancedTradingSignal]:
        """Get signals requiring immediate execution"""
        signals = self.get_all_signals(base_scores)

        # Filter for high urgency
        urgent = [s for s in signals.values()
                if s.execution_urgency >= self.high_urgency_threshold
                and s.recommendation in ["BUY", "SELL"]
                and s.spoofing_probability < self.spoofing_threshold]

        # Sort by urgency (highest first)
        urgent.sort(key=lambda x: x.execution_urgency, reverse=True)

        return urgent

    def get_microstructure_summary(self, symbol: str) -> Optional[Dict]:
        """Get detailed microstructure summary for a symbol"""
        metrics = self.micro_analyzer.analyze(symbol)
        if not metrics:
            return None

        return {
            'symbol': symbol,
            'microprice': metrics.microprice,
            'spread_bps': metrics.spread_bps,
            'order_flow_imbalance': metrics.order_flow_imbalance,
            'volume_imbalance': metrics.volume_imbalance,
            'liquidity_ratio': metrics.liquidity_ratio,
            'execution_urgency': metrics.execution_urgency,
            'spoofing_probability': metrics.spoofing_probability,
            'microstructure_score': metrics.microstructure_score,
            'total_bid_liquidity': metrics.total_bid_liquidity,
            'total_ask_liquidity': metrics.total_ask_liquidity,
            'book_pressure_bid': metrics.book_pressure_bid,
            'book_pressure_ask': metrics.book_pressure_ask,
        }
