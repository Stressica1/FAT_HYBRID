#!/usr/bin/env python3
"""
Liquidity-Aware Order Router
=============================

Optimizes order routing and execution using L3 liquidity analysis.
Minimizes market impact and maximizes execution quality.
"""

import time
import numpy as np
import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import deque
from enum import Enum

from ..strategies.advanced_l2_combo_scanner import L2ComboMetrics

logger = logging.getLogger(__name__)


class ExecutionStrategy(Enum):
    """Order execution strategies"""

    MARKET_IMMEDIATE = "market_immediate"  # Execute immediately at market
    LIMIT_PASSIVE = "limit_passive"  # Place passive limit orders
    ICEBERG_STEALTH = "iceberg_stealth"  # Use iceberg orders for hidden execution
    TWAP_SLICING = "twap_slicing"  # Time-weighted average price
    VWAP_EXECUTION = "vwap_execution"  # Volume-weighted average price
    LIQUIDITY_SEEKING = "liquidity_seeking"  # Seek best liquidity pockets
    MOMENTUM_FOLLOWING = "momentum_following"  # Follow momentum with market orders
    PATIENT_ACCUMULATION = "patient_accumulation"  # Patient accumulation over time


@dataclass
class RoutingSignals:
    """Liquidity-aware routing signals"""

    recommended_strategy: ExecutionStrategy
    confidence_score: float  # 0-1
    expected_slippage_bps: float
    execution_time_estimate_ms: float
    market_impact_estimate: float
    liquidity_score: float  # 0-1
    timing_optimal: bool
    size_recommendation: float  # Recommended order size
    slice_count: int  # Number of slices for large orders
    urgency_level: str  # low, medium, high, extreme
    routing_reason: str
    alternative_strategies: List[ExecutionStrategy] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


@dataclass
class ExecutionPlan:
    """Detailed execution plan for order routing"""

    strategy: ExecutionStrategy
    order_size: float
    slice_size: float
    slice_interval_seconds: int
    price_limit: Optional[float]
    time_limit_seconds: int
    max_slippage_bps: float
    hidden_liquidity_target: float
    execution_venues: List[str]
    contingency_plans: List[Dict[str, Any]] = field(default_factory=list)


class LiquidityAwareRouter:
    """Advanced order routing using L3 liquidity analysis"""

    def __init__(self, default_venue: str = "bitget"):
        """
        Initialize liquidity-aware router

        Args:
            default_venue: Default trading venue
        """
        self.default_venue = default_venue
        self.routing_history: deque = deque(maxlen=1000)
        self.performance_tracking: Dict[ExecutionStrategy, List[Dict]] = {}

        # Routing parameters
        self.large_order_threshold = 10000  # Orders larger than this need slicing
        self.urgent_execution_threshold = 0.7  # VPIN threshold for urgent execution
        self.liquidity_threshold = 0.6  # Minimum liquidity score for passive strategies
        self.iceberg_confidence_threshold = 0.5  # Minimum confidence for iceberg orders

        # Strategy performance weights
        self.strategy_weights = {
            ExecutionStrategy.MARKET_IMMEDIATE: 0.15,
            ExecutionStrategy.LIMIT_PASSIVE: 0.20,
            ExecutionStrategy.ICEBERG_STEALTH: 0.15,
            ExecutionStrategy.TWAP_SLICING: 0.15,
            ExecutionStrategy.VWAP_EXECUTION: 0.10,
            ExecutionStrategy.LIQUIDITY_SEEKING: 0.15,
            ExecutionStrategy.MOMENTUM_FOLLOWING: 0.05,
            ExecutionStrategy.PATIENT_ACCUMULATION: 0.05,
        }

    def calculate_optimal_routing(
        self,
        symbol: str,
        order_size: float,
        side: str,  # "buy" or "sell"
        urgency: str,  # "low", "medium", "high", "extreme"
        l3_metrics: L2ComboMetrics,
        current_price: float,
        market_depth: Dict[str, List] = None,
    ) -> RoutingSignals:
        """
        Calculate optimal order routing strategy

        Args:
            symbol: Trading symbol
            order_size: Order size in base currency
            side: Order side ("buy" or "sell")
            urgency: Execution urgency level
            l3_metrics: L3 market metrics
            current_price: Current market price
            market_depth: Order book depth data

        Returns:
            RoutingSignals with optimal strategy recommendation
        """
        try:
            # Extract L3 signals
            vpin_score = getattr(l3_metrics, "vpin_score", 0.5)
            trade_intensity = getattr(l3_metrics, "trade_intensity", 1.0)
            iceberg_confidence = getattr(l3_metrics, "iceberg_confidence", 0.3)
            timing_score = getattr(l3_metrics, "microstructure_timing_score", 0.5)
            market_impact = getattr(l3_metrics, "market_impact_score", 0.5)
            l3_confidence = getattr(l3_metrics, "l3_enhanced_confidence", 0.5)

            # Calculate liquidity score
            liquidity_score = self._calculate_liquidity_score(
                market_impact, l3_confidence, trade_intensity
            )

            # Determine optimal strategy
            strategy = self._select_execution_strategy(
                order_size,
                side,
                urgency,
                vpin_score,
                iceberg_confidence,
                timing_score,
                liquidity_score,
                market_depth,
            )

            # Calculate execution metrics
            expected_slippage = self._estimate_slippage(
                strategy, order_size, market_impact, vpin_score
            )
            execution_time = self._estimate_execution_time(
                strategy, order_size, trade_intensity
            )
            market_impact_estimate = self._estimate_market_impact(
                strategy, order_size, market_impact
            )

            # Determine size recommendations
            size_recommendation, slice_count = self._calculate_size_recommendation(
                strategy, order_size, liquidity_score, market_depth
            )

            # Calculate confidence score
            confidence_score = self._calculate_routing_confidence(
                strategy, vpin_score, timing_score, liquidity_score, l3_confidence
            )

            # Generate routing reason
            routing_reason = self._generate_routing_reason(
                strategy, urgency, vpin_score, liquidity_score, iceberg_confidence
            )

            # Get alternative strategies
            alternatives = self._get_alternative_strategies(
                strategy, order_size, liquidity_score
            )

            # Create routing signals
            signals = RoutingSignals(
                recommended_strategy=strategy,
                confidence_score=confidence_score,
                expected_slippage_bps=expected_slippage,
                execution_time_estimate_ms=execution_time,
                market_impact_estimate=market_impact_estimate,
                liquidity_score=liquidity_score,
                timing_optimal=timing_score > 0.7,
                size_recommendation=size_recommendation,
                slice_count=slice_count,
                urgency_level=urgency,
                routing_reason=routing_reason,
                alternative_strategies=alternatives,
            )

            # Log routing decision
            logger.info(
                f"🎯 ROUTING DECISION: {symbol} {side} {order_size:.0f} → {strategy.value} "
                f"(confidence: {confidence_score:.3f}, slippage: {expected_slippage:.1f}bps)"
            )

            return signals

        except Exception as e:
            logger.error(f"❌ Routing calculation failed: {e}")
            return self._get_fallback_routing_signals()

    def _calculate_liquidity_score(
        self, market_impact: float, l3_confidence: float, trade_intensity: float
    ) -> float:
        """Calculate overall liquidity score (0-1)"""
        # Lower market impact = higher liquidity
        impact_score = 1.0 - market_impact

        # Higher L3 confidence and trade intensity = better liquidity assessment
        confidence_score = l3_confidence
        intensity_score = min(trade_intensity / 5.0, 1.0)  # Normalize intensity

        # Weighted combination
        liquidity_score = (
            impact_score * 0.5 + confidence_score * 0.3 + intensity_score * 0.2
        )
        return max(0.0, min(1.0, liquidity_score))

    def _select_execution_strategy(
        self,
        order_size: float,
        side: str,
        urgency: str,
        vpin_score: float,
        iceberg_confidence: float,
        timing_score: float,
        liquidity_score: float,
        market_depth: Dict[str, List] = None,
    ) -> ExecutionStrategy:
        """Select optimal execution strategy based on market conditions"""

        # Emergency conditions - execute immediately
        if urgency == "extreme" or vpin_score > self.urgent_execution_threshold:
            return ExecutionStrategy.MARKET_IMMEDIATE

        # Large orders need sophisticated strategies
        if order_size > self.large_order_threshold:
            if urgency == "high":
                return ExecutionStrategy.TWAP_SLICING
            elif liquidity_score > self.liquidity_threshold:
                return ExecutionStrategy.VWAP_EXECUTION
            else:
                return ExecutionStrategy.ICEBERG_STEALTH

        # High iceberg confidence - use hidden execution
        if iceberg_confidence > self.iceberg_confidence_threshold and urgency in [
            "low",
            "medium",
        ]:
            return ExecutionStrategy.ICEBERG_STEALTH

        # Good timing and liquidity - use passive strategies
        if (
            timing_score > 0.7
            and liquidity_score > self.liquidity_threshold
            and urgency == "low"
        ):
            return ExecutionStrategy.LIMIT_PASSIVE

        # Medium urgency with good liquidity - seek best liquidity
        if urgency == "medium" and liquidity_score > 0.5:
            return ExecutionStrategy.LIQUIDITY_SEEKING

        # High urgency with momentum - follow momentum
        if urgency == "high" and vpin_score < 0.3:  # Low informed trading
            return ExecutionStrategy.MOMENTUM_FOLLOWING

        # Default strategies based on urgency
        if urgency == "low":
            return ExecutionStrategy.PATIENT_ACCUMULATION
        elif urgency == "medium":
            return ExecutionStrategy.LIMIT_PASSIVE
        else:  # high
            return ExecutionStrategy.TWAP_SLICING

    def _estimate_slippage(
        self,
        strategy: ExecutionStrategy,
        order_size: float,
        market_impact: float,
        vpin_score: float,
    ) -> float:
        """Estimate expected slippage in basis points"""
        base_slippage = market_impact * 50  # Convert to bps

        # Strategy-specific adjustments
        strategy_multipliers = {
            ExecutionStrategy.MARKET_IMMEDIATE: 1.5,
            ExecutionStrategy.LIMIT_PASSIVE: 0.3,
            ExecutionStrategy.ICEBERG_STEALTH: 0.5,
            ExecutionStrategy.TWAP_SLICING: 0.8,
            ExecutionStrategy.VWAP_EXECUTION: 0.7,
            ExecutionStrategy.LIQUIDITY_SEEKING: 0.6,
            ExecutionStrategy.MOMENTUM_FOLLOWING: 1.2,
            ExecutionStrategy.PATIENT_ACCUMULATION: 0.2,
        }

        strategy_multiplier = strategy_multipliers.get(strategy, 1.0)

        # Size adjustment
        size_multiplier = 1.0 + (order_size / self.large_order_threshold) * 0.5

        # VPIN adjustment (higher informed trading = higher slippage)
        vpin_multiplier = 1.0 + vpin_score * 0.5

        estimated_slippage = (
            base_slippage * strategy_multiplier * size_multiplier * vpin_multiplier
        )
        return max(0.0, estimated_slippage)

    def _estimate_execution_time(
        self, strategy: ExecutionStrategy, order_size: float, trade_intensity: float
    ) -> float:
        """Estimate execution time in milliseconds"""
        base_time = 1000  # 1 second base

        # Strategy-specific time multipliers
        strategy_multipliers = {
            ExecutionStrategy.MARKET_IMMEDIATE: 0.1,  # 100ms
            ExecutionStrategy.LIMIT_PASSIVE: 5.0,  # 5 seconds average
            ExecutionStrategy.ICEBERG_STEALTH: 10.0,  # 10 seconds
            ExecutionStrategy.TWAP_SLICING: 60.0,  # 1 minute
            ExecutionStrategy.VWAP_EXECUTION: 30.0,  # 30 seconds
            ExecutionStrategy.LIQUIDITY_SEEKING: 20.0,  # 20 seconds
            ExecutionStrategy.MOMENTUM_FOLLOWING: 0.5,  # 500ms
            ExecutionStrategy.PATIENT_ACCUMULATION: 120.0,  # 2 minutes
        }

        strategy_multiplier = strategy_multipliers.get(strategy, 1.0)

        # Size adjustment
        size_multiplier = 1.0 + (order_size / self.large_order_threshold)

        # Trade intensity adjustment (higher intensity = faster execution)
        intensity_multiplier = max(0.5, 2.0 / (1.0 + trade_intensity))

        execution_time = (
            base_time * strategy_multiplier * size_multiplier * intensity_multiplier
        )
        return max(100, execution_time)  # Minimum 100ms

    def _estimate_market_impact(
        self, strategy: ExecutionStrategy, order_size: float, market_impact: float
    ) -> float:
        """Estimate market impact of execution"""
        # Base impact from order size
        size_impact = (order_size / self.large_order_threshold) * market_impact

        # Strategy-specific impact multipliers
        strategy_multipliers = {
            ExecutionStrategy.MARKET_IMMEDIATE: 1.5,
            ExecutionStrategy.LIMIT_PASSIVE: 0.4,
            ExecutionStrategy.ICEBERG_STEALTH: 0.6,
            ExecutionStrategy.TWAP_SLICING: 0.8,
            ExecutionStrategy.VWAP_EXECUTION: 0.7,
            ExecutionStrategy.LIQUIDITY_SEEKING: 0.6,
            ExecutionStrategy.MOMENTUM_FOLLOWING: 1.2,
            ExecutionStrategy.PATIENT_ACCUMULATION: 0.3,
        }

        strategy_multiplier = strategy_multipliers.get(strategy, 1.0)

        estimated_impact = size_impact * strategy_multiplier
        return min(1.0, max(0.0, estimated_impact))

    def _calculate_size_recommendation(
        self,
        strategy: ExecutionStrategy,
        order_size: float,
        liquidity_score: float,
        market_depth: Dict[str, List] = None,
    ) -> Tuple[float, int]:
        """Calculate optimal order size and slice count"""
        # Base size adjustment based on liquidity
        liquidity_multiplier = 0.5 + liquidity_score * 0.5  # 0.5-1.0 range

        # Strategy-specific size recommendations
        if strategy == ExecutionStrategy.ICEBERG_STEALTH:
            # Iceberg orders should be smaller slices
            recommended_size = order_size * 0.1 * liquidity_multiplier
            slice_count = max(5, int(order_size / recommended_size))
        elif strategy == ExecutionStrategy.TWAP_SLICING:
            # TWAP uses equal slices
            slice_count = max(3, min(20, int(order_size / 5000)))  # 3-20 slices
            recommended_size = order_size / slice_count
        elif strategy == ExecutionStrategy.VWAP_EXECUTION:
            # VWAP uses volume-based slices
            slice_count = max(5, min(15, int(order_size / 3000)))  # 5-15 slices
            recommended_size = order_size / slice_count
        elif strategy in [
            ExecutionStrategy.LIMIT_PASSIVE,
            ExecutionStrategy.PATIENT_ACCUMULATION,
        ]:
            # Passive strategies use smaller sizes
            recommended_size = min(order_size, 2000 * liquidity_multiplier)
            slice_count = max(1, int(order_size / recommended_size))
        else:
            # Immediate execution - no slicing
            recommended_size = order_size
            slice_count = 1

        return recommended_size, slice_count

    def _calculate_routing_confidence(
        self,
        strategy: ExecutionStrategy,
        vpin_score: float,
        timing_score: float,
        liquidity_score: float,
        l3_confidence: float,
    ) -> float:
        """Calculate confidence in routing recommendation (0-1)"""
        # Base confidence from signal quality
        signal_confidence = np.mean(
            [
                1.0 - vpin_score,  # Lower VPIN is better
                timing_score,
                liquidity_score,
                l3_confidence,
            ]
        )

        # Strategy-specific confidence adjustments
        strategy_weights = {
            ExecutionStrategy.MARKET_IMMEDIATE: 0.9,  # High confidence (simple)
            ExecutionStrategy.LIMIT_PASSIVE: 0.7,  # Medium confidence
            ExecutionStrategy.ICEBERG_STEALTH: 0.6,  # Lower confidence (complex)
            ExecutionStrategy.TWAP_SLICING: 0.8,  # High confidence (proven)
            ExecutionStrategy.VWAP_EXECUTION: 0.7,  # Medium confidence
            ExecutionStrategy.LIQUIDITY_SEEKING: 0.6,  # Lower confidence
            ExecutionStrategy.MOMENTUM_FOLLOWING: 0.5,  # Lower confidence
            ExecutionStrategy.PATIENT_ACCUMULATION: 0.6,  # Medium confidence
        }

        strategy_confidence = strategy_weights.get(strategy, 0.7)

        # Historical performance adjustment
        historical_confidence = self._get_strategy_performance_confidence(strategy)

        # Combined confidence
        overall_confidence = (
            signal_confidence * 0.4
            + strategy_confidence * 0.3
            + historical_confidence * 0.3
        )

        return max(0.1, min(1.0, overall_confidence))

    def _get_strategy_performance_confidence(
        self, strategy: ExecutionStrategy
    ) -> float:
        """Get confidence based on historical strategy performance"""
        if (
            strategy not in self.performance_tracking
            or len(self.performance_tracking[strategy]) < 5
        ):
            return 0.7  # Default confidence

        recent_performance = self.performance_tracking[strategy][-10:]
        success_rate = sum(
            1 for p in recent_performance if p.get("success", False)
        ) / len(recent_performance)

        return max(0.3, success_rate)

    def _generate_routing_reason(
        self,
        strategy: ExecutionStrategy,
        urgency: str,
        vpin_score: float,
        liquidity_score: float,
        iceberg_confidence: float,
    ) -> str:
        """Generate human-readable reason for routing decision"""
        reasons = []

        if urgency == "extreme":
            reasons.append("extreme_urgency")
        elif urgency == "high":
            reasons.append("high_urgency")

        if vpin_score > 0.7:
            reasons.append("high_informed_trading")
        elif vpin_score < 0.3:
            reasons.append("low_informed_trading")

        if liquidity_score > 0.8:
            reasons.append("excellent_liquidity")
        elif liquidity_score < 0.4:
            reasons.append("poor_liquidity")

        if iceberg_confidence > 0.7:
            reasons.append("strong_hidden_liquidity")

        # Strategy-specific reasons
        strategy_reasons = {
            ExecutionStrategy.MARKET_IMMEDIATE: "immediate_execution_required",
            ExecutionStrategy.LIMIT_PASSIVE: "passive_execution_optimal",
            ExecutionStrategy.ICEBERG_STEALTH: "hidden_liquidity_available",
            ExecutionStrategy.TWAP_SLICING: "large_order_time_distribution",
            ExecutionStrategy.VWAP_EXECUTION: "volume_weighted_execution",
            ExecutionStrategy.LIQUIDITY_SEEKING: "best_liquidity_seeking",
            ExecutionStrategy.MOMENTUM_FOLLOWING: "momentum_following_strategy",
            ExecutionStrategy.PATIENT_ACCUMULATION: "patient_accumulation_approach",
        }

        reasons.append(strategy_reasons.get(strategy, "optimal_strategy"))

        return ", ".join(reasons)

    def _get_alternative_strategies(
        self,
        primary_strategy: ExecutionStrategy,
        order_size: float,
        liquidity_score: float,
    ) -> List[ExecutionStrategy]:
        """Get alternative execution strategies"""
        alternatives = []

        # Define strategy alternatives based on primary strategy
        strategy_alternatives = {
            ExecutionStrategy.MARKET_IMMEDIATE: [
                ExecutionStrategy.MOMENTUM_FOLLOWING,
                ExecutionStrategy.LIQUIDITY_SEEKING,
            ],
            ExecutionStrategy.LIMIT_PASSIVE: [
                ExecutionStrategy.LIQUIDITY_SEEKING,
                ExecutionStrategy.PATIENT_ACCUMULATION,
            ],
            ExecutionStrategy.ICEBERG_STEALTH: [
                ExecutionStrategy.TWAP_SLICING,
                ExecutionStrategy.VWAP_EXECUTION,
            ],
            ExecutionStrategy.TWAP_SLICING: [
                ExecutionStrategy.VWAP_EXECUTION,
                ExecutionStrategy.ICEBERG_STEALTH,
            ],
            ExecutionStrategy.VWAP_EXECUTION: [
                ExecutionStrategy.TWAP_SLICING,
                ExecutionStrategy.LIQUIDITY_SEEKING,
            ],
            ExecutionStrategy.LIQUIDITY_SEEKING: [
                ExecutionStrategy.LIMIT_PASSIVE,
                ExecutionStrategy.MOMENTUM_FOLLOWING,
            ],
            ExecutionStrategy.MOMENTUM_FOLLOWING: [
                ExecutionStrategy.MARKET_IMMEDIATE,
                ExecutionStrategy.LIQUIDITY_SEEKING,
            ],
            ExecutionStrategy.PATIENT_ACCUMULATION: [
                ExecutionStrategy.LIMIT_PASSIVE,
                ExecutionStrategy.LIQUIDITY_SEEKING,
            ],
        }

        alternatives = strategy_alternatives.get(primary_strategy, [])

        # Filter alternatives based on order size and liquidity
        filtered_alternatives = []
        for alt in alternatives:
            if alt == ExecutionStrategy.ICEBERG_STEALTH and order_size < 1000:
                continue  # Don't use iceberg for small orders
            if alt == ExecutionStrategy.TWAP_SLICING and order_size < 5000:
                continue  # Don't use TWAP for small orders
            if (
                alt
                in [
                    ExecutionStrategy.LIMIT_PASSIVE,
                    ExecutionStrategy.PATIENT_ACCUMULATION,
                ]
                and liquidity_score < 0.3
            ):
                continue  # Don't use passive strategies in poor liquidity

            filtered_alternatives.append(alt)

        return filtered_alternatives[:3]  # Return top 3 alternatives

    def create_execution_plan(
        self,
        routing_signals: RoutingSignals,
        symbol: str,
        side: str,
        current_price: float,
    ) -> ExecutionPlan:
        """
        Create detailed execution plan from routing signals

        Args:
            routing_signals: Routing analysis results
            symbol: Trading symbol
            side: Order side
            current_price: Current market price

        Returns:
            Detailed execution plan
        """
        try:
            strategy = routing_signals.recommended_strategy

            # Calculate plan parameters
            order_size = (
                routing_signals.size_recommendation * routing_signals.slice_count
            )
            slice_size = routing_signals.size_recommendation
            slice_interval = self._calculate_slice_interval(
                strategy, routing_signals.urgency_level
            )

            # Set price limits
            price_limit = self._calculate_price_limit(
                strategy, side, current_price, routing_signals.expected_slippage_bps
            )

            # Set time limits
            time_limit = int(
                routing_signals.execution_time_estimate_ms / 1000 * 2
            )  # 2x estimate

            # Set execution venues
            execution_venues = [self.default_venue]

            # Create contingency plans
            contingency_plans = self._create_contingency_plans(
                strategy,
                routing_signals.alternative_strategies,
                routing_signals.expected_slippage_bps,
            )

            # Create execution plan
            plan = ExecutionPlan(
                strategy=strategy,
                order_size=order_size,
                slice_size=slice_size,
                slice_interval_seconds=slice_interval,
                price_limit=price_limit,
                time_limit_seconds=time_limit,
                max_slippage_bps=routing_signals.expected_slippage_bps
                * 1.5,  # 50% buffer
                hidden_liquidity_target=getattr(
                    routing_signals, "iceberg_confidence", 0.3
                ),
                execution_venues=execution_venues,
                contingency_plans=contingency_plans,
            )

            logger.info(
                f"📋 EXECUTION PLAN: {symbol} {strategy.value} - "
                f"{routing_signals.slice_count} slices of {slice_size:.0f} "
                f"every {slice_interval}s"
            )

            return plan

        except Exception as e:
            logger.error(f"❌ Execution plan creation failed: {e}")
            return self._get_fallback_execution_plan()

    def _calculate_slice_interval(
        self, strategy: ExecutionStrategy, urgency: str
    ) -> int:
        """Calculate interval between order slices in seconds"""
        base_intervals = {
            ExecutionStrategy.TWAP_SLICING: 60,  # 1 minute
            ExecutionStrategy.VWAP_EXECUTION: 30,  # 30 seconds
            ExecutionStrategy.ICEBERG_STEALTH: 45,  # 45 seconds
            ExecutionStrategy.LIQUIDITY_SEEKING: 20,  # 20 seconds
            ExecutionStrategy.PATIENT_ACCUMULATION: 120,  # 2 minutes
        }

        base_interval = base_intervals.get(strategy, 60)

        # Adjust for urgency
        urgency_multipliers = {"low": 2.0, "medium": 1.0, "high": 0.5, "extreme": 0.1}

        urgency_multiplier = urgency_multipliers.get(urgency, 1.0)

        return max(5, int(base_interval * urgency_multiplier))

    def _calculate_price_limit(
        self,
        strategy: ExecutionStrategy,
        side: str,
        current_price: float,
        slippage_bps: float,
    ) -> Optional[float]:
        """Calculate price limit for execution"""
        if strategy in [
            ExecutionStrategy.MARKET_IMMEDIATE,
            ExecutionStrategy.MOMENTUM_FOLLOWING,
        ]:
            return None  # No price limit for market orders

        # Calculate limit price based on expected slippage
        slippage_pct = slippage_bps / 10000

        if side.lower() == "buy":
            limit_price = current_price * (1 + slippage_pct * 2)  # 2x buffer
        else:
            limit_price = current_price * (1 - slippage_pct * 2)  # 2x buffer

        return limit_price

    def _create_contingency_plans(
        self,
        primary_strategy: ExecutionStrategy,
        alternatives: List[ExecutionStrategy],
        slippage_bps: float,
    ) -> List[Dict[str, Any]]:
        """Create contingency plans for execution"""
        plans = []

        for i, alt_strategy in enumerate(alternatives[:2]):  # Top 2 alternatives
            plan = {
                "strategy": alt_strategy.value,
                "trigger_condition": f"slippage_exceeds_{slippage_bps * (i + 1):.0f}bps",
                "execution_delay_seconds": 30 * (i + 1),
                "size_adjustment": 0.8 - (i * 0.1),  # Reduce size for contingency
                "confidence_threshold": 0.6 - (i * 0.1),
            }
            plans.append(plan)

        return plans

    def _get_fallback_routing_signals(self) -> RoutingSignals:
        """Get fallback routing signals when calculation fails"""
        return RoutingSignals(
            recommended_strategy=ExecutionStrategy.MARKET_IMMEDIATE,
            confidence_score=0.3,
            expected_slippage_bps=50.0,
            execution_time_estimate_ms=1000,
            market_impact_estimate=0.5,
            liquidity_score=0.3,
            timing_optimal=False,
            size_recommendation=1000,
            slice_count=1,
            urgency_level="medium",
            routing_reason="fallback_error",
        )

    def _get_fallback_execution_plan(self) -> ExecutionPlan:
        """Get fallback execution plan when creation fails"""
        return ExecutionPlan(
            strategy=ExecutionStrategy.MARKET_IMMEDIATE,
            order_size=1000,
            slice_size=1000,
            slice_interval_seconds=1,
            price_limit=None,
            time_limit_seconds=60,
            max_slippage_bps=100.0,
            hidden_liquidity_target=0.0,
            execution_venues=[self.default_venue],
            contingency_plans=[],
        )
