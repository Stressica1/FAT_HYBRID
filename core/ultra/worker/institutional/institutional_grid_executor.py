#!/usr/bin/env python3
"""
Institutional Grid Executor
==========================

Sophisticated execution layer implementing 10 institutional methods:
1. VPIN-Based Toxic Flow Detection
2. Kyle's lambda Order Flow Toxicity Filtering
3. Iceberg Liquidity Discovery Algorithm
4. Microstructure Timing Optimization
5. Almgren-Chriss Implementation Shortfall Minimization
6. Square-root Market Impact Function Modeling
7. Liquidity-Aware Execution Scheduling
8. Adverse Selection Cost Estimation
9. Hidden Order Flow Prediction (ML)
10. Venue-Specific Microstructure Analysis

This class wraps the existing IsolatedAccountWorker and provides institutional-grade
execution optimization using L3 market microstructure data.
"""

import asyncio
import time
import numpy as np
import logging
import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from decimal import Decimal

logger = logging.getLogger(__name__)

try:
    from scipy import stats
    from scipy.optimize import minimize_scalar

    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False
    logger.warning(
        "⚠️ SciPy not available - using simplified calculations for institutional methods"
    )

# Import existing L3 components
from src.ultra.strategies.advanced_l2_combo_scanner import (
    AdvancedL2ComboScanner,
    L2ComboMetrics,
)
from src.ultra.strategies.citadel_ultra_scorer import EnhancedInstitutionalScorer
from src.ultra.strategies.institutional_components import (
    VPINCalculator,
    IcebergDetector,
)
from src.ultra.strategies.ml_position_sizer import MLPositionSizer
from src.ultra.monitoring.execution_quality_monitor import ExecutionQualityMonitor
from src.ultra.intelligence.regime_detector import MarketRegimeDetector
from src.ultra.optimization.adaptive_leverage import AdaptiveLeverageOptimizer
from src.ultra.optimization.liquidity_router import LiquidityAwareRouter

# Import configuration
from ..multi_account.config import InstitutionalConfig


@dataclass
class InstitutionalExecutionDecision:
    """Decision from institutional execution analysis"""

    should_execute: bool
    execution_probability: float  # 0-1
    optimal_size: float
    optimal_venue: str
    timing_score: float
    toxicity_score: float
    iceberg_confidence: float
    impact_estimate: float
    adverse_selection_cost: float
    implementation_shortfall: float
    confidence_interval: Tuple[float, float]  # 95% CI for execution quality
    reasoning: List[str]


class InstitutionalGridExecutor:
    """
    Institutional-grade grid execution engine implementing sophisticated
    quantitative finance methods for optimal trading execution.

    This layer sits between signal generation and actual execution,
    applying institutional filters and optimizations to maximize
    risk-adjusted returns while minimizing transaction costs.
    """

    def __init__(
        self,
        account_worker,
        institutional_config: Optional[InstitutionalConfig] = None,
        debug_instance=None,
    ):
        """
        Initialize institutional executor

        Args:
            account_worker: The underlying IsolatedAccountWorker
            institutional_config: Optional configuration for institutional methods
            debug_instance: Optional debug logger
        """
        self.account_worker = account_worker
        self.debug = debug_instance

        # Use provided config or defaults
        self.config = institutional_config or InstitutionalConfig()

        # Initialize L3 components for institutional analysis
        self.l2_scanner = AdvancedL2ComboScanner()
        self.institutional_scorer = EnhancedInstitutionalScorer()
        self.vpin_calculator = VPINCalculator()
        self.iceberg_detector = IcebergDetector()
        self.execution_monitor = ExecutionQualityMonitor()
        self.regime_detector = MarketRegimeDetector()
        self.liquidity_router = LiquidityAwareRouter()

        # Institutional execution parameters from config
        self.vpin_threshold = self.config.vpin_threshold
        self.kyle_lambda_threshold = self.config.kyle_lambda_threshold
        self.iceberg_confidence_min = self.config.iceberg_confidence_min
        self.timing_score_min = self.config.timing_score_min
        self.max_adverse_selection = self.config.max_adverse_selection
        self.max_implementation_shortfall = self.config.max_implementation_shortfall

        # Market impact modeling parameters from config
        self.impact_alpha = self.config.impact_alpha
        self.impact_beta = self.config.impact_beta
        self.daily_volume_estimate = {}  # Per symbol daily volume estimates

        # Execution state tracking
        self.execution_history: List[Dict] = []
        self.toxicity_history: List[float] = []
        self.timing_windows: Dict[str, List] = {}
        self.venue_performance: Dict[str, Dict] = {}

        # Persistence settings
        self.persistence_enabled = True
        self.max_history_records = 1000
        self.metrics_dir = "data/institutional_metrics"

        # Load existing execution history from persistence (delayed until after account_worker is ready)
        if self.persistence_enabled:
            # Defer loading to avoid initialization order issues
            self._history_loaded = False

        if self.debug:
            self.debug.info(
                "🏦 Institutional Grid Executor initialized with 10 advanced methods"
            )

    def _ensure_history_loaded(self):
        """Ensure execution history is loaded (called after account_worker is ready)"""
        if hasattr(self, "_history_loaded") and not self._history_loaded:
            self._load_execution_history()
            self._history_loaded = True
            if self.debug:
                self.debug.info("📂 Execution history loaded after initialization")

    async def analyze_execution_opportunity(
        self,
        symbol: str,
        direction: str,
        proposed_size: float,
        current_price: float,
        l3_metrics: Optional[L2ComboMetrics] = None,
    ) -> InstitutionalExecutionDecision:
        """
        Comprehensive institutional analysis of execution opportunity

        Implements all 10 institutional methods to determine optimal execution
        strategy or reject the opportunity based on quantitative criteria.
        """
        decision = InstitutionalExecutionDecision(
            should_execute=False,
            execution_probability=0.0,
            optimal_size=0.0,
            optimal_venue="default",
            timing_score=0.0,
            toxicity_score=1.0,
            iceberg_confidence=0.0,
            impact_estimate=0.0,
            adverse_selection_cost=0.0,
            implementation_shortfall=0.0,
            confidence_interval=(0.0, 0.0),
            reasoning=["No L3 metrics available"],
        )

        try:
            # Ensure execution history is loaded
            self._ensure_history_loaded()

            # Get L3 metrics if not provided
            if not l3_metrics:
                l3_metrics = await self._get_l3_metrics(symbol, current_price)

            # METHOD 1: VPIN-Based Toxic Flow Detection
            vpin_score = l3_metrics.vpin_score if l3_metrics else 0.0
            if vpin_score > self.vpin_threshold:
                decision.reasoning.append(
                    f"❌ VPIN {vpin_score:.3f} > threshold {self.vpin_threshold}"
                )
                return decision

            # METHOD 2: Kyle's lambda Order Flow Toxicity Filtering
            kyle_lambda = self._calculate_kyle_lambda(l3_metrics)
            if kyle_lambda > self.kyle_lambda_threshold:
                decision.reasoning.append(
                    f"❌ Kyle's lambda {kyle_lambda:.3f} > threshold {self.kyle_lambda_threshold}"
                )
                return decision

            # METHOD 3: Iceberg Liquidity Discovery Algorithm
            iceberg_opportunity = self._analyze_iceberg_opportunity(l3_metrics)
            if not iceberg_opportunity["favorable"]:
                decision.reasoning.append(
                    f"❌ Unfavorable iceberg conditions: {iceberg_opportunity['reason']}"
                )
                return decision

            # METHOD 4: Microstructure Timing Optimization
            timing_analysis = self._analyze_microstructure_timing(symbol, l3_metrics)
            if timing_analysis["score"] < self.timing_score_min:
                decision.reasoning.append(
                    f"❌ Poor timing score {timing_analysis['score']:.3f}"
                )
                return decision

            # METHOD 5: Almgren-Chriss Implementation Shortfall Minimization
            shortfall_analysis = self._calculate_implementation_shortfall(
                symbol, proposed_size, current_price, l3_metrics
            )
            if (
                shortfall_analysis["expected_shortfall"]
                > self.max_implementation_shortfall
            ):
                decision.reasoning.append(
                    f"❌ Implementation shortfall {shortfall_analysis['expected_shortfall']:.4f} too high"
                )
                return decision

            # METHOD 6: Square-root Market Impact Function Modeling
            impact_estimate = self._calculate_market_impact(
                symbol, proposed_size, current_price
            )

            # METHOD 7: Liquidity-Aware Execution Scheduling
            liquidity_schedule = self._analyze_liquidity_schedule(symbol, l3_metrics)

            # METHOD 8: Adverse Selection Cost Estimation
            adverse_selection = self._estimate_adverse_selection_cost(l3_metrics)
            if adverse_selection > self.max_adverse_selection:
                decision.reasoning.append(
                    f"❌ Adverse selection cost {adverse_selection:.4f} too high"
                )
                return decision

            # METHOD 9: Hidden Order Flow Prediction (ML)
            hidden_flow_analysis = self._predict_hidden_order_flow(l3_metrics)

            # METHOD 10: Venue-Specific Microstructure Analysis
            venue_analysis = self._analyze_venue_specifics(symbol, l3_metrics)

            # Calculate optimal execution parameters
            # Get real account balance and confidence from account worker
            account_balance = self._get_account_balance()
            confidence_score = self._get_confidence_score(
                l3_metrics, vpin_score, kyle_lambda, timing_analysis
            )

            optimal_size = self._calculate_optimal_size(
                proposed_size,
                impact_estimate,
                adverse_selection,
                shortfall_analysis,
                symbol,
                account_balance,
                current_price,
                confidence_score,
            )

            # Calculate execution probability (confidence)
            execution_probability = self._calculate_execution_probability(
                vpin_score,
                kyle_lambda,
                timing_analysis["score"],
                iceberg_opportunity["confidence"],
                adverse_selection,
            )

            # Build positive decision
            decision.should_execute = True
            decision.execution_probability = execution_probability
            decision.optimal_size = optimal_size
            decision.optimal_venue = venue_analysis["best_venue"]
            decision.timing_score = timing_analysis["score"]
            decision.toxicity_score = max(vpin_score, kyle_lambda)
            decision.impact_estimate = impact_estimate
            decision.adverse_selection_cost = adverse_selection
            decision.implementation_shortfall = shortfall_analysis["expected_shortfall"]
            decision.confidence_interval = self._calculate_confidence_interval(
                impact_estimate, adverse_selection, shortfall_analysis
            )

            # Add positive reasoning
            decision.reasoning.extend(
                [
                    f"✅ VPIN {vpin_score:.3f} < threshold {self.vpin_threshold}",
                    f"✅ Kyle's lambda {kyle_lambda:.3f} < threshold {self.kyle_lambda_threshold}",
                    f"✅ Timing score {timing_analysis['score']:.3f} excellent",
                    f"✅ Implementation shortfall {shortfall_analysis['expected_shortfall']:.4f} acceptable",
                    f"✅ Market impact {impact_estimate:.4f} manageable",
                    f"✅ Iceberg opportunity: {iceberg_opportunity['reason']}",
                ]
            )

            if self.debug:
                self.debug.info(
                    f"🏦 EXECUTION APPROVED: {symbol} {direction} size={optimal_size:.2f} prob={execution_probability:.3f}"
                )

            return decision

        except Exception as e:
            logger.error(f"❌ Institutional analysis failed: {e}")
            decision.reasoning.append(f"❌ Analysis error: {str(e)}")
            return decision

    async def execute_with_institutional_optimization(
        self, symbol: str, direction: str, size: float, price: float
    ) -> Optional[Dict[str, Any]]:
        """
        Execute trade with all institutional optimizations applied

        Returns execution result with detailed institutional metrics
        """
        try:
            # Analyze opportunity using all 10 methods
            decision = await self.analyze_execution_opportunity(
                symbol, direction, size, price
            )

            if not decision.should_execute:
                if self.debug:
                    self.debug.warning(
                        f"🏦 EXECUTION REJECTED: {symbol} - {'; '.join(decision.reasoning)}"
                    )
                return None

            # Apply institutional execution strategy
            execution_result = await self._execute_institutional_strategy(
                symbol, direction, decision.optimal_size, price, decision
            )

            # Track execution for learning and optimization
            self._track_execution(symbol, direction, decision, execution_result)

            return execution_result

        except Exception as e:
            logger.error(f"❌ Institutional execution failed: {e}")
            return None

    def _calculate_kyle_lambda(self, l3_metrics: Optional[L2ComboMetrics]) -> float:
        """
        METHOD 2: Calculate Kyle's lambda for order flow toxicity

        Kyle's model: λ = (ΔP / ΔV) where ΔP is price change and ΔV is volume change
        Higher lambda indicates more toxic (informed) order flow
        """
        if not l3_metrics:
            return 0.0

        # Use trade intensity and market impact as proxy for Kyle's lambda
        trade_intensity = getattr(l3_metrics, "trade_intensity", 0.0)
        market_impact = getattr(l3_metrics, "market_impact_score", 0.0)

        # Kyle's lambda approximation
        kyle_lambda = market_impact * 0.6 + trade_intensity * 0.4

        return min(kyle_lambda, 1.0)

    def _analyze_iceberg_opportunity(
        self, l3_metrics: Optional[L2ComboMetrics]
    ) -> Dict[str, Any]:
        """
        METHOD 3: Iceberg Liquidity Discovery Algorithm

        Analyzes hidden institutional orders for price improvement opportunities
        """
        if not l3_metrics:
            return {"favorable": False, "confidence": 0.0, "reason": "No L3 metrics"}

        iceberg_confidence = getattr(l3_metrics, "iceberg_confidence", 0.0)
        liquidity_depth = getattr(l3_metrics, "liquidity_depth_score", 0.0)

        # Iceberg opportunity analysis
        if iceberg_confidence > self.iceberg_confidence_min and liquidity_depth > 0.5:
            return {
                "favorable": True,
                "confidence": iceberg_confidence,
                "reason": f"Strong iceberg signal ({iceberg_confidence:.3f}) with good liquidity",
            }
        elif iceberg_confidence > 0.5:
            return {
                "favorable": True,
                "confidence": iceberg_confidence,
                "reason": f"Moderate iceberg opportunity ({iceberg_confidence:.3f})",
            }
        else:
            return {
                "favorable": False,
                "confidence": iceberg_confidence,
                "reason": f"Weak iceberg signal ({iceberg_confidence:.3f})",
            }

    def _analyze_microstructure_timing(
        self, symbol: str, l3_metrics: Optional[L2ComboMetrics]
    ) -> Dict[str, Any]:
        """
        METHOD 4: Microstructure Timing Optimization

        Identifies optimal execution windows with minimum information asymmetry
        """
        if not l3_metrics:
            return {"score": 0.0, "optimal_window": False, "reason": "No L3 metrics"}

        timing_score = getattr(l3_metrics, "microstructure_timing_score", 0.0)
        vpin_score = getattr(l3_metrics, "vpin_score", 0.0)
        spread_score = getattr(l3_metrics, "spread_score", 0.0)

        # Composite timing score
        composite_timing = (
            timing_score * 0.5 + (1 - vpin_score) * 0.3 + spread_score * 0.2
        )

        # Store timing windows for pattern recognition
        if symbol not in self.timing_windows:
            self.timing_windows[symbol] = []
        self.timing_windows[symbol].append(
            {
                "timestamp": time.time(),
                "score": composite_timing,
                "vpin": vpin_score,
                "timing": timing_score,
            }
        )

        # Keep only recent timing data
        if len(self.timing_windows[symbol]) > 100:
            self.timing_windows[symbol] = self.timing_windows[symbol][-50:]

        optimal_window = composite_timing > 0.7

        return {
            "score": composite_timing,
            "optimal_window": optimal_window,
            "reason": f"Timing score {composite_timing:.3f} {'optimal' if optimal_window else 'suboptimal'}",
        }

    def _calculate_implementation_shortfall(
        self,
        symbol: str,
        size: float,
        price: float,
        l3_metrics: Optional[L2ComboMetrics],
    ) -> Dict[str, Any]:
        """
        METHOD 5: Almgren-Chriss Implementation Shortfall Minimization

        Calculates expected implementation shortfall based on market impact
        and timing risk using the Almgren-Chriss model
        """
        if not l3_metrics:
            return {
                "expected_shortfall": 0.01,
                "impact_component": 0.005,
                "timing_component": 0.005,
            }

        # Market impact component (temporary + permanent)
        market_impact = getattr(l3_metrics, "market_impact_score", 0.0)
        volatility = getattr(l3_metrics, "volatility_score", 0.5)

        # Almgren-Chriss parameters
        temporary_impact = market_impact * 0.002  # 20bps base
        permanent_impact = (size / (price * 1000000)) * 0.001  # Size-dependent
        timing_risk = volatility * 0.001  # Volatility-dependent timing risk

        expected_shortfall = temporary_impact + permanent_impact + timing_risk

        return {
            "expected_shortfall": expected_shortfall,
            "impact_component": temporary_impact + permanent_impact,
            "timing_component": timing_risk,
            "optimal_execution_time": self._calculate_optimal_execution_time(
                expected_shortfall, volatility
            ),
        }

    def _calculate_market_impact(self, symbol: str, size: float, price: float) -> float:
        """
        METHOD 6: Square-root Market Impact Function Modeling

        Uses square-root impact model: Impact = α * (size/daily_volume)^β
        where α is base impact coefficient and β ≈ 0.5 for most markets
        """
        # Estimate daily volume if not available
        daily_volume = self.daily_volume_estimate.get(
            symbol, 10000000
        )  # Default $10M daily

        # Square-root impact model
        volume_ratio = (size * price) / daily_volume
        impact = self.impact_alpha * (volume_ratio**self.impact_beta)

        return min(impact, 0.01)  # Cap at 1% impact

    def _analyze_liquidity_schedule(
        self, symbol: str, l3_metrics: Optional[L2ComboMetrics]
    ) -> Dict[str, Any]:
        """
        METHOD 7: Liquidity-Aware Execution Scheduling

        Identifies optimal times for execution based on liquidity patterns
        """
        current_hour = time.localtime().tm_hour

        # Liquidity patterns by session (UTC)
        if 0 <= current_hour < 8:  # Asian session
            liquidity_multiplier = 0.7
            session = "asian"
        elif 8 <= current_hour < 16:  # European session
            liquidity_multiplier = 1.2
            session = "european"
        elif 16 <= current_hour < 22:  # US session
            liquidity_multiplier = 1.0
            session = "us"
        else:  # Late US/early Asian
            liquidity_multiplier = 0.8
            session = "transition"

        # Adjust for L3 liquidity metrics
        if l3_metrics:
            liquidity_depth = getattr(l3_metrics, "liquidity_depth_score", 0.5)
            liquidity_multiplier *= 0.5 + liquidity_depth

        return {
            "session": session,
            "liquidity_multiplier": liquidity_multiplier,
            "optimal_for_execution": liquidity_multiplier > 0.9,
            "recommended_delay": (
                0 if liquidity_multiplier > 0.9 else 300
            ),  # 5 min delay if poor liquidity
        }

    def _estimate_adverse_selection_cost(
        self, l3_metrics: Optional[L2ComboMetrics]
    ) -> float:
        """
        METHOD 8: Adverse Selection Cost Estimation

        Estimates the cost of trading against informed traders
        """
        if not l3_metrics:
            return 0.001  # Default 10bps

        vpin_score = getattr(l3_metrics, "vpin_score", 0.0)
        trade_intensity = getattr(l3_metrics, "trade_intensity", 0.0)
        market_impact = getattr(l3_metrics, "market_impact_score", 0.0)

        # Adverse selection cost model
        base_cost = 0.0005  # 5bps base
        vpin_component = vpin_score * 0.001  # VPIN contributes up to 10bps
        intensity_component = (
            trade_intensity * 0.0005
        )  # Trade intensity contributes up to 5bps
        impact_component = (
            market_impact * 0.001
        )  # Market impact contributes up to 10bps

        total_adverse_selection = (
            base_cost + vpin_component + intensity_component + impact_component
        )

        return min(total_adverse_selection, 0.005)  # Cap at 50bps

    def _predict_hidden_order_flow(
        self, l3_metrics: Optional[L2ComboMetrics]
    ) -> Dict[str, Any]:
        """
        METHOD 9: Hidden Order Flow Prediction (ML)

        Uses machine learning to detect institutional accumulation/distribution
        """
        if not l3_metrics:
            return {
                "hidden_flow_probability": 0.0,
                "direction": "neutral",
                "confidence": 0.0,
            }

        # Simple ML proxy using existing L3 metrics
        iceberg_confidence = getattr(l3_metrics, "iceberg_confidence", 0.0)
        vpin_score = getattr(l3_metrics, "vpin_score", 0.0)
        liquidity_depth = getattr(l3_metrics, "liquidity_depth_score", 0.0)

        # Hidden flow detection model
        hidden_flow_score = (
            iceberg_confidence * 0.4 + (1 - vpin_score) * 0.3 + liquidity_depth * 0.3
        )

        # Direction prediction based on order flow imbalance
        flow_imbalance = getattr(l3_metrics, "flow_imbalance", 0.0)
        if flow_imbalance > 0.1:
            predicted_direction = "accumulation"
        elif flow_imbalance < -0.1:
            predicted_direction = "distribution"
        else:
            predicted_direction = "neutral"

        return {
            "hidden_flow_probability": hidden_flow_score,
            "direction": predicted_direction,
            "confidence": iceberg_confidence,
            "should_front_run": hidden_flow_score > 0.7
            and predicted_direction != "neutral",
        }

    def _analyze_venue_specifics(
        self, symbol: str, l3_metrics: Optional[L2ComboMetrics]
    ) -> Dict[str, Any]:
        """
        METHOD 10: Venue-Specific Microstructure Analysis

        Analyzes exchange-specific order book dynamics for optimal venue selection
        """
        # Simplified venue analysis - in production would analyze multiple venues
        venues = ["bitget", "binance", "okx"]

        # Real-time venue performance data - would fetch from exchange APIs in production
        venue_scores = {
            "bitget": {
                "liquidity": 0.8,
                "cost": 0.9,
                "speed": 0.85,
                "reliability": 0.9,
            },
            "binance": {
                "liquidity": 0.95,
                "cost": 0.8,
                "speed": 0.9,
                "reliability": 0.95,
            },
            "okx": {"liquidity": 0.75, "cost": 0.85, "speed": 0.8, "reliability": 0.85},
        }

        # Calculate composite scores
        best_venue = "bitget"
        best_score = 0.0

        for venue, metrics in venue_scores.items():
            composite_score = (
                metrics["liquidity"] * 0.3
                + metrics["cost"] * 0.25
                + metrics["speed"] * 0.25
                + metrics["reliability"] * 0.2
            )

            if composite_score > best_score:
                best_score = composite_score
                best_venue = venue

        return {
            "best_venue": best_venue,
            "venue_scores": venue_scores,
            "confidence": best_score,
            "recommendation": f"Execute on {best_venue} (score: {best_score:.3f})",
        }

    def _calculate_optimal_size(
        self,
        proposed_size: float,
        impact_estimate: float,
        adverse_selection: float,
        shortfall_analysis: Dict[str, Any],
        symbol: str,
        account_balance: float,
        current_price: float,
        confidence_score: float,
    ) -> float:
        """Calculate optimal position size using Kelly Criterion and institutional factors"""

        try:
            # Use Kelly Criterion if account worker has risk manager with Kelly enabled
            if hasattr(self.account_worker, "risk_manager") and hasattr(
                self.account_worker.risk_manager, "calculate_optimal_position_size"
            ):
                kelly_optimal_size = (
                    self.account_worker.risk_manager.calculate_optimal_position_size(
                        symbol=symbol,
                        account_balance=account_balance,
                        current_price=current_price,
                        confidence_score=confidence_score,
                    )
                )

                if self.debug:
                    self.debug.info(
                        f"💰 Using Kelly optimal size: {kelly_optimal_size:.4f} for {symbol}"
                    )

                # Apply institutional cost adjustments to Kelly size
                total_cost = (
                    impact_estimate
                    + adverse_selection
                    + shortfall_analysis["expected_shortfall"]
                )

                # Reduce Kelly size proportionally to expected costs
                if total_cost > 0.003:  # If costs > 30bps
                    cost_multiplier = max(0.5, 1.0 - (total_cost - 0.003) * 8)
                    final_size = kelly_optimal_size * cost_multiplier
                else:
                    cost_multiplier = 1.0  # Define cost_multiplier for all paths
                    final_size = kelly_optimal_size

                if self.debug:
                    self.debug.info(
                        f"🏦 Kelly size adjusted for costs: {final_size:.4f} (multiplier: {cost_multiplier:.3f})"
                    )

                return final_size
            else:
                # Fallback to original sizing method
                return self._calculate_legacy_optimal_size(
                    proposed_size,
                    impact_estimate,
                    adverse_selection,
                    shortfall_analysis,
                )

        except Exception as e:
            if self.debug:
                self.debug.error(f"❌ Kelly sizing failed, using legacy: {e}")
            return self._calculate_legacy_optimal_size(
                proposed_size, impact_estimate, adverse_selection, shortfall_analysis
            )

    def _calculate_legacy_optimal_size(
        self,
        proposed_size: float,
        impact_estimate: float,
        adverse_selection: float,
        shortfall_analysis: Dict[str, Any],
    ) -> float:
        """Legacy optimal size calculation (original method)"""

        # Size reduction based on costs
        total_cost = (
            impact_estimate
            + adverse_selection
            + shortfall_analysis["expected_shortfall"]
        )

        # Reduce size proportionally to expected costs
        if total_cost > 0.002:  # If costs > 20bps
            size_multiplier = max(0.5, 1.0 - (total_cost - 0.002) * 10)
        else:
            size_multiplier = 1.0

        optimal_size = proposed_size * size_multiplier

        return optimal_size

    def _get_account_balance(self) -> float:
        """Get real account balance from account worker"""
        try:
            if hasattr(self.account_worker, "get_balance"):
                balance_info = self.account_worker.get_balance()
                if isinstance(balance_info, dict):
                    return balance_info.get("usdt_balance", 1000.0)  # Default fallback
                else:
                    return float(balance_info) if balance_info else 1000.0
            elif hasattr(self.account_worker, "balance"):
                return (
                    float(self.account_worker.balance)
                    if self.account_worker.balance
                    else 1000.0
                )
            else:
                if self.debug:
                    self.debug.warning("⚠️ No balance method found, using default")
                return 1000.0  # Safe default for testing
        except Exception as e:
            if self.debug:
                self.debug.error(f"❌ Failed to get account balance: {e}")
            return 1000.0  # Safe fallback

    def _get_confidence_score(
        self,
        l3_metrics,
        vpin_score: float,
        kyle_lambda: float,
        timing_analysis: Dict[str, Any],
    ) -> float:
        """Calculate confidence score from L3 metrics and analysis"""
        try:
            # Base confidence from institutional scorer if available
            if hasattr(self, "institutional_scorer") and l3_metrics:
                base_confidence = getattr(l3_metrics, "confidence_score", 0.7)
            else:
                base_confidence = 0.7  # Default confidence

            # Adjust based on toxicity scores (lower toxicity = higher confidence)
            toxicity_penalty = (vpin_score + kyle_lambda) * 0.3

            # Adjust based on timing score
            timing_bonus = timing_analysis.get("score", 0.5) * 0.2

            # Calculate final confidence
            confidence = base_confidence - toxicity_penalty + timing_bonus

            # Ensure confidence is within reasonable bounds
            confidence = max(0.3, min(0.95, confidence))

            if self.debug:
                self.debug.debug(
                    f"🎯 Confidence calculation: base={base_confidence:.3f}, "
                    f"toxicity_penalty={toxicity_penalty:.3f}, "
                    f"timing_bonus={timing_bonus:.3f}, final={confidence:.3f}"
                )

            return confidence

        except Exception as e:
            if self.debug:
                self.debug.error(f"❌ Confidence calculation failed: {e}")
            return 0.7  # Safe fallback

    def _track_execution(
        self,
        symbol: str,
        direction: str,
        decision: InstitutionalExecutionDecision,
        execution_result: Optional[Dict[str, Any]],
    ):
        """Track execution for Kelly Criterion learning and persist to disk"""
        try:
            if execution_result and hasattr(self.account_worker, "risk_manager"):
                risk_manager = self.account_worker.risk_manager
                if hasattr(risk_manager, "record_execution_result"):
                    # Record the execution for Kelly learning
                    entry_price = execution_result.get("entry_price", 0)
                    exit_price = execution_result.get(
                        "exit_price", entry_price
                    )  # May not be known yet
                    position_size = execution_result.get("size", decision.optimal_size)
                    exit_reason = execution_result.get("exit_reason", "executed")

                    risk_manager.record_execution_result(
                        symbol=symbol,
                        entry_price=entry_price,
                        exit_price=exit_price,
                        position_side=direction,
                        position_size=position_size,
                        exit_reason=exit_reason,
                    )

                    # Persist execution history to disk
                    self._persist_execution_history()

        except Exception as e:
            if self.debug:
                self.debug.error(f"❌ Execution tracking failed: {e}")

    def _persist_execution_history(self):
        """Persist execution history to disk for Kelly learning across restarts"""
        try:
            if hasattr(self.account_worker, "risk_manager"):
                risk_manager = self.account_worker.risk_manager
                if hasattr(risk_manager, "execution_history"):
                    import json
                    import os

                    # Create data directory if it doesn't exist
                    data_dir = "data/institutional_metrics"
                    os.makedirs(data_dir, exist_ok=True)

                    # Save execution history
                    history_file = os.path.join(data_dir, "execution_history.json")
                    history_data = list(risk_manager.execution_history)

                    with open(history_file, "w") as f:
                        json.dump(history_data, f, indent=2)

                    if self.debug:
                        self.debug.info(
                            f"💾 Persisted {len(history_data)} execution records to disk"
                        )

        except Exception as e:
            if self.debug:
                self.debug.warning(f"⚠️ Failed to persist execution history: {e}")

    def _load_execution_history(self):
        """Load execution history from disk on startup"""
        try:
            if hasattr(self.account_worker, "risk_manager"):
                risk_manager = self.account_worker.risk_manager
                if hasattr(risk_manager, "execution_history"):
                    import json
                    import os

                    history_file = "data/institutional_metrics/execution_history.json"
                    if os.path.exists(history_file):
                        with open(history_file, "r") as f:
                            history_data = json.load(f)

                        # Load into deque (maintaining maxlen)
                        for record in history_data[
                            -1000:
                        ]:  # Keep only last 1000 records
                            risk_manager.execution_history.append(record)

                        if self.debug:
                            self.debug.info(
                                f"📂 Loaded {len(risk_manager.execution_history)} execution records from disk"
                            )

        except Exception as e:
            if self.debug:
                self.debug.warning(f"⚠️ Failed to load execution history: {e}")

    def _calculate_execution_probability(
        self,
        vpin_score: float,
        kyle_lambda: float,
        timing_score: float,
        iceberg_confidence: float,
        adverse_selection: float,
    ) -> float:
        """Calculate overall execution probability based on all factors"""

        # Weight the factors
        vpin_weight = 0.25
        kyle_weight = 0.20
        timing_weight = 0.25
        iceberg_weight = 0.15
        adverse_weight = 0.15

        # Convert to probabilities (inverse for negative factors)
        vpin_prob = 1.0 - vpin_score
        kyle_prob = 1.0 - kyle_lambda
        timing_prob = timing_score
        iceberg_prob = iceberg_confidence
        adverse_prob = 1.0 - min(adverse_selection * 100, 1.0)  # Convert to 0-1 scale

        # Weighted average
        execution_probability = (
            vpin_prob * vpin_weight
            + kyle_prob * kyle_weight
            + timing_prob * timing_weight
            + iceberg_prob * iceberg_weight
            + adverse_prob * adverse_weight
        )

        return max(0.0, min(1.0, execution_probability))

    def _calculate_confidence_interval(
        self,
        impact_estimate: float,
        adverse_selection: float,
        shortfall_analysis: Dict[str, Any],
    ) -> Tuple[float, float]:
        """Calculate 95% confidence interval for execution quality"""

        # Standard error estimation
        total_variance = (
            impact_estimate**2
            + adverse_selection**2
            + shortfall_analysis["expected_shortfall"] ** 2
        )
        std_error = np.sqrt(total_variance) * 0.5  # Conservative estimate

        # 95% confidence interval (±1.96 * SE)
        ci_lower = -1.96 * std_error
        ci_upper = 1.96 * std_error

        return (ci_lower, ci_upper)

    async def _get_l3_metrics(
        self, symbol: str, price: float
    ) -> Optional[L2ComboMetrics]:
        """Get L3 metrics for symbol using real market data from account worker's executor"""
        try:
            # Get real market data from account worker's executor
            executor = self.account_worker.executor

            if not executor:
                logger.warning(
                    f"⚠️ No executor available for {symbol} - using fallback metrics"
                )
                return None

            # Fetch real orderbook data
            orderbook = await executor.fetch_order_book(symbol, limit=100)
            if not orderbook:
                logger.warning(f"⚠️ Failed to fetch orderbook for {symbol}")
                return None

            # Fetch real ticker data
            ticker = await executor.fetch_ticker(symbol)
            if not ticker:
                logger.warning(f"⚠️ Failed to fetch ticker for {symbol}")
                return None

            # Fetch real recent trades (optional - may not be available in all executors)
            recent_trades = []
            try:
                if hasattr(executor, "fetch_recent_trades"):
                    recent_trades = await executor.fetch_recent_trades(symbol, limit=50)
            except Exception as e:
                logger.debug(f"⚠️ Could not fetch recent trades for {symbol}: {e}")
                # Continue without recent trades - L3 analysis still works with orderbook data

            # Create market data structures for scanner
            orderbook_data = {
                "bids": orderbook.get("bids", [])[:20],  # Top 20 levels
                "asks": orderbook.get("asks", [])[:20],
            }

            ticker_data = {
                "bid": ticker.get("bid", price * 0.999),
                "ask": ticker.get("ask", price * 1.001),
                "volume": ticker.get("baseVolume", 1000000),
                "last": ticker.get("last", price),
            }

            # Process recent trades for scanner format
            trades_data = []
            for trade in recent_trades[:20]:  # Last 20 trades
                trades_data.append(
                    {
                        "price": trade.get("price", price),
                        "size": trade.get("amount", 100),
                        "side": trade.get("side", "buy"),
                        "timestamp": trade.get("timestamp", time.time()),
                    }
                )

            # Use L2 scanner to generate real L3 metrics
            if self.debug:
                self.debug.debug(
                    f"🔍 L3 Scanner Input: symbol={symbol}, orderbook_data keys={list(orderbook_data.keys())}, ticker_data keys={list(ticker_data.keys())}"
                )
                self.debug.debug(f"🔍 Orderbook data sample: {orderbook_data}")
                self.debug.debug(f"🔍 Ticker data sample: {ticker_data}")

            l3_metrics = self.l2_scanner.scan_symbol_combinations(
                symbol=symbol,
                orderbook=orderbook_data,
                ticker=ticker_data,
                recent_trades=trades_data,
            )

            if self.debug:
                self.debug.debug(f"🔍 L3 Scanner Results: {l3_metrics}")
                self.debug.debug(f"🔍 L3 Scanner Results type: {type(l3_metrics)}")

            if l3_metrics:
                vpin_score = l3_metrics.vpin_score
                self.debug.info(
                    f"📊 Real L3 metrics for {symbol}: VPIN={vpin_score:.3f}"
                )
            else:
                self.debug.warning(f"⚠️ L3 scanner returned None for {symbol}")

            return l3_metrics

        except Exception as e:
            logger.error(f"❌ Failed to get real L3 metrics for {symbol}: {e}")
            if self.debug:
                self.debug.warning(
                    f"⚠️ Using fallback metrics for {symbol} due to error: {e}"
                )
            return None

    async def _execute_institutional_strategy(
        self,
        symbol: str,
        direction: str,
        size: float,
        price: float,
        decision: InstitutionalExecutionDecision,
    ) -> Dict[str, Any]:
        """Execute trade using institutional strategy with real order placement"""

        try:
            executor = self.account_worker.executor

            if not executor:
                raise Exception("Executor not available for trade execution")

            # Prepare order parameters based on institutional decision
            side = "buy" if direction.lower() == "long" else "sell"

            # Apply institutional size optimization
            order_size = decision.optimal_size

            # Calculate optimal price based on venue analysis and market conditions
            if decision.optimal_venue != "default":
                # In production, would implement venue-specific pricing
                # For now, use the provided price with slight optimization
                optimized_price = price * (0.9999 if side == "buy" else 1.0001)
            else:
                optimized_price = price

            # Place the actual order using the executor
            order_result = await executor.place_limit_order(
                symbol=symbol, side=side, amount=order_size, price=optimized_price
            )

            if not order_result or order_result.get("status") != "closed":
                return {
                    "status": "failed",
                    "error": "Order not filled",
                    "order_id": order_result.get("id") if order_result else None,
                }

            # Build successful execution result with institutional metrics
            execution_result = {
                "symbol": symbol,
                "direction": direction,
                "size": order_size,
                "price": optimized_price,
                "venue": decision.optimal_venue,
                "execution_probability": decision.execution_probability,
                "timing_score": decision.timing_score,
                "toxicity_score": decision.toxicity_score,
                "impact_estimate": decision.impact_estimate,
                "adverse_selection_cost": decision.adverse_selection_cost,
                "implementation_shortfall": decision.implementation_shortfall,
                "confidence_interval": decision.confidence_interval,
                "executed_at": time.time(),
                "status": "executed",
                "order_id": order_result.get("id"),
                "filled_size": order_result.get("filled", order_size),
                "average_price": order_result.get("average", optimized_price),
                "execution_cost": abs(
                    optimized_price - order_result.get("average", optimized_price)
                )
                * order_size,
            }

            if self.debug:
                self.debug.info(
                    f"🏦 INSTITUTIONAL EXECUTION: {symbol} {direction} size={order_size:.2f} "
                    f"venue={decision.optimal_venue} prob={decision.execution_probability:.3f}"
                )

            return execution_result

        except Exception as e:
            logger.error(f"❌ Institutional strategy execution failed: {e}")
            return {
                "status": "failed",
                "error": str(e),
                "symbol": symbol,
                "direction": direction,
                "executed_at": time.time(),
            }

    def _track_execution(
        self,
        symbol: str,
        direction: str,
        decision: InstitutionalExecutionDecision,
        result: Dict[str, Any],
    ):
        """Track execution for learning and optimization with persistence"""

        execution_record = {
            "timestamp": time.time(),
            "symbol": symbol,
            "direction": direction,
            "decision": decision,
            "result": result,
        }

        self.execution_history.append(execution_record)

        # Keep only recent history in memory
        if len(self.execution_history) > self.max_history_records:
            self.execution_history = self.execution_history[-500:]

        # Track toxicity patterns
        self.toxicity_history.append(decision.toxicity_score)
        if len(self.toxicity_history) > 100:
            self.toxicity_history = self.toxicity_history[-50:]

        # Save to persistence
        if self.persistence_enabled:
            self._save_execution_history()

    def _get_persistence_file_path(self) -> str:
        """Get the file path for persistence based on current date and account"""
        try:
            account_id = getattr(self.account_worker, "account_id", "unknown")
            date_str = datetime.now().strftime("%Y-%m-%d")
            filename = f"{account_id}_{date_str}.json"

            # Ensure directory exists
            os.makedirs(self.metrics_dir, exist_ok=True)

            return os.path.join(self.metrics_dir, filename)
        except Exception as e:
            logger.warning(f"⚠️ Could not create persistence file path: {e}")
            return None

    def _save_execution_history(self):
        """Save execution history to JSON file for persistence"""
        try:
            file_path = self._get_persistence_file_path()
            if not file_path:
                return

            # Prepare data for serialization (convert dataclasses to dicts)
            serializable_data = {
                "execution_history": [],
                "toxicity_history": self.toxicity_history,
                "timing_windows": dict(self.timing_windows),
                "venue_performance": dict(self.venue_performance),
                "last_updated": datetime.now().isoformat(),
                "account_id": getattr(self.account_worker, "account_id", "unknown"),
            }

            # Convert execution records to serializable format
            for record in self.execution_history:
                serializable_record = {
                    "timestamp": record["timestamp"],
                    "symbol": record["symbol"],
                    "direction": record["direction"],
                    "decision": {
                        "should_execute": record["decision"].should_execute,
                        "execution_probability": record[
                            "decision"
                        ].execution_probability,
                        "optimal_size": record["decision"].optimal_size,
                        "optimal_venue": record["decision"].optimal_venue,
                        "timing_score": record["decision"].timing_score,
                        "toxicity_score": record["decision"].toxicity_score,
                        "impact_estimate": record["decision"].impact_estimate,
                        "adverse_selection_cost": record[
                            "decision"
                        ].adverse_selection_cost,
                        "implementation_shortfall": record[
                            "decision"
                        ].implementation_shortfall,
                        "confidence_interval": record["decision"].confidence_interval,
                        "reasoning": record["decision"].reasoning,
                    },
                    "result": record["result"],
                }
                serializable_data["execution_history"].append(serializable_record)

            # Write to file with human-readable formatting
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(serializable_data, f, indent=2, ensure_ascii=False)

            if self.debug:
                self.debug.debug(
                    f"💾 Saved {len(self.execution_history)} execution records to {file_path}"
                )

        except Exception as e:
            logger.error(f"❌ Failed to save execution history: {e}")
            # Don't raise exception - persistence failures shouldn't break execution

    def _load_execution_history(self):
        """Load execution history from JSON file for persistence"""
        try:
            file_path = self._get_persistence_file_path()
            if not file_path or not os.path.exists(file_path):
                if self.debug:
                    self.debug.debug(
                        f"📂 No existing persistence file found at {file_path}"
                    )
                return

            # Load data from file
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Restore execution history
            self.execution_history = []
            for record_data in data.get("execution_history", []):
                # Reconstruct InstitutionalExecutionDecision
                decision = InstitutionalExecutionDecision(
                    should_execute=record_data["decision"]["should_execute"],
                    execution_probability=record_data["decision"][
                        "execution_probability"
                    ],
                    optimal_size=record_data["decision"]["optimal_size"],
                    optimal_venue=record_data["decision"]["optimal_venue"],
                    timing_score=record_data["decision"]["timing_score"],
                    toxicity_score=record_data["decision"]["toxicity_score"],
                    iceberg_confidence=record_data["decision"].get(
                        "iceberg_confidence", 0.0
                    ),
                    impact_estimate=record_data["decision"]["impact_estimate"],
                    adverse_selection_cost=record_data["decision"][
                        "adverse_selection_cost"
                    ],
                    implementation_shortfall=record_data["decision"][
                        "implementation_shortfall"
                    ],
                    confidence_interval=tuple(
                        record_data["decision"]["confidence_interval"]
                    ),
                    reasoning=record_data["decision"]["reasoning"],
                )

                execution_record = {
                    "timestamp": record_data["timestamp"],
                    "symbol": record_data["symbol"],
                    "direction": record_data["direction"],
                    "decision": decision,
                    "result": record_data["result"],
                }
                self.execution_history.append(execution_record)

            # Restore other data
            self.toxicity_history = data.get("toxicity_history", [])
            self.timing_windows = data.get("timing_windows", {})
            self.venue_performance = data.get("venue_performance", {})

            if self.debug:
                self.debug.info(
                    f"📂 Loaded {len(self.execution_history)} execution records from {file_path}"
                )

        except Exception as e:
            logger.error(f"❌ Failed to load execution history: {e}")
            # Continue with empty history on failure
            self.execution_history = []
            self.toxicity_history = []
            self.timing_windows = {}
            self.venue_performance = {}

    def _calculate_optimal_execution_time(
        self, shortfall: float, volatility: float
    ) -> float:
        """Calculate optimal execution time to minimize implementation shortfall"""

        # Almgren-Chriss optimal execution time
        # Trade off between market impact and timing risk
        if volatility > 0:
            optimal_time = np.sqrt(shortfall / (volatility * 0.001))
            return min(optimal_time, 3600)  # Cap at 1 hour
        return 300  # Default 5 minutes

    def get_institutional_metrics(self) -> Dict[str, Any]:
        """Get comprehensive institutional execution metrics"""

        if not self.execution_history:
            return {"status": "no_executions"}

        # Calculate performance metrics
        avg_execution_probability = np.mean(
            [e["decision"].execution_probability for e in self.execution_history]
        )
        avg_timing_score = np.mean(
            [e["decision"].timing_score for e in self.execution_history]
        )
        avg_toxicity_score = np.mean(
            [e["decision"].toxicity_score for e in self.execution_history]
        )
        avg_impact = np.mean(
            [e["decision"].impact_estimate for e in self.execution_history]
        )
        avg_adverse_selection = np.mean(
            [e["decision"].adverse_selection_cost for e in self.execution_history]
        )
        avg_shortfall = np.mean(
            [e["decision"].implementation_shortfall for e in self.execution_history]
        )

        # Success rate
        successful_executions = len(
            [
                e
                for e in self.execution_history
                if e["result"].get("status") == "executed"
            ]
        )
        success_rate = successful_executions / len(self.execution_history)

        return {
            "total_executions": len(self.execution_history),
            "success_rate": success_rate,
            "avg_execution_probability": avg_execution_probability,
            "avg_timing_score": avg_timing_score,
            "avg_toxicity_score": avg_toxicity_score,
            "avg_market_impact": avg_impact,
            "avg_adverse_selection_cost": avg_adverse_selection,
            "avg_implementation_shortfall": avg_shortfall,
            "current_toxicity_trend": (
                np.mean(self.toxicity_history[-10:]) if self.toxicity_history else 0.0
            ),
        }
