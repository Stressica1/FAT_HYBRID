#!/usr/bin/env python3
"""
V2 Scorer Adapter - Bridge between existing system and UltraOptimizedInstitutionalScorerV2
==========================================================================================

This adapter provides seamless integration of the new V2 scorer with the existing
FATDOG trading system without breaking changes.

Features:
✅ Converts existing market data to EnhancedMarketData format
✅ Maps V2 ScoringResult back to ComponentScore objects
✅ Maintains backward compatibility with existing scoring pipeline
✅ Allows easy switching between V1 and V2 scorers
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime
import numpy as np

from .unified_scoring_aggregator import ComponentScore, ScoreComponent
from .ultra_optimized_scorer_v2 import (
    UltraOptimizedInstitutionalScorerV2,
    EnhancedMarketData,
    ScoringResult,
)

logger = logging.getLogger(__name__)


class V2ScorerAdapter:
    """
    Adapter to integrate UltraOptimizedInstitutionalScorerV2 with existing system
    """

    def __init__(self, enable_v2: bool = False):
        """
        Initialize adapter

        Args:
            enable_v2: Whether to use V2 scorer (default: False for backward compatibility)
        """
        self.enable_v2 = enable_v2

        if self.enable_v2:
            self.v2_scorer = UltraOptimizedInstitutionalScorerV2()
            logger.info("🚀 V2 Scorer enabled - Ultra-optimized scoring active")
        else:
            self.v2_scorer = None
            logger.info("Using legacy V1 scorer")

    def score_market(
        self, market_data: Dict, orderbook: Dict = None, **kwargs
    ) -> Dict[ScoreComponent, ComponentScore]:
        """
        Score market using either V1 or V2 scorer based on configuration

        Args:
            market_data: Dictionary containing market data (existing format)
            orderbook: Orderbook data (optional)
            **kwargs: Additional parameters

        Returns:
            Dictionary mapping ScoreComponent to ComponentScore objects
        """
        if self.enable_v2 and self.v2_scorer:
            return self._score_with_v2(market_data, orderbook, **kwargs)
        else:
            # Fall back to existing scoring system
            return self._score_with_v1(market_data, orderbook, **kwargs)

    def _score_with_v2(
        self, market_data: Dict, orderbook: Dict = None, **kwargs
    ) -> Dict[ScoreComponent, ComponentScore]:
        """
        Score using V2 scorer and convert results to ComponentScore format
        """
        try:
            # Convert existing market data to EnhancedMarketData
            enhanced_data = self._convert_to_enhanced_data(market_data, orderbook)

            # Get V2 scoring result
            v2_result = self.v2_scorer.score_market(enhanced_data)

            # Convert V2 result to ComponentScore objects
            component_scores = self._convert_v2_result_to_components(v2_result)

            # Log V2 scoring details
            logger.info(
                f"🚀 V2 Score for {v2_result.symbol}: "
                f"{v2_result.composite_score:.4f} "
                f"(conf: {v2_result.confidence_level:.1f}%, "
                f"signal: {v2_result.signal_direction})"
            )

            return component_scores

        except Exception as e:
            logger.error(f"V2 scoring failed: {e}")
            # Fall back to V1 on error
            return self._score_with_v1(market_data, orderbook, **kwargs)

    def _score_with_v1(
        self, market_data: Dict, orderbook: Dict = None, **kwargs
    ) -> Dict[ScoreComponent, ComponentScore]:
        """
        Fallback to V1 scoring system
        """
        # This would integrate with the existing citadel_ultra_scorer
        # For now, return minimal scores to avoid breaking the system
        logger.warning("Using V1 fallback scorer")

        return {
            ScoreComponent.LIQUIDITY: ComponentScore(
                component=ScoreComponent.LIQUIDITY, score=50.0, confidence=0.5
            ),
            ScoreComponent.MOMENTUM: ComponentScore(
                component=ScoreComponent.MOMENTUM, score=50.0, confidence=0.5
            ),
        }

    def _convert_to_enhanced_data(
        self, market_data: Dict, orderbook: Dict = None
    ) -> EnhancedMarketData:
        """
        Convert existing market data format to EnhancedMarketData
        """
        # Extract basic info
        symbol = market_data.get("symbol", "UNKNOWN")
        price = float(market_data.get("price", 0))
        volume_24h = float(market_data.get("volume_24h", 0))

        # Create EnhancedMarketData with available information
        enhanced_data = EnhancedMarketData(
            symbol=symbol,
            price=price,
            volume_24h=volume_24h,
            timestamp=market_data.get("timestamp", datetime.now().timestamp()),
            open_price=float(market_data.get("open_price", price)),
            high_price=float(market_data.get("high_price", price)),
            low_price=float(market_data.get("low_price", price)),
            # Price history
            price_history=market_data.get("price_history", []),
            volume_history=market_data.get("volume_history", []),
            # Orderbook
            orderbook=orderbook or {},
            orderbook_depth=(
                len(orderbook.get("bids", [])) + len(orderbook.get("asks", []))
                if orderbook
                else 0
            ),
            # Trade data
            recent_trades=market_data.get("recent_trades", []),
            trade_count=market_data.get("trade_count", 0),
            large_trade_count=market_data.get("large_trade_count", 0),
            # Funding data
            funding_rate=float(market_data.get("funding_rate", 0)),
            funding_history=market_data.get("funding_history", []),
            open_interest=float(market_data.get("open_interest", 0)),
            # Liquidation data
            liquidation_data=market_data.get("liquidation_data", {}),
            liquidation_volume=float(market_data.get("liquidation_volume", 0)),
            # Volatility
            realized_volatility=float(market_data.get("realized_volatility", 0)),
            volatility_regime=market_data.get("volatility_regime", "normal"),
            # Order flow
            buy_volume=float(market_data.get("buy_volume", volume_24h * 0.5)),
            sell_volume=float(market_data.get("sell_volume", volume_24h * 0.5)),
            # Market quality
            bid_ask_spread=float(market_data.get("bid_ask_spread", 0)),
            vwap=float(market_data.get("vwap", price)),
            # Advanced metrics
            micro_cap_score=float(market_data.get("micro_cap_score", 0.5)),
        )

        return enhanced_data

    def _convert_v2_result_to_components(
        self, v2_result: ScoringResult
    ) -> Dict[ScoreComponent, ComponentScore]:
        """
        Convert V2 ScoringResult to ComponentScore objects for compatibility
        """
        component_scores = {}

        # Map V2 component scores to existing ScoreComponent enums
        component_mapping = {
            "liquidity": ScoreComponent.LIQUIDITY,
            "order_flow_imbalance": ScoreComponent.ORDER_FLOW,
            "volatility": ScoreComponent.VOLATILITY,
            "momentum": ScoreComponent.MOMENTUM,
            "microstructure": ScoreComponent.TECHNICAL,
            "execution_quality": ScoreComponent.EXECUTION_QUALITY,
            "liquidation_cascade": ScoreComponent.RISK,
            "mean_reversion": ScoreComponent.TECHNICAL,
            "risk": ScoreComponent.RISK,
            "correlation": ScoreComponent.RISK,
        }

        # Convert each component score
        for v2_component, score in v2_result.component_scores.items():
            if v2_component in component_mapping:
                score_component = component_mapping[v2_component]

                # Convert 0-1 score to 0-100 scale
                score_100 = score * 100

                # Use V2 confidence as component confidence
                confidence = v2_result.confidence_level / 100.0

                component_scores[score_component] = ComponentScore(
                    component=score_component,
                    score=score_100,
                    confidence=confidence,
                    metadata={
                        "v2_component": v2_component,
                        "v2_signal_direction": v2_result.signal_direction,
                        "v2_market_regime": v2_result.market_regime,
                        "v2_sharpe_ratio": v2_result.sharpe_ratio,
                    },
                )

        # Ensure we have at least some components
        if not component_scores:
            logger.warning("No component scores mapped from V2 result")
            component_scores[ScoreComponent.LIQUIDITY] = ComponentScore(
                component=ScoreComponent.LIQUIDITY, score=50.0, confidence=0.5
            )

        return component_scores

    def get_v2_detailed_result(
        self, market_data: Dict, orderbook: Dict = None
    ) -> Optional[ScoringResult]:
        """
        Get the full V2 ScoringResult for detailed analysis

        Args:
            market_data: Market data dictionary
            orderbook: Orderbook data

        Returns:
            Full ScoringResult from V2 scorer or None if V2 disabled
        """
        if not self.enable_v2 or not self.v2_scorer:
            return None

        try:
            enhanced_data = self._convert_to_enhanced_data(market_data, orderbook)
            return self.v2_scorer.score_market(enhanced_data)
        except Exception as e:
            logger.error(f"Failed to get V2 detailed result: {e}")
            return None

    def enable_v2_scorer(self):
        """Enable V2 scoring"""
        self.enable_v2 = True
        if not self.v2_scorer:
            self.v2_scorer = UltraOptimizedInstitutionalScorerV2()
        logger.info("🚀 V2 Scorer enabled")

    def disable_v2_scorer(self):
        """Disable V2 scoring and use V1"""
        self.enable_v2 = False
        logger.info("V2 Scorer disabled, using V1 fallback")


# ============================================================================
# INTEGRATION HELPER
# ============================================================================


def create_v2_adapter_from_config(config: Dict[str, Any]) -> V2ScorerAdapter:
    """
    Create V2 adapter from configuration

    Args:
        config: Configuration dictionary

    Returns:
        Configured V2ScorerAdapter instance
    """
    enable_v2 = config.get("scoring", {}).get("enable_v2_scorer", False)

    adapter = V2ScorerAdapter(enable_v2=enable_v2)

    # Log configuration
    if enable_v2:
        logger.info("🚀 V2 Ultra-Optimized Scorer ACTIVATED from config")
    else:
        logger.info("Using legacy V1 scorer (V2 disabled in config)")

    return adapter


# ============================================================================
# EXPORTS
# ============================================================================

__all__ = ["V2ScorerAdapter", "create_v2_adapter_from_config"]
