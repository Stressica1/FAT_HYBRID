"""
FATDOG Ultimate Hybrid Scorer
Combines the best elements from ALL scoring systems:
- Enhanced ML with Orderbook (40%)
- VPIN Toxicity Analysis (20%)
- OFI Order Flow Imbalance (20%)
- Orderbook Microstructure (15%)
- Technical Signals (5%)
"""

import asyncio
import logging
import numpy as np
from decimal import Decimal
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta
import pandas as pd

logger = logging.getLogger(__name__)

class UltimateHybridScorer:
    """
    The ultimate scoring system combining:
    1. Enhanced ML scoring with orderbook integration
    2. Volume-Synchronized Probability of Informed Trading (VPIN)
    3. Order Flow Imbalance (OFI) analysis
    4. Orderbook microstructure analysis
    5. Multi-timeframe technical analysis
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config

        # Component weights (optimized from deathmatch analysis)
        self.weights = {
            'base_ml_score': 0.40,
            'vpin_toxicity': 0.20,
            'ofi_imbalance': 0.20,
            'microstructure': 0.15,
            'technical_signals': 0.05
        }

        # Thresholds (optimized from top performers)
        self.thresholds = {
            'min_confidence': 30,
            'high_urgency': 70,
            'toxicity_threshold': 0.7,
            'imbalance_threshold': 0.6,
            'spread_threshold': 0.001  # 0.1%
        }

        # Initialize components
        self.ml_assessor = None
        self.vpin_analyzer = VPINAnalyzer(config.get('vpin', {}))
        self.ofi_analyzer = OFIAnalyzer(config.get('ofi', {}))
        self.microstructure_analyzer = MicrostructureAnalyzer(config.get('microstructure', {}))
        self.technical_analyzer = TechnicalAnalyzer(config.get('technical', {}))

        # Performance tracking
        self.performance_metrics = {
            'signals_generated': 0,
            'high_confidence_signals': 0,
            'urgent_signals': 0,
            'toxicity_detected': 0
        }

        logger.info("🏆 Ultimate Hybrid Scorer initialized with deathmatch-optimized weights")

    async def initialize(self, ml_assessor):
        """Initialize with ML assessor"""
        self.ml_assessor = ml_assessor
        logger.info("✅ Ultimate Hybrid Scorer components ready")

    async def score_symbol(self, symbol: str, market_data: Dict[str, Any],
                          orderbook_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Generate ultimate hybrid score for a symbol

        Args:
            symbol: Trading pair symbol
            market_data: Market data including OHLCV, volume, etc.
            orderbook_data: Orderbook data for microstructure analysis

        Returns:
            Dictionary with comprehensive scoring results
        """

        # 1. Enhanced ML Score (40%)
        ml_score = await self._get_ml_score(symbol, market_data)

        # 2. VPIN Toxicity Analysis (20%)
        vpin_score, vpin_value = await self.vpin_analyzer.analyze(market_data)

        # 3. OFI Imbalance Analysis (20%)
        ofi_score, ofi_value = await self.ofi_analyzer.analyze(orderbook_data or {})

        # 4. Microstructure Analysis (15%)
        micro_score, micro_metrics = await self.microstructure_analyzer.analyze(
            market_data, orderbook_data or {}
        )

        # 5. Technical Signals (5%)
        tech_score = await self.technical_analyzer.analyze(market_data)

        # Calculate weighted final score
        final_score = (
            ml_score * self.weights['base_ml_score'] +
            vpin_score * self.weights['vpin_toxicity'] +
            ofi_score * self.weights['ofi_imbalance'] +
            micro_score * self.weights['microstructure'] +
            tech_score * self.weights['technical_signals']
        )

        # Generate signal
        signal = self._generate_signal(final_score)

        # Calculate execution urgency
        urgency = self._calculate_urgency(
            vpin_value, ofi_value, micro_metrics.get('spread_bps', 0)
        )

        # Calculate spoofing probability
        spoofing_prob = self._calculate_spoofing_probability(
            vpin_value, ofi_value, micro_metrics
        )

        # Update metrics
        self.performance_metrics['signals_generated'] += 1
        if final_score >= self.thresholds['high_urgency']:
            self.performance_metrics['high_confidence_signals'] += 1
        if urgency > 0.7:
            self.performance_metrics['urgent_signals'] += 1
        if vpin_value > self.thresholds['toxicity_threshold']:
            self.performance_metrics['toxicity_detected'] += 1

        result = {
            'symbol': symbol,
            'timestamp': datetime.utcnow().isoformat(),
            'final_score': float(final_score),
            'signal': signal,
            'confidence': min(final_score, 100),
            'execution_urgency': float(urgency),
            'spoofing_probability': float(spoofing_prob),
            'component_scores': {
                'ml_score': float(ml_score),
                'vpin_score': float(vpin_score),
                'ofi_score': float(ofi_score),
                'microstructure_score': float(micro_score),
                'technical_score': float(tech_score)
            },
            'metrics': {
                'vpin': float(vpin_value),
                'ofi': float(ofi_value),
                'spread_bps': micro_metrics.get('spread_bps', 0),
                'microprice': micro_metrics.get('microprice', 0),
                'liquidity_ratio': micro_metrics.get('liquidity_ratio', 0)
            },
            'features': self._extract_features(market_data, orderbook_data or {}),
            'weights_used': self.weights.copy()
        }

        return result

    async def _get_ml_score(self, symbol: str, market_data: Dict[str, Any]) -> float:
        """Get enhanced ML score"""
        if self.ml_assessor and hasattr(self.ml_assessor, 'assess_symbol'):
            assessment = await self.ml_assessor.assess_symbol(symbol, market_data)
            return assessment.confidence
        return 50.0  # Default neutral

    def _generate_signal(self, score: float) -> str:
        """Generate trading signal based on score"""
        if score >= 80:
            return "STRONG_BUY"
        elif score >= 65:
            return "BUY"
        elif score >= 35:
            return "HOLD"
        elif score >= 20:
            return "SELL"
        else:
            return "STRONG_SELL"

    def _calculate_urgency(self, vpin: float, ofi: float, spread_bps: float) -> float:
        """Calculate execution urgency based on market conditions"""
        urgency = 0.0

        # High VPIN indicates informed trading - increase urgency
        if vpin > self.thresholds['toxicity_threshold']:
            urgency += 0.4

        # High OFI indicates imbalance - increase urgency
        if abs(ofi) > self.thresholds['imbalance_threshold']:
            urgency += 0.3

        # Tight spread indicates good liquidity - reduce urgency
        if spread_bps < self.thresholds['spread_threshold'] * 100:
            urgency -= 0.2

        return max(0.0, min(1.0, urgency))

    def _calculate_spoofing_probability(self, vpin: float, ofi: float,
                                      micro_metrics: Dict[str, Any]) -> float:
        """Calculate probability of spoofing activity"""
        spoof_score = 0.0

        # Large orders with no execution suggest spoofing
        if micro_metrics.get('large_order_ratio', 0) > 0.7:
            spoof_score += 0.3

        # High volatility with low volume suggests manipulation
        if micro_metrics.get('vol_volume_ratio', 0) > 2.0:
            spoof_score += 0.3

        # Asymmetric orderbook patterns
        if micro_metrics.get('bid_ask_imbalance', 0) > 0.8:
            spoof_score += 0.2

        # Extreme VPIN values
        if vpin > 0.9:
            spoof_score += 0.2

        return max(0.0, min(1.0, spoof_score))

    def _extract_features(self, market_data: Dict[str, Any],
                         orderbook_data: Dict[str, Any]) -> List[str]:
        """Extract list of features used"""
        features = []

        # Market data features
        if market_data.get('volume'):
            features.append('volume')
        if market_data.get('volatility'):
            features.append('volatility')
        if market_data.get('rsi'):
            features.append('rsi')
        if market_data.get('macd'):
            features.append('macd')

        # Orderbook features
        if orderbook_data.get('bids'):
            features.append('orderbook_depth')
        if orderbook_data.get('spread'):
            features.append('spread')

        return features

    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get performance metrics"""
        total = self.performance_metrics['signals_generated']
        if total > 0:
            return {
                **self.performance_metrics,
                'high_confidence_ratio': self.performance_metrics['high_confidence_signals'] / total,
                'urgent_ratio': self.performance_metrics['urgent_signals'] / total,
                'toxicity_detection_rate': self.performance_metrics['toxicity_detected'] / total
            }
        return self.performance_metrics


class VPINAnalyzer:
    """Volume-Synchronized Probability of Informed Trading analyzer"""

    def __init__(self, config: Dict[str, Any]):
        self.bucket_size = config.get('bucket_size', 100)
        self.time_window = config.get('time_window', 300)  # 5 minutes

    async def analyze(self, market_data: Dict[str, Any]) -> Tuple[float, float]:
        """Analyze VPIN and return score and value"""
        try:
            # Extract volume and price data
            volume = market_data.get('volume', 0)
            price_change = abs(market_data.get('price_change_pct', 0))

            # Calculate VPIN (simplified)
            if volume > 0:
                # VPIN = |Volume Imbalance| / Total Volume
                buy_volume = volume * (1 + price_change) / 2
                sell_volume = volume - buy_volume
                vpin = abs(buy_volume - sell_volume) / volume

                # Convert to score (0-100)
                vpin_score = min(vpin * 100, 100)

                return vpin_score, vpin

            return 50.0, 0.5  # Neutral

        except Exception as e:
            logger.error(f"VPIN analysis error: {e}")
            return 50.0, 0.5


class OFIAnalyzer:
    """Order Flow Imbalance analyzer"""

    def __init__(self, config: Dict[str, Any]):
        self.depth_levels = config.get('depth_levels', 10)

    async def analyze(self, orderbook_data: Dict[str, Any]) -> Tuple[float, float]:
        """Analyze OFI and return score and value"""
        try:
            bids = orderbook_data.get('bids', [])
            asks = orderbook_data.get('asks', [])

            if not bids or not asks:
                return 50.0, 0.0

            # Calculate OFI at different levels
            total_bid_volume = sum(float(bid[1]) for bid in bids[:self.depth_levels])
            total_ask_volume = sum(float(ask[1]) for ask in asks[:self.depth_levels])

            total_volume = total_bid_volume + total_ask_volume

            if total_volume > 0:
                ofi = (total_bid_volume - total_ask_volume) / total_volume

                # Convert to score (0-100)
                ofi_score = 50 + (ofi * 50)  # Center around 50

                return max(0, min(100, ofi_score)), ofi

            return 50.0, 0.0

        except Exception as e:
            logger.error(f"OFI analysis error: {e}")
            return 50.0, 0.0


class MicrostructureAnalyzer:
    """Orderbook microstructure analyzer"""

    def __init__(self, config: Dict[str, Any]):
        self.spread_threshold = config.get('spread_threshold', 0.001)

    async def analyze(self, market_data: Dict[str, Any],
                     orderbook_data: Dict[str, Any]) -> Tuple[float, Dict[str, Any]]:
        """Analyze orderbook microstructure"""
        try:
            bids = orderbook_data.get('bids', [])
            asks = orderbook_data.get('asks', [])

            if not bids or not asks:
                return 50.0, {}

            best_bid = float(bids[0][0])
            best_ask = float(asks[0][0])
            mid_price = (best_bid + best_ask) / 2

            # Calculate spread
            spread = best_ask - best_bid
            spread_bps = (spread / mid_price) * 10000

            # Calculate microprice
            bid_volume = float(bids[0][1])
            ask_volume = float(asks[0][1])
            microprice = (best_bid * ask_volume + best_ask * bid_volume) / (bid_volume + ask_volume)

            # Calculate liquidity ratio
            total_bid_liquidity = sum(float(bid[1]) for bid in bids[:5])
            total_ask_liquidity = sum(float(ask[1]) for ask in asks[:5])
            liquidity_ratio = min(total_bid_liquidity, total_ask_liquidity) / max(total_bid_liquidity, total_ask_liquidity)

            # Calculate score based on spread and liquidity
            spread_score = max(0, 100 - (spread_bps / 10))  # Lower spread = higher score
            liquidity_score = liquidity_ratio * 100
            micro_score = (spread_score + liquidity_score) / 2

            metrics = {
                'spread_bps': spread_bps,
                'microprice': microprice,
                'liquidity_ratio': liquidity_ratio,
                'bid_ask_imbalance': abs(total_bid_liquidity - total_ask_liquidity) / (total_bid_liquidity + total_ask_liquidity)
            }

            return micro_score, metrics

        except Exception as e:
            logger.error(f"Microstructure analysis error: {e}")
            return 50.0, {}


class TechnicalAnalyzer:
    """Multi-timeframe technical analysis"""

    def __init__(self, config: Dict[str, Any]):
        self.timeframes = config.get('timeframes', ['1m', '5m', '15m'])

    async def analyze(self, market_data: Dict[str, Any]) -> float:
        """Analyze technical indicators"""
        try:
            score = 50.0  # Base neutral score

            # RSI analysis
            rsi = market_data.get('rsi')
            if rsi:
                if rsi < 30:
                    score += 20  # Oversold
                elif rsi > 70:
                    score -= 20  # Overbought
                else:
                    score += (50 - abs(rsi - 50)) * 0.4  # Neutral is good

            # MACD analysis
            macd = market_data.get('macd')
            if macd and macd > 0:
                score += 10  # Bullish

            # Volume analysis
            volume = market_data.get('volume', 0)
            avg_volume = market_data.get('avg_volume', 1)
            if volume > avg_volume * 1.5:
                score += 10  # High volume supports move

            return max(0, min(100, score))

        except Exception as e:
            logger.error(f"Technical analysis error: {e}")
            return 50.0


# Factory function for easy initialization
def create_ultimate_hybrid_scorer(config: Dict[str, Any]) -> UltimateHybridScorer:
    """Create the ultimate hybrid scorer with optimal configuration"""
    default_config = {
        'vpin': {
            'bucket_size': 100,
            'time_window': 300
        },
        'ofi': {
            'depth_levels': 10
        },
        'microstructure': {
            'spread_threshold': 0.001
        },
        'technical': {
            'timeframes': ['1m', '5m', '15m']
        }
    }

    # Merge with provided config
    final_config = {**default_config, **config}

    return UltimateHybridScorer(final_config)
