"""
Enhanced ML Coin Assessor with Orderbook Integration
Combines traditional ML scoring with L2/L3 microstructure analysis
"""

from datetime import datetime
from typing import Dict, Any, List, Optional
import logging
import asyncio
from decimal import Decimal

# Import existing components
from .ml_coin_assessor_live import MLCoinAssessorLive, CoinAssessment, TradingAssessment
from .orderbook_integration import OrderbookIntegration, EnhancedTradingSignal

logger = logging.getLogger(__name__)


class EnhancedCoinAssessment(CoinAssessment):
    """Enhanced assessment with orderbook insights"""

    def __init__(
        self,
        symbol: str,
        signal: str,
        confidence: float,
        reason: str = "",
        trend: str = "neutral",
        momentum: float = 0.0,
        # Enhanced fields
        execution_urgency: float = 0.0,
        spoofing_probability: float = 0.0,
        microprice: float = 0.0,
        spread_bps: float = 0.0,
        order_flow_imbalance: float = 0.0,
        liquidity_ratio: float = 1.0,
        microstructure_score: float = 0.5,
    ):
        super().__init__(symbol, signal, confidence, reason, trend, momentum)
        self.execution_urgency = execution_urgency
        self.spoofing_probability = spoofing_probability
        self.microprice = microprice
        self.spread_bps = spread_bps
        self.order_flow_imbalance = order_flow_imbalance
        self.liquidity_ratio = liquidity_ratio
        self.microstructure_score = microstructure_score

    def to_dict(self) -> dict:
        base_dict = super().to_dict()
        base_dict.update({
            "execution_urgency": self.execution_urgency,
            "spoofing_probability": self.spoofing_probability,
            "microprice": self.microprice,
            "spread_bps": self.spread_bps,
            "order_flow_imbalance": self.order_flow_imbalance,
            "liquidity_ratio": self.liquidity_ratio,
            "microstructure_score": self.microstructure_score,
        })
        return base_dict


class EnhancedMLAssessor(MLCoinAssessorLive):
    """
    Enhanced ML Assessor with orderbook microstructure integration
    Combines traditional scoring with L2/L3 analysis
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

        # Orderbook integration configuration
        self.enable_orderbook = config.get('enable_orderbook_integration', True)

        if self.enable_orderbook:
            # Initialize orderbook integration
            orderbook_config = {
                'base_score_weight': config.get('base_score_weight', '0.7'),
                'microstructure_weight': config.get('microstructure_weight', '0.3'),
                'min_confidence': config.get('enhanced_confidence_threshold', '0.3'),
                'high_urgency_threshold': config.get('high_urgency_threshold', '0.7'),
                'spoofing_threshold': config.get('spoofing_threshold', '0.8'),
            }

            self.orderbook_integration = OrderbookIntegration(orderbook_config)
            self.orderbook_symbols = []
            self.orderbook_started = False

            logger.info("Enhanced ML Assessor initialized with orderbook integration")
        else:
            self.orderbook_integration = None
            logger.info("Enhanced ML Assessor initialized without orderbook integration")

    async def initialize_orderbook(self, symbols: List[str]):
        """Initialize orderbook feeds for given symbols"""
        if not self.enable_orderbook or not self.orderbook_integration:
            return

        self.orderbook_symbols = symbols

        # Start orderbook feeds in background
        asyncio.create_task(self.orderbook_integration.start(symbols))

        # Wait a moment for initial data
        await asyncio.sleep(2)

        self.orderbook_started = True
        logger.info(f"Orderbook integration started for {len(symbols)} symbols")

    async def assess_watchlist_enhanced(
        self, scan_results: Dict[str, Any] = None
    ) -> List[EnhancedCoinAssessment]:
        """
        Enhanced assessment with orderbook microstructure analysis
        Returns list of enhanced assessments with execution timing
        """
        logger.info("🚀 assess_watchlist_enhanced called - checking orderbook status")
        logger.info(f"enable_orderbook: {self.enable_orderbook}, orderbook_started: {self.orderbook_started}")

        if not scan_results:
            logger.warning("No scan results provided for enhanced assessment")
            return []

        # Get base assessments from traditional ML
        base_assessments = self.assess_watchlist(scan_results)

        # Convert to dict of symbol -> confidence
        base_scores = {}
        for assessment in base_assessments:
            base_scores[assessment.symbol] = assessment.confidence / 100.0

        # If orderbook integration is enabled, enhance the signals
        if self.enable_orderbook and self.orderbook_started:
            enhanced_signals = self.orderbook_integration.get_all_signals(base_scores)

            # Convert to enhanced assessments
            enhanced_assessments = []
            for symbol, signal in enhanced_signals.items():
                # Find matching base assessment
                base_assessment = next(
                    (a for a in base_assessments if a.symbol == symbol),
                    None
                )

                if base_assessment:
                    enhanced = EnhancedCoinAssessment(
                        symbol=symbol,
                        signal=signal.recommendation,
                        confidence=signal.confidence * 100,
                        reason=f"Base: {base_assessment.reason} | Orderbook: {signal.recommendation}",
                        trend=base_assessment.trend,
                        momentum=base_assessment.momentum,
                        execution_urgency=signal.execution_urgency,
                        spoofing_probability=signal.spoofing_probability,
                        microprice=signal.microprice,
                        spread_bps=signal.spread_bps,
                        order_flow_imbalance=signal.order_flow_imbalance,
                        liquidity_ratio=signal.liquidity_ratio,
                        microstructure_score=signal.microstructure_score,
                    )
                    enhanced_assessments.append(enhanced)

            # Sort by combined score
            enhanced_assessments.sort(key=lambda x: x.confidence, reverse=True)
            return enhanced_assessments

        # Fallback to base assessments
        return [EnhancedCoinAssessment(
            symbol=a.symbol,
            signal=a.signal,
            confidence=a.confidence,
            reason=a.reason,
            trend=a.trend,
            momentum=a.momentum,
        ) for a in base_assessments]

    async def get_urgent_signals(self, scan_results: Dict[str, Any] = None) -> List[EnhancedCoinAssessment]:
        """
        Get signals requiring immediate execution based on orderbook urgency
        """
        if not self.enable_orderbook or not self.orderbook_started:
            return []

        # Get base scores
        base_assessments = self.assess_watchlist(scan_results)
        base_scores = {a.symbol: a.confidence / 100.0 for a in base_assessments}

        # Get urgent signals from orderbook integration
        urgent_signals = self.orderbook_integration.get_urgent_signals(base_scores)

        # Convert to assessments
        urgent_assessments = []
        for signal in urgent_signals:
            urgent_assessments.append(EnhancedCoinAssessment(
                symbol=signal.symbol,
                signal=signal.recommendation,
                confidence=signal.confidence * 100,
                reason=f"URGENT: Execution urgency {signal.execution_urgency:.2f}",
                execution_urgency=signal.execution_urgency,
                spoofing_probability=signal.spoofing_probability,
                microprice=signal.microprice,
                spread_bps=signal.spread_bps,
                order_flow_imbalance=signal.order_flow_imbalance,
                liquidity_ratio=signal.liquidity_ratio,
                microstructure_score=signal.microstructure_score,
            ))

        return urgent_assessments

    async def get_microstructure_summary(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Get detailed microstructure summary for a symbol"""
        if not self.enable_orderbook or not self.orderbook_started:
            return None

        return self.orderbook_integration.get_microstructure_summary(symbol)

    async def update_symbols(self, symbols: List[str]):
        """Update symbols for orderbook tracking"""
        if not self.enable_orderbook:
            return

        # Check if symbols changed significantly
        if set(symbols) != set(self.orderbook_symbols):
            logger.info(f"Updating orderbook symbols: {len(symbols)} symbols")

            # Restart with new symbols
            if self.orderbook_started:
                await self.orderbook_integration.stop()

            await self.initialize_orderbook(symbols)

    async def cleanup(self):
        """Cleanup resources"""
        if self.orderbook_integration:
            await self.orderbook_integration.stop()
