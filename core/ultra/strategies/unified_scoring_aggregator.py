#!/usr/bin/env python3
"""
Unified Scoring Aggregator - Ultra High Impact Upgrades #16-20
==============================================================

Connects all metrics and AI components for unified scoring:
16. Unified scoring aggregator that connects all metrics
17. Real-time score updates to dashboard
18. AI predictions connected to scoring system
19. Performance attribution tracking
20. Automated metric validation system

Author: FATDOG Trading System
Version: 1.0.0
"""

import logging
import os
import time
import threading
from typing import Dict, List, Optional, Any, Callable, Tuple
from dataclasses import dataclass, field
from collections import deque
from enum import Enum
import statistics
import json

logger = logging.getLogger("UnifiedScoringAggregator")

# Import V2 scorer adapter
try:
    from src.ultra.strategies.v2_scorer_adapter import (
        V2ScorerAdapter,
        create_v2_adapter_from_config,
    )

    V2_AVAILABLE = True
except ImportError:
    V2_AVAILABLE = False
    V2ScorerAdapter = None
    create_v2_adapter_from_config = None
    logger.warning("V2 scorer adapter not available")


class ScoreComponent(Enum):
    """Score components tracked by the aggregator"""

    INSTITUTIONAL = "institutional"  # From citadel_ultra_scorer
    AI_PREDICTION = "ai_prediction"  # From AI models
    TECHNICAL = "technical"  # Technical indicators
    ORDER_FLOW = "order_flow"  # Order flow imbalance
    VOLATILITY = "volatility"  # Volatility regime
    LIQUIDITY = "liquidity"  # Liquidity scoring
    MOMENTUM = "momentum"  # Momentum scoring
    MEAN_REVERSION = "mean_reversion"  # Mean reversion signals
    EXECUTION_QUALITY = "execution"  # Execution quality
    RISK = "risk"  # Risk scoring

    # Professional 500Mbps signal components
    HIDDEN_VOLUME = "hidden_volume"  # Hidden/iceberg order detection
    TICK_MOMENTUM = "tick_momentum"  # Micro-level tick momentum
    CLUSTER_BREAKDOWN = "cluster_breakdown"  # Large order cluster detection
    SLOPE_MOMENTUM = "slope_momentum"  # Price slope/trend strength
    MARKET_DEPTH = "market_depth"  # Depth-weighted liquidity
    SPREAD_IMPACT = "spread_impact"  # Bid-ask spread impact


@dataclass
class ComponentScore:
    """Individual component score"""

    component: ScoreComponent
    score: float  # 0-100
    confidence: float  # 0-1
    timestamp: float = field(default_factory=time.time)
    metadata: Dict = field(default_factory=dict)


@dataclass
class UnifiedScore:
    """Aggregated unified score"""

    symbol: str
    final_score: float  # 0-100
    confidence: float  # 0-1
    direction: str  # "LONG", "SHORT", "NEUTRAL"
    components: Dict[str, ComponentScore] = field(default_factory=dict)

    # Performance tracking
    entry_price: Optional[float] = None
    current_price: Optional[float] = None
    unrealized_pnl: Optional[float] = None

    # Metadata
    timestamp: float = field(default_factory=time.time)
    is_valid: bool = True
    validation_errors: List[str] = field(default_factory=list)


@dataclass
class PerformanceAttribution:
    """
    UPGRADE #19: Performance Attribution Tracking

    Tracks which components contributed to trading performance
    """

    symbol: str
    trade_pnl: float
    component_contributions: Dict[str, float] = field(default_factory=dict)
    entry_score: float = 0.0
    exit_score: float = 0.0
    holding_time_minutes: float = 0.0
    timestamp: float = field(default_factory=time.time)


@dataclass
class MetricValidation:
    """
    UPGRADE #20: Metric Validation Result
    """

    metric_name: str
    is_valid: bool
    value: float
    expected_range: Tuple[float, float]
    error_message: Optional[str] = None
    timestamp: float = field(default_factory=time.time)


class UnifiedScoringAggregator:
    """
    UPGRADES #16-20: Unified Scoring Aggregator

    Connects all scoring components and provides:
    - Unified score calculation
    - Real-time dashboard updates
    - AI prediction integration
    - Performance attribution
    - Automated metric validation
    """

    # Component weights (must sum to 100)
    DEFAULT_WEIGHTS = {
        ScoreComponent.MOMENTUM: 35.0,  # Best discriminator (19-88 range)
        ScoreComponent.ORDER_FLOW: 25.0,  # Key signal (36-47 range)
        ScoreComponent.INSTITUTIONAL: 20.0,  # Smart money (33-92 range)
        ScoreComponent.MARKET_DEPTH: 15.0,  # Depth-weighted liquidity (10-90 range)
        ScoreComponent.VOLATILITY: 5.0,  # Reduced since capped at 100
        # REMOVED due to poor discrimination:
        # ScoreComponent.EXECUTION_QUALITY: 0  # Range 20-56, too narrow
        # ScoreComponent.RISK: 0               # Always 84-97, no signal
        # ScoreComponent.LIQUIDITY: 0          # Not calculated
        # ScoreComponent.ALPHA_DECAY: 0        # Broken (negative values)
    }

    # Validate default weights sum to 100
    assert (
        abs(sum(DEFAULT_WEIGHTS.values()) - 100) < 0.01
    ), f"DEFAULT_WEIGHTS must sum to 100, got {sum(DEFAULT_WEIGHTS.values())}"

    # Mapping from config keys to ScoreComponent enums
    CONFIG_KEY_MAPPING = {
        # Standard mappings
        "liquidity": ScoreComponent.LIQUIDITY,
        "execution": ScoreComponent.EXECUTION_QUALITY,
        "order_flow": ScoreComponent.ORDER_FLOW,
        "volatility": ScoreComponent.VOLATILITY,
        "momentum": ScoreComponent.MOMENTUM,
        "institutional": ScoreComponent.INSTITUTIONAL,
        "ai_prediction": ScoreComponent.AI_PREDICTION,
        "mean_reversion": ScoreComponent.MEAN_REVERSION,
        "risk": ScoreComponent.RISK,
        # Professional 500Mbps mappings
        "orderbook_imbalance": ScoreComponent.ORDER_FLOW,
        "flow_toxicity": ScoreComponent.ORDER_FLOW,
        "hidden_volume": ScoreComponent.HIDDEN_VOLUME,
        "tick_momentum": ScoreComponent.TICK_MOMENTUM,
        "slope_momentum": ScoreComponent.SLOPE_MOMENTUM,
        "cumulative_delta": ScoreComponent.MEAN_REVERSION,
        "market_depth": ScoreComponent.MARKET_DEPTH,
        "cluster_breakdown": ScoreComponent.CLUSTER_BREAKDOWN,
        "volatility_regime": ScoreComponent.VOLATILITY,
        "spread_impact": ScoreComponent.SPREAD_IMPACT,
    }

    def __init__(
        self,
        weights: Optional[Dict[ScoreComponent, float]] = None,
        dashboard_callback: Optional[Callable] = None,
        config: Optional[Dict[str, Any]] = None,
        signal_config_loader: Optional["SignalConfigLoader"] = None,
    ):
        # Store signal config loader for dynamic weights
        self.signal_config_loader = signal_config_loader

        # Load weights from config if available
        if signal_config_loader:
            config_weights = signal_config_loader.get_signal_weights()
            mapped_weights = self._map_config_weights(config_weights)
            if mapped_weights:
                weights = mapped_weights

        # Validate and normalize weights
        if weights:
            total = sum(weights.values())
            if abs(total - 100) > 0.01:
                logger.warning(f"Weights sum to {total}, normalizing to 100")
                weights = {k: v * (100 / total) for k, v in weights.items()}

        self.weights = weights or self.DEFAULT_WEIGHTS.copy()
        self.dashboard_callback = dashboard_callback
        self.config = config or {}

        # Initialize thread lock for thread safety
        import threading

        self._lock = threading.RLock()

        # Initialize validation history for metric validation
        from collections import deque

        self.validation_history: deque = deque(maxlen=500)

        # Score storage - move from __post_init__ to fix initialization order
        self.scores: Dict[str, UnifiedScore] = {}
        self.score_history: Dict[str, deque] = {}  # Per-symbol history

        # Performance attribution
        self.attributions: deque = deque(maxlen=1000)
        self.component_performance: Dict[str, List[float]] = {
            c.value: [] for c in ScoreComponent
        }

        # Real-time update tracking
        self.last_update_time = time.time()
        self.updates_per_second = 0.0
        self.total_updates = 0

        # Log loaded weights
        logger.info(f"Using signal weights: {self.weights}")
        logger.info(
            f"Signal config: {signal_config_loader.signal_config_name if signal_config_loader else 'Default'}"
        )

        logger.info("═" * 60)
        logger.info("UNIFIED SCORING AGGREGATOR INITIALIZED")
        logger.info("═" * 60)
        self._log_weights()

    def _map_config_weights(
        self, config_weights: Dict[str, float]
    ) -> Optional[Dict[ScoreComponent, float]]:
        """Map config weights to ScoreComponent enums"""
        mapped_weights = {}

        for config_key, weight in config_weights.items():
            if config_key in self.CONFIG_KEY_MAPPING:
                component = self.CONFIG_KEY_MAPPING[config_key]
                # If multiple config keys map to same component, sum their weights
                if component in mapped_weights:
                    mapped_weights[component] += weight
                else:
                    mapped_weights[component] = weight
            else:
                logger.warning(f"Unknown signal weight key: {config_key}")

        if mapped_weights:
            logger.info(f"Mapped config weights: {mapped_weights}")
            return mapped_weights

        return None

    def __post_init__(self):
        """Post-initialization setup"""
        # Initialize V2 scorer adapter if available
        self.v2_adapter = None
        if V2_AVAILABLE and V2ScorerAdapter is not None:
            self.v2_adapter = create_v2_adapter_from_config(self.config)
        else:
            # Create a simple fallback object with the same interface
            class V1FallbackAdapter:
                def __init__(self):
                    self.enable_v2 = False

                def score_market(self, market_data, orderbook=None, **kwargs):
                    # Return minimal V1-style scores
                    from .unified_scoring_aggregator import (
                        ComponentScore,
                        ScoreComponent,
                    )

                    return {
                        ScoreComponent.LIQUIDITY: ComponentScore(
                            component=ScoreComponent.LIQUIDITY,
                            score=50.0,
                            confidence=0.5,
                        )
                    }

                def get_v2_detailed_result(self, market_data, orderbook=None):
                    return None

            self.v2_adapter = V1FallbackAdapter()
            logger.warning("V2 scorer not available, using V1 fallback")

        # Metric validation
        self.validation_rules: Dict[str, Tuple[float, float]] = {
            "final_score": (0, 100),
            "confidence": (0, 1),
            "order_flow": (0, 100),
            "volatility": (0, 100),
            "liquidity": (0, 100),
            "momentum": (0, 100),
        }

        # Thread safety
        self._lock = threading.RLock()

        logger.info("═" * 60)
        logger.info("UNIFIED SCORING AGGREGATOR INITIALIZED")
        logger.info("═" * 60)
        self._log_weights()

    def _log_weights(self):
        """Log current weight configuration"""
        logger.info("Score Component Weights:")
        for component, weight in sorted(
            self.weights.items(), key=lambda x: x[1], reverse=True
        ):
            logger.info(f"  {component.value}: {weight}%")

    def calculate_unified_score(
        self,
        symbol: str,
        component_scores: Dict[ScoreComponent, Tuple[float, float]],
        direction_hint: str = "NEUTRAL",
        market_data: Optional[Dict] = None,
    ) -> UnifiedScore:
        """
        UPGRADE #16: Calculate unified score from all components

        Args:
            symbol: Trading symbol
            component_scores: Dict of component -> (score, confidence)
            direction_hint: Suggested direction from analysis
            market_data: Optional market data for validation

        Returns:
            UnifiedScore with aggregated metrics
        """
        with self._lock:
            start_time = time.time()

            # Create component score objects
            components = {}
            component_objs: Dict[ScoreComponent, ComponentScore] = {}
            for component, comp_score in component_scores.items():
                # Handle both tuple format (legacy) and ComponentScore format (V2)
                if isinstance(comp_score, tuple):
                    score, confidence = comp_score
                    cs = ComponentScore(
                        component=component, score=score, confidence=confidence
                    )
                    components[component.value] = cs
                    component_objs[component] = cs
                elif hasattr(comp_score, "score") and hasattr(comp_score, "confidence"):
                    # Already a ComponentScore object
                    components[component.value] = comp_score
                    component_objs[component] = comp_score
                else:
                    logger.warning(
                        f"Invalid component score format for {component}: {type(comp_score)}"
                    )
                    continue

            # Calculate weighted sum with confidence weighting
            weighted_sum = 0.0
            total_weight = 0.0
            confidence_sum = 0.0
            weighted_component_count = 0

            # Debug: Log component details
            if os.environ.get("FATDOG_VERBOSE") == "1":
                logger.info(f"🔍 COMPONENTS: {len(component_scores)} components")

            for component, raw_comp_score in component_scores.items():
                if component not in self.weights:
                    continue

                weight = self.weights[component]

                if isinstance(raw_comp_score, tuple):
                    score, conf = raw_comp_score
                elif hasattr(raw_comp_score, "score") and hasattr(
                    raw_comp_score, "confidence"
                ):
                    score = raw_comp_score.score
                    conf = raw_comp_score.confidence
                else:
                    continue

                # Weight by both score weight and confidence
                effective_weight = weight * conf
                weighted_sum += score * effective_weight
                total_weight += effective_weight
                confidence_sum += conf
                weighted_component_count += 1

                # Debug: Log each component
                if os.environ.get("FATDOG_VERBOSE") == "1":
                    try:
                        comp_name = component.name
                    except Exception:
                        comp_name = str(component)
                    print(
                        f"🔍 {comp_name}: score={score:.1f}, weight={weight:.1f}, conf={conf:.2f}, eff_weight={effective_weight:.2f}, contribution={score * effective_weight:.2f}"
                    )

            # Calculate final score
            if total_weight > 0:
                final_score = weighted_sum / total_weight
                # Debug: Log the calculation
                if os.environ.get("FATDOG_VERBOSE") == "1":
                    print(
                        f"🔍 SCORE CALC: weighted_sum={weighted_sum:.2f}, total_weight={total_weight:.2f}, final_score={final_score:.2f}"
                    )
            else:
                final_score = 50.0  # Neutral
                if os.environ.get("FATDOG_VERBOSE") == "1":
                    logger.info(f"🔍 SCORE CALC: No weights - using neutral 50.0")

            # Calculate overall confidence
            overall_confidence = (
                confidence_sum / weighted_component_count
                if weighted_component_count > 0
                else 0.5
            )

            # Determine direction from score
            if final_score >= 65:
                direction = direction_hint if direction_hint != "NEUTRAL" else "LONG"
            elif final_score <= 35:
                direction = "SHORT" if direction_hint != "LONG" else direction_hint
            else:
                direction = "NEUTRAL"

            # Validate the score
            validation_errors = self._validate_score(
                final_score, overall_confidence, component_scores
            )

            # Create unified score
            unified_score = UnifiedScore(
                symbol=symbol,
                final_score=final_score,
                confidence=overall_confidence,
                direction=direction,
                components=components,
                is_valid=len(validation_errors) == 0,
                validation_errors=validation_errors,
            )

            # Store score
            self.scores[symbol] = unified_score

            # Update history
            if symbol not in self.score_history:
                self.score_history[symbol] = deque(maxlen=100)
            self.score_history[symbol].append(unified_score)

            # Track updates
            self.total_updates += 1
            self._update_rate_tracking()

            # UPGRADE #17: Real-time dashboard update
            self._update_dashboard(unified_score)

            calc_time = (time.time() - start_time) * 1000
            logger.debug(
                f"Unified score for {symbol}: {final_score:.1f} ({calc_time:.1f}ms)"
            )

            return unified_score

    def integrate_ai_prediction(
        self,
        symbol: str,
        ai_score: float,
        ai_confidence: float,
        ai_direction: str,
        ai_metadata: Optional[Dict] = None,
    ) -> Optional[UnifiedScore]:
        """
        UPGRADE #18: Integrate AI predictions into scoring

        Updates existing score with AI prediction or creates new one
        """
        with self._lock:
            # Create or update AI component
            ai_component = ComponentScore(
                component=ScoreComponent.AI_PREDICTION,
                score=ai_score,
                confidence=ai_confidence,
                metadata=ai_metadata or {},
            )

            # Get existing score or create minimal one
            if symbol in self.scores:
                unified = self.scores[symbol]
                unified.components[ScoreComponent.AI_PREDICTION.value] = ai_component

                # Recalculate with AI component
                component_scores = {}
                for comp_name, comp_score in unified.components.items():
                    try:
                        component_enum = ScoreComponent(comp_name)
                        component_scores[component_enum] = ComponentScore(
                            component=component_enum,
                            score=comp_score.score,
                            confidence=comp_score.confidence,
                        )
                    except ValueError:
                        continue

                # Recalculate
                return self.calculate_unified_score(
                    symbol=symbol,
                    component_scores=component_scores,
                    direction_hint=ai_direction,
                )
            else:
                # Create new score with just AI component
                component_scores = {
                    ScoreComponent.AI_PREDICTION: ComponentScore(
                        component=ScoreComponent.AI_PREDICTION,
                        score=ai_score,
                        confidence=ai_confidence,
                    )
                }
                return self.calculate_unified_score(
                    symbol=symbol,
                    component_scores=component_scores,
                    direction_hint=ai_direction,
                )

    def record_trade_performance(
        self,
        symbol: str,
        trade_pnl: float,
        entry_time: float,
        exit_time: float,
        entry_price: float,
        exit_price: float,
    ):
        """
        UPGRADE #19: Performance Attribution Tracking

        Records trade performance and attributes to score components
        """
        with self._lock:
            # Get entry score if available
            entry_score = None
            if symbol in self.score_history and self.score_history[symbol]:
                # Find score closest to entry time
                for score in self.score_history[symbol]:
                    if abs(score.timestamp - entry_time) < 60:  # Within 1 minute
                        entry_score = score
                        break

            if not entry_score:
                logger.warning(f"No entry score found for {symbol} at {entry_time}")
                return

            # Calculate component contributions
            contributions = {}
            total_weight = sum(self.weights.values())

            for component, weight in self.weights.items():
                comp_name = component.value
                if comp_name in entry_score.components:
                    comp_score = entry_score.components[comp_name]

                    # Contribution = (component_score - 50) * weight * pnl_sign
                    # Positive contribution if score predicted correctly
                    pnl_sign = 1 if trade_pnl > 0 else -1
                    score_delta = (comp_score.score - 50) / 50  # Normalize to -1 to 1

                    contribution = score_delta * (weight / total_weight) * pnl_sign
                    contributions[comp_name] = contribution

                    # Track component performance
                    self.component_performance[comp_name].append(contribution)

            # Create attribution record
            attribution = PerformanceAttribution(
                symbol=symbol,
                trade_pnl=trade_pnl,
                component_contributions=contributions,
                entry_score=entry_score.final_score,
                exit_score=self.scores.get(symbol, entry_score).final_score,
                holding_time_minutes=(exit_time - entry_time) / 60,
            )

            self.attributions.append(attribution)

            logger.info(f"📊 Attribution recorded for {symbol}: PnL=${trade_pnl:.2f}")

    def _validate_score(
        self,
        final_score: float,
        confidence: float,
        component_scores: Dict[ScoreComponent, Tuple[float, float]],
    ) -> List[str]:
        """
        UPGRADE #20: Automated Metric Validation

        Validates scores against expected ranges
        """
        errors = []

        # Validate final score
        if not (0 <= final_score <= 100):
            errors.append(f"Final score {final_score} out of range [0, 100]")

        # Validate confidence
        if not (0 <= confidence <= 1):
            errors.append(f"Confidence {confidence} out of range [0, 1]")

        # Validate component scores
        for component, comp_score in component_scores.items():
            # Handle both tuple format (legacy) and ComponentScore format (V2)
            if isinstance(comp_score, tuple):
                score, conf = comp_score
            elif hasattr(comp_score, "score") and hasattr(comp_score, "confidence"):
                score = comp_score.score
                conf = comp_score.confidence
            else:
                errors.append(f"{component.value} has invalid score format")
                continue

            if not (0 <= score <= 100):
                errors.append(f"{component.value} score {score} out of range [0, 100]")
            if not (0 <= conf <= 1):
                errors.append(
                    f"{component.value} confidence {conf} out of range [0, 1]"
                )

        # Record validations
        for error in errors:
            validation = MetricValidation(
                metric_name="unified_score",
                is_valid=False,
                value=final_score,
                expected_range=(0, 100),
                error_message=error,
            )
            self.validation_history.append(validation)

        if not errors:
            validation = MetricValidation(
                metric_name="unified_score",
                is_valid=True,
                value=final_score,
                expected_range=(0, 100),
            )
            self.validation_history.append(validation)

        return errors

    def validate_metric(
        self,
        metric_name: str,
        value: float,
        expected_range: Optional[Tuple[float, float]] = None,
    ) -> MetricValidation:
        """
        UPGRADE #20: Validate individual metric
        """
        if expected_range is None:
            expected_range = self.validation_rules.get(metric_name, (0, 100))

        min_val, max_val = expected_range
        is_valid = min_val <= value <= max_val

        error_msg = None
        if not is_valid:
            error_msg = (
                f"{metric_name} value {value} outside range [{min_val}, {max_val}]"
            )

        validation = MetricValidation(
            metric_name=metric_name,
            is_valid=is_valid,
            value=value,
            expected_range=expected_range,
            error_message=error_msg,
        )

        self.validation_history.append(validation)
        return validation

    def _update_dashboard(self, unified_score: UnifiedScore):
        """
        UPGRADE #17: Update dashboard with real-time scores
        """
        if self.dashboard_callback:
            try:
                self.dashboard_callback(
                    {
                        "symbol": unified_score.symbol,
                        "score": unified_score.final_score,
                        "confidence": unified_score.confidence,
                        "direction": unified_score.direction,
                        "components": {
                            k: {"score": v.score, "confidence": v.confidence}
                            for k, v in unified_score.components.items()
                        },
                        "is_valid": unified_score.is_valid,
                        "timestamp": unified_score.timestamp,
                    }
                )
            except Exception as e:
                logger.error(f"Dashboard update failed: {e}")

    def _update_rate_tracking(self):
        """Track update rate"""
        current_time = time.time()
        elapsed = current_time - self.last_update_time

        if elapsed >= 1.0:
            # Update rate calculation
            self.updates_per_second = self.total_updates / elapsed
            self.total_updates = 0
            self.last_update_time = current_time

    # =========================================================================
    # PUBLIC API: Getters
    # =========================================================================

    def get_score(self, symbol: str) -> Optional[UnifiedScore]:
        """Get current score for a symbol"""
        return self.scores.get(symbol)

    def get_all_scores(self) -> Dict[str, UnifiedScore]:
        """Get all current scores"""
        return self.scores.copy()

    def get_top_scores(self, n: int = 10, direction: str = None) -> List[UnifiedScore]:
        """Get top N scores, optionally filtered by direction"""
        scores = list(self.scores.values())

        if direction:
            scores = [s for s in scores if s.direction == direction]

        # Sort by score (descending) and confidence
        scores.sort(key=lambda x: (x.final_score, x.confidence), reverse=True)

        return scores[:n]

    def get_component_performance(self) -> Dict[str, Dict[str, float]]:
        """Get performance statistics for each component"""
        performance = {}

        for component, contributions in self.component_performance.items():
            if contributions:
                performance[component] = {
                    "mean": statistics.mean(contributions),
                    "std": (
                        statistics.stdev(contributions) if len(contributions) > 1 else 0
                    ),
                    "count": len(contributions),
                    "positive_rate": sum(1 for c in contributions if c > 0)
                    / len(contributions),
                    "total_contribution": sum(contributions),
                }
            else:
                performance[component] = {
                    "mean": 0,
                    "std": 0,
                    "count": 0,
                    "positive_rate": 0,
                    "total_contribution": 0,
                }

        return performance

    def get_validation_summary(self) -> Dict[str, Any]:
        """Get validation statistics summary"""
        if not self.validation_history:
            return {"total_validations": 0, "valid_rate": 1.0, "errors": []}

        validations = list(self.validation_history)
        total = len(validations)
        valid = sum(1 for v in validations if v.is_valid)

        recent_errors = [
            v.error_message
            for v in validations[-20:]
            if not v.is_valid and v.error_message
        ]

        return {
            "total_validations": total,
            "valid_count": valid,
            "invalid_count": total - valid,
            "valid_rate": valid / total if total > 0 else 1.0,
            "recent_errors": recent_errors,
        }

    def get_attribution_summary(self) -> Dict[str, Any]:
        """Get performance attribution summary"""
        if not self.attributions:
            return {"total_trades": 0, "total_pnl": 0, "component_contributions": {}}

        attributions = list(self.attributions)

        # Aggregate by component
        component_totals = {}
        for attr in attributions:
            for comp, contrib in attr.component_contributions.items():
                if comp not in component_totals:
                    component_totals[comp] = {"total": 0, "count": 0}
                component_totals[comp]["total"] += contrib
                component_totals[comp]["count"] += 1

        return {
            "total_trades": len(attributions),
            "total_pnl": sum(a.trade_pnl for a in attributions),
            "average_pnl": statistics.mean([a.trade_pnl for a in attributions]),
            "winning_rate": sum(1 for a in attributions if a.trade_pnl > 0)
            / len(attributions),
            "component_contributions": {
                k: v["total"] / v["count"] if v["count"] > 0 else 0
                for k, v in component_totals.items()
            },
        }

    def get_statistics(self) -> Dict[str, Any]:
        """Get aggregator statistics"""
        return {
            "total_symbols_tracked": len(self.scores),
            "total_score_history": sum(len(h) for h in self.score_history.values()),
            "updates_per_second": self.updates_per_second,
            "validation_summary": self.get_validation_summary(),
            "attribution_summary": self.get_attribution_summary(),
            "component_performance": self.get_component_performance(),
        }

    def adjust_weights(self, new_weights: Dict[ScoreComponent, float]):
        """Adjust component weights (must sum to 100)"""
        total = sum(new_weights.values())
        if abs(total - 100) > 0.01:
            logger.warning(f"Weights sum to {total}, normalizing to 100")
            factor = 100 / total
            new_weights = {k: v * factor for k, v in new_weights.items()}

        with self._lock:
            self.weights = new_weights
            logger.info("Weights updated:")
            self._log_weights()


# Integration helper class
class ScoringIntegrator:
    """
    Helper class to integrate existing scorers with the aggregator
    """

    def __init__(self, aggregator: UnifiedScoringAggregator):
        self.aggregator = aggregator
        self.institutional_scorer = None
        self.ai_manager = None

    def set_institutional_scorer(self, scorer):
        """Set the institutional scorer (citadel_ultra_scorer)"""
        self.institutional_scorer = scorer

    def set_ai_manager(self, ai_manager):
        """Set the AI model manager"""
        self.ai_manager = ai_manager

    def calculate_integrated_score(
        self,
        symbol: str,
        market_data,  # MarketData from citadel_ultra_scorer
        orderbook_200: Optional[Dict] = None,
        trade_history: Optional[List] = None,
    ) -> UnifiedScore:
        """
        Calculate integrated score using all available scorers
        """
        component_scores = {}
        direction_hint = "NEUTRAL"

        # Try V2 scorer first if enabled
        if self.aggregator.v2_adapter and self.aggregator.v2_adapter.enable_v2:
            try:
                # Convert market_data to dict format for V2 adapter
                market_dict = {
                    "symbol": symbol,
                    "price": getattr(market_data, "price", 0),
                    "volume_24h": getattr(market_data, "volume_24h", 0),
                    "open_price": getattr(market_data, "open_price", 0),
                    "high_price": getattr(market_data, "high_price", 0),
                    "low_price": getattr(market_data, "low_price", 0),
                    "price_history": getattr(market_data, "price_history", []),
                    "volume_history": getattr(market_data, "volume_history", []),
                    "bid_ask_spread": getattr(market_data, "bid_ask_spread", 0),
                    "vwap": getattr(market_data, "vwap", 0),
                    "funding_rate": getattr(market_data, "funding_rate", 0),
                    "open_interest": getattr(market_data, "open_interest", 0),
                    "realized_volatility": getattr(
                        market_data, "realized_volatility", 0
                    ),
                    "volatility_regime": getattr(
                        market_data, "volatility_regime", "normal"
                    ),
                    "buy_volume": getattr(market_data, "buy_volume", 0),
                    "sell_volume": getattr(market_data, "sell_volume", 0),
                    "trade_count": getattr(market_data, "trade_count", 0),
                    "large_trade_count": getattr(market_data, "large_trade_count", 0),
                    "liquidation_volume": getattr(market_data, "liquidation_volume", 0),
                }

                # Use V2 scorer
                v2_components = self.aggregator.v2_adapter.score_market(
                    market_dict, orderbook_200
                )

                # Add V2 components
                component_scores.update(v2_components)

                # Get V2 detailed result for direction hint
                v2_result = self.aggregator.v2_adapter.get_v2_detailed_result(
                    market_dict, orderbook_200
                )
                if v2_result:
                    direction_hint = v2_result.signal_direction

                logger.info(f"✅ V2 scoring successful for {symbol}")

            except Exception as e:
                logger.error(f"V2 scoring failed for {symbol}: {e}")
                # Fall back to V1 scoring

        # Get institutional score (V1 fallback or additional component)
        if self.institutional_scorer:
            try:
                inst_score = self.institutional_scorer.calculate_composite_score(
                    market_data, orderbook_200, trade_history
                )
                # Convert to 0-100 scale
                component_scores[ScoreComponent.INSTITUTIONAL] = ComponentScore(
                    component=ScoreComponent.INSTITUTIONAL,
                    score=inst_score * 100,
                    confidence=0.8,
                )

                # Determine direction from momentum
                if hasattr(market_data, "price_change_pct"):
                    if market_data.price_change_pct > 1:
                        direction_hint = "LONG"
                    elif market_data.price_change_pct < -1:
                        direction_hint = "SHORT"

            except Exception as e:
                logger.warning(f"Institutional scoring failed: {e}")

        # Get AI prediction
        if self.ai_manager:
            try:
                # Prepare features
                if hasattr(self.ai_manager, "prepare_features"):
                    features = self.ai_manager.prepare_features(market_data.__dict__)
                else:
                    features = [0.0] * 10

                # Get AI position size (as proxy for confidence)
                ai_size = self.ai_manager.get_position_size(features)
                ai_score = ai_size * 100 * 20  # Scale to 0-100 range
                ai_score = max(0, min(100, ai_score))

                component_scores[ScoreComponent.AI_PREDICTION] = ComponentScore(
                    component=ScoreComponent.AI_PREDICTION,
                    score=ai_score,
                    confidence=0.7,
                )

            except Exception as e:
                logger.warning(f"AI prediction failed: {e}")

        # Add placeholder scores for other components
        component_scores[ScoreComponent.ORDER_FLOW] = ComponentScore(
            component=ScoreComponent.ORDER_FLOW,
            score=60,
            confidence=0.6,
        )
        component_scores[ScoreComponent.VOLATILITY] = ComponentScore(
            component=ScoreComponent.VOLATILITY,
            score=50,
            confidence=0.5,
        )
        component_scores[ScoreComponent.LIQUIDITY] = ComponentScore(
            component=ScoreComponent.LIQUIDITY,
            score=70,
            confidence=0.7,
        )
        component_scores[ScoreComponent.MOMENTUM] = ComponentScore(
            component=ScoreComponent.MOMENTUM,
            score=55,
            confidence=0.5,
        )

        return self.aggregator.calculate_unified_score(
            symbol=symbol,
            component_scores=component_scores,
            direction_hint=direction_hint,
            market_data=(
                market_data.__dict__ if hasattr(market_data, "__dict__") else None
            ),
        )


# Factory functions
def create_unified_aggregator(
    weights: Optional[Dict[ScoreComponent, float]] = None,
    dashboard_callback: Optional[Callable] = None,
) -> UnifiedScoringAggregator:
    """Create a unified scoring aggregator"""
    return UnifiedScoringAggregator(
        weights=weights, dashboard_callback=dashboard_callback
    )


def create_scoring_integrator(
    aggregator: UnifiedScoringAggregator,
) -> ScoringIntegrator:
    """Create a scoring integrator"""
    return ScoringIntegrator(aggregator)
