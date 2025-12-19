#!/usr/bin/env python3
"""
Adaptive Signal Executor with Dynamic Thresholds

Advanced signal execution system with adaptive thresholds and real-time optimization.
Implements cutting-edge execution logic that adjusts to market conditions dynamically.

Features:
- Adaptive confidence thresholds based on market regime
- Real-time signal quality assessment
- Dynamic position sizing optimization
- Market microstructure-aware execution
- Multi-timeframe signal confirmation
- Risk-adjusted execution decisions
- Performance-based threshold adaptation
- Circuit breaker protection for extreme conditions

Author: FATDOG Institutional Trading System
Date: December 2025
"""

import asyncio
import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Any, Union
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import logging
from collections import defaultdict, deque
import json
from scipy import stats
from scipy.optimize import minimize
import warnings

warnings.filterwarnings("ignore")

logger = logging.getLogger(__name__)


class SignalQuality(Enum):
    """Signal quality classification"""

    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"
    REJECT = "reject"


class ExecutionMode(Enum):
    """Execution mode enumeration"""

    AGGRESSIVE = "aggressive"
    NORMAL = "normal"
    CONSERVATIVE = "conservative"
    PASSIVE = "passive"


class MarketState(Enum):
    """Market state classification"""

    BULL_MOMENTUM = "bull_momentum"
    BEAR_MOMENTUM = "bear_momentum"
    SIDEWAYS = "sideways"
    HIGH_VOLATILITY = "high_volatility"
    LOW_LIQUIDITY = "low_liquidity"
    STRESS = "stress"


@dataclass
class AdaptiveThresholds:
    """Adaptive threshold configuration"""

    base_confidence_threshold: float = 0.65
    min_confidence_threshold: float = 0.55
    max_confidence_threshold: float = 0.85
    volatility_multiplier: float = 1.0
    liquidity_multiplier: float = 1.0
    regime_adjustments: Dict[str, float] = field(default_factory=dict)
    time_decay_factor: float = 0.95
    performance_adjustment: float = 1.0


@dataclass
class SignalAssessment:
    """Comprehensive signal assessment"""

    signal_strength: float
    confidence_score: float
    quality_rating: SignalQuality
    execution_mode: ExecutionMode
    recommended_action: str
    risk_score: float
    expected_return: float
    max_position_size: float
    optimal_entry_price: float
    stop_loss_price: float
    take_profit_price: float
    time_horizon: str
    market_state: MarketState
    liquidity_adequacy: float = 1.0  # Liquidity adequacy score (0-1)
    volatility_appropriateness: float = 1.0  # Volatility appropriateness score (0-1)
    market_alignment: float = 0.5  # Market alignment score (0-1)
    timing_quality: float = 0.5  # Timing quality score (0-1)


@dataclass
class ExecutionDecision:
    """Final execution decision"""

    should_execute: bool
    direction: str  # 'LONG', 'SHORT', or 'CLOSE'
    confidence: float
    position_size: float
    max_position_size: float  # Maximum allowed position size
    entry_price: float
    stop_loss: float
    take_profit: float
    execution_mode: ExecutionMode
    risk_reward_ratio: float
    expected_holding_time: str
    market_conditions: Dict[str, Any]


class AdaptiveSignalExecutor:
    """
    Adaptive Signal Executor

    Implements sophisticated signal execution with:
    - Dynamic threshold adaptation based on market conditions
    - Real-time signal quality assessment
    - Risk-adjusted position sizing
    - Performance-based learning and optimization
    """

    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}

        # Adaptive thresholds
        self.thresholds = AdaptiveThresholds(
            base_confidence_threshold=self.config.get("base_confidence", 0.65),
            min_confidence_threshold=self.config.get("min_confidence", 0.55),
            max_confidence_threshold=self.config.get("max_confidence", 0.85),
            volatility_multiplier=self.config.get("volatility_mult", 1.0),
            liquidity_multiplier=self.config.get("liquidity_mult", 1.0),
        )

        # Initialize regime adjustments
        self.thresholds.regime_adjustments = {
            "normal": 1.0,
            "high_volatility": 1.2,
            "low_liquidity": 1.3,
            "stress": 1.5,
            "recovery": 0.9,
        }

        # Market state tracking
        self.current_market_state = MarketState.SIDEWAYS
        self.market_state_history = deque(maxlen=100)

        # Performance tracking
        self.execution_history = deque(maxlen=500)
        self.performance_metrics = {
            "total_executions": 0,
            "successful_executions": 0,
            "average_return": 0.0,
            "sharpe_ratio": 0.0,
            "max_drawdown": 0.0,
            "win_rate": 0.0,
        }

        # Signal quality parameters
        self.quality_thresholds = {
            SignalQuality.EXCELLENT: 0.85,
            SignalQuality.GOOD: 0.70,
            SignalQuality.FAIR: 0.55,
            SignalQuality.POOR: 0.40,
            SignalQuality.REJECT: 0.0,
        }

        # Risk management parameters
        self.max_risk_per_trade = self.config.get("max_risk_per_trade", 0.02)  # 2%
        self.max_position_size = self.config.get("max_position_size", 0.1)  # 10%
        self.min_risk_reward = self.config.get("min_risk_reward", 1.5)

        # Adaptive learning parameters
        self.learning_rate = self.config.get("learning_rate", 0.01)
        self.performance_window = self.config.get("performance_window", 50)
        self.adaptation_frequency = self.config.get("adaptation_frequency", 20)

        # Circuit breaker parameters
        self.circuit_breaker_active = False
        self.circuit_breaker_threshold = self.config.get(
            "circuit_breaker_threshold", 0.1
        )
        self.consecutive_losses = 0
        self.max_consecutive_losses = self.config.get("max_consecutive_losses", 5)

        logger.info("Adaptive Signal Executor initialized with dynamic thresholds")

    async def assess_signal_quality(
        self, signal_data: Dict[str, Any], market_data: Dict[str, Any]
    ) -> SignalAssessment:
        """
        Comprehensive signal quality assessment

        Evaluates signals using multiple dimensions and assigns quality ratings.
        """
        try:
            # Extract signal components
            signal_strength = signal_data.get("strength", 0.0)
            confidence_score = signal_data.get("confidence", 0.0)
            directional_bias = signal_data.get("direction", "neutral")

            # Extract market data
            volatility = market_data.get("volatility", 0.01)
            liquidity = market_data.get("liquidity_score", 0.5)
            spread_bps = market_data.get("spread_bps", 10)
            market_regime = market_data.get("regime", "normal")

            # Multi-dimensional quality assessment
            quality_components = await self._calculate_quality_components(
                signal_data, market_data
            )

            # Determine quality rating
            quality_rating = self._determine_quality_rating(
                confidence_score, quality_components
            )

            # Determine execution mode
            execution_mode = self._determine_execution_mode(
                quality_rating, market_regime, volatility
            )

            # Risk assessment
            risk_score = await self._calculate_risk_score(
                signal_data, market_data, quality_components
            )

            # Expected return calculation
            expected_return = await self._calculate_expected_return(
                signal_strength, risk_score, market_data
            )

            # Position sizing optimization
            max_position_size = await self._calculate_optimal_position_size(
                risk_score, expected_return, market_data
            )

            # Price level optimization
            entry_price, stop_loss, take_profit = (
                await self._calculate_optimal_price_levels(
                    signal_data, market_data, risk_score
                )
            )

            # Time horizon determination
            time_horizon = self._determine_time_horizon(
                signal_strength, volatility, market_regime
            )

            # Market state classification
            market_state = self._classify_market_state(market_data)

            # Recommended action
            recommended_action = self._generate_recommendation(
                quality_rating, directional_bias, risk_score, market_state
            )

            return SignalAssessment(
                signal_strength=signal_strength,
                confidence_score=confidence_score,
                quality_rating=quality_rating,
                execution_mode=execution_mode,
                recommended_action=recommended_action,
                risk_score=risk_score,
                expected_return=expected_return,
                max_position_size=max_position_size,
                optimal_entry_price=entry_price,
                stop_loss_price=stop_loss,
                take_profit_price=take_profit,
                time_horizon=time_horizon,
                market_state=market_state,
            )

        except Exception as e:
            logger.error(f"Signal quality assessment error: {e}")
            return self._create_neutral_assessment()

    async def make_execution_decision(
        self, assessment: SignalAssessment, current_positions: Dict[str, Any] = None
    ) -> ExecutionDecision:
        """
        Make final execution decision using adaptive thresholds

        Combines signal assessment with current market conditions and risk parameters.
        """
        try:
            # Check circuit breaker
            if self.circuit_breaker_active:
                return self._create_circuit_breaker_decision()

            # Calculate adaptive confidence threshold
            adaptive_threshold = self._calculate_adaptive_threshold(assessment)

            # Evaluate if signal meets threshold
            should_execute = assessment.confidence_score >= adaptive_threshold

            if not should_execute:
                return self._create_reject_decision(assessment)

            # Determine direction
            direction = self._determine_direction(assessment, current_positions)

            # Calculate position size
            position_size = await self._calculate_risk_adjusted_position_size(
                assessment, current_positions
            )

            # Risk-reward validation
            risk_reward = self._calculate_risk_reward_ratio(assessment)
            if risk_reward < self.min_risk_reward:
                return self._create_low_risk_reward_decision(assessment)

            # Market conditions validation
            market_conditions = self._assess_market_conditions(assessment)
            if not self._validate_market_conditions(market_conditions):
                return self._create_market_condition_reject_decision(assessment)

            # Expected holding time
            expected_holding_time = self._estimate_holding_time(assessment)

            return ExecutionDecision(
                should_execute=True,
                direction=direction,
                confidence=assessment.confidence_score,
                position_size=position_size,
                max_position_size=position_size * 1.5,  # Add 50% buffer
                entry_price=assessment.optimal_entry_price,
                stop_loss=assessment.stop_loss_price,
                take_profit=assessment.take_profit_price,
                execution_mode=assessment.execution_mode,
                risk_reward_ratio=risk_reward,
                expected_holding_time=expected_holding_time,
                market_conditions=market_conditions,
            )

        except Exception as e:
            logger.error(f"Execution decision error: {e}")
            import traceback

            traceback.print_exc()
            return self._create_error_decision()

    async def _calculate_quality_components(
        self, signal_data: Dict[str, Any], market_data: Dict[str, Any]
    ) -> Dict[str, float]:
        """Calculate individual quality components"""
        components = {}

        try:
            # Signal consistency
            components["consistency"] = self._calculate_signal_consistency(signal_data)

            # Market alignment
            components["market_alignment"] = self._calculate_market_alignment(
                signal_data, market_data
            )

            # Liquidity adequacy
            components["liquidity_adequacy"] = self._calculate_liquidity_adequacy(
                market_data
            )

            # Volatility appropriateness
            components["volatility_appropriateness"] = (
                self._calculate_volatility_appropriateness(signal_data, market_data)
            )

            # Timing quality
            components["timing_quality"] = self._calculate_timing_quality(
                signal_data, market_data
            )

            # Risk-adjusted strength
            components["risk_adjusted_strength"] = (
                self._calculate_risk_adjusted_strength(signal_data, market_data)
            )

        except Exception as e:
            logger.warning(f"Quality components calculation error: {e}")
            # Return neutral components
            components = {
                key: 0.5
                for key in [
                    "consistency",
                    "market_alignment",
                    "liquidity_adequacy",
                    "volatility_appropriateness",
                    "timing_quality",
                    "risk_adjusted_strength",
                ]
            }

        return components

    def _calculate_signal_consistency(self, signal_data: Dict[str, Any]) -> float:
        """Calculate signal consistency score"""
        try:
            # Check if signal components agree
            directional_signals = signal_data.get("directional_components", {})
            if not directional_signals:
                return 0.5

            # Count signals pointing in same direction
            positive_signals = sum(1 for v in directional_signals.values() if v > 0)
            negative_signals = sum(1 for v in directional_signals.values() if v < 0)
            total_signals = len(directional_signals)

            if total_signals == 0:
                return 0.5

            # Consistency is higher when more signals agree
            consistency = max(positive_signals, negative_signals) / total_signals
            return consistency

        except Exception as e:
            logger.warning(f"Signal consistency calculation error: {e}")
            return 0.5

    def _calculate_market_alignment(
        self, signal_data: Dict[str, Any], market_data: Dict[str, Any]
    ) -> float:
        """Calculate how well signal aligns with market conditions"""
        try:
            signal_direction = signal_data.get("direction", "neutral")
            market_trend = market_data.get("trend", "neutral")

            # Alignment scoring
            if signal_direction == market_trend and signal_direction != "neutral":
                return 0.9
            elif signal_direction != "neutral" and market_trend == "neutral":
                return 0.7
            elif signal_direction == "neutral":
                return 0.5
            else:
                return 0.3

        except Exception as e:
            logger.warning(f"Market alignment calculation error: {e}")
            return 0.5

    def _calculate_liquidity_adequacy(self, market_data: Dict[str, Any]) -> float:
        """Calculate liquidity adequacy for signal execution"""
        try:
            liquidity_score = market_data.get("liquidity_score", 0.5)
            spread_bps = market_data.get("spread_bps", 10)

            # Liquidity adequacy based on score and spread
            if liquidity_score > 0.7 and spread_bps < 5:
                return 0.9
            elif liquidity_score > 0.5 and spread_bps < 10:
                return 0.7
            elif liquidity_score > 0.3 and spread_bps < 20:
                return 0.5
            else:
                return 0.3

        except Exception as e:
            logger.warning(f"Liquidity adequacy calculation error: {e}")
            return 0.5

    def _calculate_volatility_appropriateness(
        self, signal_data: Dict[str, Any], market_data: Dict[str, Any]
    ) -> float:
        """Calculate if volatility level is appropriate for signal"""
        try:
            signal_strength = abs(signal_data.get("strength", 0.0))
            volatility = market_data.get("volatility", 0.01)

            # High volatility is good for strong signals, bad for weak signals
            if signal_strength > 0.8:
                # Strong signals prefer higher volatility
                if volatility > 0.03:
                    return 0.9
                elif volatility > 0.02:
                    return 0.7
                else:
                    return 0.5
            else:
                # Weak signals prefer lower volatility
                if volatility < 0.02:
                    return 0.9
                elif volatility < 0.03:
                    return 0.7
                else:
                    return 0.5

        except Exception as e:
            logger.warning(f"Volatility appropriateness calculation error: {e}")
            return 0.5

    def _calculate_timing_quality(
        self, signal_data: Dict[str, Any], market_data: Dict[str, Any]
    ) -> float:
        """Calculate timing quality of the signal"""
        try:
            # Check if signal is timely
            signal_age = signal_data.get("age_seconds", 0)
            market_activity = market_data.get("activity_level", 0.5)

            # Fresh signals are better
            if signal_age < 10:  # Less than 10 seconds old
                age_score = 1.0
            elif signal_age < 60:  # Less than 1 minute old
                age_score = 0.8
            elif signal_age < 300:  # Less than 5 minutes old
                age_score = 0.6
            else:
                age_score = 0.3

            # Combine with market activity
            timing_quality = age_score * 0.7 + market_activity * 0.3
            return timing_quality

        except Exception as e:
            logger.warning(f"Timing quality calculation error: {e}")
            return 0.5

    def _calculate_risk_adjusted_strength(
        self, signal_data: Dict[str, Any], market_data: Dict[str, Any]
    ) -> float:
        """Calculate risk-adjusted signal strength"""
        try:
            raw_strength = abs(signal_data.get("strength", 0.0))
            risk_factor = market_data.get("risk_factor", 0.5)

            # Adjust strength for risk
            risk_adjusted = raw_strength * (1.0 - risk_factor * 0.5)
            return min(1.0, risk_adjusted)

        except Exception as e:
            logger.warning(f"Risk-adjusted strength calculation error: {e}")
            return 0.5

    def _determine_quality_rating(
        self, confidence_score: float, quality_components: Dict[str, float]
    ) -> SignalQuality:
        """Determine overall quality rating"""
        try:
            # Calculate weighted average of components
            component_weights = {
                "consistency": 0.2,
                "market_alignment": 0.15,
                "liquidity_adequacy": 0.15,
                "volatility_appropriateness": 0.15,
                "timing_quality": 0.15,
                "risk_adjusted_strength": 0.2,
            }

            component_score = sum(
                quality_components.get(comp, 0.5) * weight
                for comp, weight in component_weights.items()
            )

            # Combine with confidence score
            overall_score = confidence_score * 0.6 + component_score * 0.4

            # Determine rating
            if overall_score >= self.quality_thresholds[SignalQuality.EXCELLENT]:
                return SignalQuality.EXCELLENT
            elif overall_score >= self.quality_thresholds[SignalQuality.GOOD]:
                return SignalQuality.GOOD
            elif overall_score >= self.quality_thresholds[SignalQuality.FAIR]:
                return SignalQuality.FAIR
            elif overall_score >= self.quality_thresholds[SignalQuality.POOR]:
                return SignalQuality.POOR
            else:
                return SignalQuality.REJECT

        except Exception as e:
            logger.warning(f"Quality rating determination error: {e}")
            return SignalQuality.POOR

    def _determine_execution_mode(
        self, quality_rating: SignalQuality, market_regime: str, volatility: float
    ) -> ExecutionMode:
        """Determine optimal execution mode"""
        try:
            # Base mode from quality
            if quality_rating == SignalQuality.EXCELLENT:
                base_mode = ExecutionMode.AGGRESSIVE
            elif quality_rating == SignalQuality.GOOD:
                base_mode = ExecutionMode.NORMAL
            elif quality_rating == SignalQuality.FAIR:
                base_mode = ExecutionMode.CONSERVATIVE
            else:
                base_mode = ExecutionMode.PASSIVE

            # Adjust for market regime
            if market_regime == "high_volatility":
                if base_mode == ExecutionMode.AGGRESSIVE:
                    return ExecutionMode.NORMAL
                elif base_mode == ExecutionMode.NORMAL:
                    return ExecutionMode.CONSERVATIVE
            elif market_regime == "stress":
                return ExecutionMode.CONSERVATIVE
            elif market_regime == "recovery" and quality_rating in [
                SignalQuality.EXCELLENT,
                SignalQuality.GOOD,
            ]:
                return ExecutionMode.AGGRESSIVE

            return base_mode

        except Exception as e:
            logger.warning(f"Execution mode determination error: {e}")
            return ExecutionMode.NORMAL

    async def _calculate_risk_score(
        self,
        signal_data: Dict[str, Any],
        market_data: Dict[str, Any],
        quality_components: Dict[str, float],
    ) -> float:
        """Calculate comprehensive risk score"""
        try:
            # Market risk components
            volatility_risk = market_data.get("volatility", 0.01) * 10
            liquidity_risk = 1.0 - market_data.get("liquidity_score", 0.5)
            spread_risk = market_data.get("spread_bps", 10) / 100

            # Signal risk components
            signal_uncertainty = 1.0 - signal_data.get("confidence", 0.5)
            consistency_risk = 1.0 - quality_components.get("consistency", 0.5)

            # Combine risk factors
            total_risk = (
                volatility_risk * 0.25
                + liquidity_risk * 0.25
                + spread_risk * 0.15
                + signal_uncertainty * 0.2
                + consistency_risk * 0.15
            )

            return min(1.0, total_risk)

        except Exception as e:
            logger.warning(f"Risk score calculation error: {e}")
            return 0.5

    async def _calculate_expected_return(
        self, signal_strength: float, risk_score: float, market_data: Dict[str, Any]
    ) -> float:
        """Calculate expected return based on signal and risk"""
        try:
            # Base return from signal strength
            base_return = signal_strength * 0.05  # 5% max base return

            # Adjust for risk (lower risk = higher expected return)
            risk_adjustment = 1.0 - risk_score * 0.5

            # Adjust for market conditions
            market_multiplier = 1.0
            if market_data.get("trend_strength", 0) > 0.7:
                market_multiplier = 1.2
            elif market_data.get("volatility", 0.01) > 0.04:
                market_multiplier = 1.1

            expected_return = base_return * risk_adjustment * market_multiplier
            return min(0.1, expected_return)  # Cap at 10%

        except Exception as e:
            logger.warning(f"Expected return calculation error: {e}")
            return 0.02

    async def _calculate_optimal_position_size(
        self, risk_score: float, expected_return: float, market_data: Dict[str, Any]
    ) -> float:
        """Calculate optimal position size using Kelly criterion"""
        try:
            # Kelly criterion: f* = (bp - q) / b
            # where b = odds, p = win probability, q = loss probability

            # Estimate win probability from expected return and risk
            win_prob = 0.5 + expected_return / (expected_return + risk_score * 0.05)

            # Estimate odds (average win/loss ratio)
            odds = expected_return / (risk_score * 0.02)

            # Kelly fraction
            kelly_fraction = (odds * win_prob - (1 - win_prob)) / odds

            # Apply safety factors
            kelly_fraction = max(0, min(0.25, kelly_fraction))  # Limit to 25%
            kelly_fraction *= 0.5  # Half-Kelly for safety

            # Adjust for market conditions
            liquidity_adjustment = market_data.get("liquidity_score", 0.5)
            volatility_adjustment = 1.0 / (
                1.0 + market_data.get("volatility", 0.01) * 10
            )

            optimal_size = kelly_fraction * liquidity_adjustment * volatility_adjustment

            # Apply maximum position size limit
            return min(self.max_position_size, optimal_size)

        except Exception as e:
            logger.warning(f"Optimal position size calculation error: {e}")
            return 0.01  # 1% default

    async def _calculate_optimal_price_levels(
        self,
        signal_data: Dict[str, Any],
        market_data: Dict[str, Any],
        risk_score: float,
    ) -> Tuple[float, float, float]:
        """Calculate optimal entry, stop loss, and take profit prices"""
        try:
            current_price = market_data.get("current_price", 0)
            if current_price <= 0:
                return 0, 0, 0

            signal_direction = signal_data.get("direction", "neutral")
            volatility = market_data.get("volatility", 0.01)

            # Calculate stop loss distance based on volatility and risk
            # Ensure minimum stop distance to prevent zero-width stops
            effective_volatility = max(volatility, 0.005)  # Minimum 0.5% volatility
            stop_distance = (
                current_price * effective_volatility * np.sqrt(risk_score + 1) * 2
            )

            # Calculate take profit distance (risk:reward ratio)
            take_profit_distance = stop_distance * self.min_risk_reward

            if signal_direction == "bullish":
                entry_price = current_price
                stop_loss = current_price - stop_distance
                take_profit = current_price + take_profit_distance
            elif signal_direction == "bearish":
                entry_price = current_price
                stop_loss = current_price + stop_distance
                take_profit = current_price - take_profit_distance
            else:
                # Neutral signal - no trade
                return 0, 0, 0

            return entry_price, stop_loss, take_profit

        except Exception as e:
            logger.warning(f"Optimal price levels calculation error: {e}")
            current_price = market_data.get("current_price", 0)
            return current_price, 0, 0

    def _determine_time_horizon(
        self, signal_strength: float, volatility: float, market_regime: str
    ) -> str:
        """Determine optimal holding time horizon"""
        try:
            # Strong signals in volatile markets = shorter horizon
            if signal_strength > 0.8 and volatility > 0.03:
                return "short_term"  # Minutes to hours

            # Moderate signals in normal markets = medium horizon
            elif signal_strength > 0.6 and volatility < 0.03:
                return "medium_term"  # Hours to days

            # Weak signals or stress markets = longer horizon or no trade
            elif signal_strength < 0.5 or market_regime == "stress":
                return "long_term" if signal_strength > 0.4 else "no_trade"

            else:
                return "medium_term"

        except Exception as e:
            logger.warning(f"Time horizon determination error: {e}")
            return "medium_term"

    def _classify_market_state(self, market_data: Dict[str, Any]) -> MarketState:
        """Classify current market state"""
        try:
            trend = market_data.get("trend", "neutral")
            volatility = market_data.get("volatility", 0.01)
            liquidity = market_data.get("liquidity_score", 0.5)

            if trend == "bull" and volatility < 0.03:
                return MarketState.BULL_MOMENTUM
            elif trend == "bear" and volatility < 0.03:
                return MarketState.BEAR_MOMENTUM
            elif volatility > 0.05:
                return MarketState.HIGH_VOLATILITY
            elif liquidity < 0.3:
                return MarketState.LOW_LIQUIDITY
            elif volatility > 0.04 and liquidity < 0.4:
                return MarketState.STRESS
            else:
                return MarketState.SIDEWAYS

        except Exception as e:
            logger.warning(f"Market state classification error: {e}")
            return MarketState.SIDEWAYS

    def _generate_recommendation(
        self,
        quality_rating: SignalQuality,
        directional_bias: str,
        risk_score: float,
        market_state: MarketState,
    ) -> str:
        """Generate recommended action"""
        try:
            if quality_rating in [SignalQuality.REJECT]:
                return "REJECT"

            if risk_score > 0.8:
                return "REJECT - HIGH RISK"

            if (
                market_state == MarketState.STRESS
                and quality_rating != SignalQuality.EXCELLENT
            ):
                return "REJECT - STRESS MARKET"

            if directional_bias == "neutral":
                return "HOLD"

            if quality_rating == SignalQuality.EXCELLENT:
                return f"STRONG {directional_bias.upper()}"
            elif quality_rating == SignalQuality.GOOD:
                return f"{directional_bias.upper()}"
            elif quality_rating == SignalQuality.FAIR:
                return f"WEAK {directional_bias.upper()}"
            else:
                return "HOLD"

        except Exception as e:
            logger.warning(f"Recommendation generation error: {e}")
            return "HOLD"

    def _calculate_adaptive_threshold(self, assessment: SignalAssessment) -> float:
        """Calculate adaptive confidence threshold"""
        try:
            base_threshold = self.thresholds.base_confidence_threshold

            # Volatility adjustment
            volatility_adj = 1.0 + (assessment.risk_score - 0.5) * 0.3

            # Liquidity adjustment
            # Map MarketState to numeric score (0-1, higher is better)
            state_scores = {
                "bullish": 0.8,
                "bearish": 0.8,
                "sideways": 0.5,
                "volatile": 0.3,
                "low_liquidity": 0.2,
                "stress": 0.1,
                "recovery": 0.6,
            }
            state_score = state_scores.get(assessment.market_state.value.lower(), 0.5)
            liquidity_adj = 1.0 + (0.5 - state_score) * 0.2

            # Performance adjustment
            performance_adj = self.thresholds.performance_adjustment

            # Regime adjustment
            regime_adj = self.thresholds.regime_adjustments.get(
                str(assessment.market_state), 1.0
            )

            # Combined threshold
            adaptive_threshold = (
                base_threshold
                * volatility_adj
                * liquidity_adj
                * performance_adj
                * regime_adj
            )

            # Ensure within bounds
            return max(
                self.thresholds.min_confidence_threshold,
                min(self.thresholds.max_confidence_threshold, adaptive_threshold),
            )

        except Exception as e:
            logger.warning(f"Adaptive threshold calculation error: {e}")
            return self.thresholds.base_confidence_threshold

    def _determine_direction(
        self, assessment: SignalAssessment, current_positions: Dict[str, Any] = None
    ) -> str:
        """Determine trade direction considering current positions"""
        try:
            if "STRONG BULLISH" in assessment.recommended_action:
                return "LONG"
            elif "STRONG BEARISH" in assessment.recommended_action:
                return "SHORT"
            elif "BULLISH" in assessment.recommended_action:
                return "LONG"
            elif "BEARISH" in assessment.recommended_action:
                return "SHORT"
            else:
                return "HOLD"

        except Exception as e:
            logger.warning(f"Direction determination error: {e}")
            return "HOLD"

    async def _calculate_risk_adjusted_position_size(
        self, assessment: SignalAssessment, current_positions: Dict[str, Any] = None
    ) -> float:
        """Calculate final risk-adjusted position size"""
        try:
            # Start with optimal size from assessment
            base_size = assessment.max_position_size

            # Adjust for current portfolio exposure
            if current_positions:
                current_exposure = sum(
                    pos.get("size", 0) for pos in current_positions.values()
                )
                available_capacity = self.max_position_size - current_exposure
                base_size = min(base_size, max(0, available_capacity))

            # Apply risk adjustment
            risk_adjustment = 1.0 - assessment.risk_score * 0.5

            # Apply confidence adjustment
            confidence_adjustment = assessment.confidence_score

            final_size = base_size * risk_adjustment * confidence_adjustment

            return max(0.01, final_size)  # Minimum 1% position

        except Exception as e:
            logger.warning(f"Risk-adjusted position size calculation error: {e}")
            return 0.01

    def _calculate_risk_reward_ratio(self, assessment: SignalAssessment) -> float:
        """Calculate risk-reward ratio"""
        try:
            if assessment.stop_loss_price == 0 or assessment.optimal_entry_price == 0:
                return 1.0

            risk = abs(assessment.optimal_entry_price - assessment.stop_loss_price)
            reward = abs(assessment.take_profit_price - assessment.optimal_entry_price)

            if risk > 0:
                return reward / risk
            else:
                return 10.0  # Very high ratio if no risk

        except Exception as e:
            logger.warning(f"Risk-reward ratio calculation error: {e}")
            return 1.0

    def _assess_market_conditions(self, assessment: SignalAssessment) -> Dict[str, Any]:
        """Assess current market conditions"""
        return {
            "state": str(assessment.market_state),
            "liquidity_adequate": assessment.liquidity_adequacy > 0.5,
            "volatility_acceptable": assessment.volatility_appropriateness > 0.5,
            "trend_aligned": assessment.market_alignment > 0.7,
            "timing_optimal": assessment.timing_quality > 0.7,
        }

    def _validate_market_conditions(self, market_conditions: Dict[str, Any]) -> bool:
        """Validate if market conditions are acceptable for execution"""
        try:
            # Check critical conditions
            if not market_conditions["liquidity_adequate"]:
                return False

            if not market_conditions["volatility_acceptable"]:
                return False

            # At least one of these should be true
            favorable_conditions = [
                market_conditions["trend_aligned"],
                market_conditions["timing_optimal"],
            ]

            return any(favorable_conditions)

        except Exception as e:
            logger.warning(f"Market conditions validation error: {e}")
            return False

    def _estimate_holding_time(self, assessment: SignalAssessment) -> str:
        """Estimate expected holding time"""
        if assessment.time_horizon == "short_term":
            return "5-30 minutes"
        elif assessment.time_horizon == "medium_term":
            return "1-6 hours"
        elif assessment.time_horizon == "long_term":
            return "6-24 hours"
        else:
            return "No trade"

    # Helper methods for creating decisions
    def _create_neutral_assessment(self) -> SignalAssessment:
        """Create neutral assessment for error cases"""
        return SignalAssessment(
            signal_strength=0.0,
            confidence_score=0.5,
            quality_rating=SignalQuality.POOR,
            execution_mode=ExecutionMode.PASSIVE,
            recommended_action="HOLD",
            risk_score=0.5,
            expected_return=0.0,
            max_position_size=0.01,
            optimal_entry_price=0.0,
            stop_loss_price=0.0,
            take_profit_price=0.0,
            time_horizon="no_trade",
            market_state=MarketState.SIDEWAYS,
        )

    def _create_circuit_breaker_decision(self) -> ExecutionDecision:
        """Create decision when circuit breaker is active"""
        return ExecutionDecision(
            should_execute=False,
            direction="HOLD",
            confidence=0.0,
            position_size=0.0,
            max_position_size=0.0,
            entry_price=0.0,
            stop_loss=0.0,
            take_profit=0.0,
            execution_mode=ExecutionMode.PASSIVE,
            risk_reward_ratio=0.0,
            expected_holding_time="Circuit breaker active",
            market_conditions={"circuit_breaker": True},
        )

    def _create_reject_decision(
        self, assessment: SignalAssessment
    ) -> ExecutionDecision:
        """Create reject decision"""
        return ExecutionDecision(
            should_execute=False,
            direction="HOLD",
            confidence=assessment.confidence_score,
            position_size=0.0,
            max_position_size=0.0,
            entry_price=assessment.optimal_entry_price,
            stop_loss=assessment.stop_loss_price,
            take_profit=assessment.take_profit_price,
            execution_mode=ExecutionMode.PASSIVE,
            risk_reward_ratio=0.0,
            expected_holding_time="Signal rejected",
            market_conditions={"rejection_reason": "Below threshold"},
        )

    def _create_low_risk_reward_decision(
        self, assessment: SignalAssessment
    ) -> ExecutionDecision:
        """Create decision for low risk-reward ratio"""
        return ExecutionDecision(
            should_execute=False,
            direction="HOLD",
            confidence=assessment.confidence_score,
            position_size=0.0,
            max_position_size=0.0,
            entry_price=assessment.optimal_entry_price,
            stop_loss=assessment.stop_loss_price,
            take_profit=assessment.take_profit_price,
            execution_mode=ExecutionMode.PASSIVE,
            risk_reward_ratio=0.0,
            expected_holding_time="Low risk-reward ratio",
            market_conditions={"rejection_reason": "Risk-reward too low"},
        )

    def _create_market_condition_reject_decision(
        self, assessment: SignalAssessment
    ) -> ExecutionDecision:
        """Create decision for poor market conditions"""
        return ExecutionDecision(
            should_execute=False,
            direction="HOLD",
            confidence=assessment.confidence_score,
            position_size=0.0,
            max_position_size=0.0,
            entry_price=assessment.optimal_entry_price,
            stop_loss=assessment.stop_loss_price,
            take_profit=assessment.take_profit_price,
            execution_mode=ExecutionMode.PASSIVE,
            risk_reward_ratio=0.0,
            expected_holding_time="Poor market conditions",
            market_conditions={"rejection_reason": "Market conditions unfavorable"},
        )

    def _create_error_decision(self) -> ExecutionDecision:
        """Create decision for error cases"""
        return ExecutionDecision(
            should_execute=False,
            direction="HOLD",
            confidence=0.0,
            position_size=0.0,
            max_position_size=0.0,
            entry_price=0.0,
            stop_loss=0.0,
            take_profit=0.0,
            execution_mode=ExecutionMode.PASSIVE,
            risk_reward_ratio=0.0,
            expected_holding_time="Error in decision process",
            market_conditions={"error": True},
        )

    def update_performance(self, execution_result: Dict[str, Any]):
        """Update performance metrics for adaptive learning"""
        try:
            self.execution_history.append(execution_result)

            # Update performance metrics
            if len(self.execution_history) >= self.performance_window:
                recent_results = list(self.execution_history)[
                    -self.performance_window :
                ]

                # Calculate metrics
                self.performance_metrics["total_executions"] = len(recent_results)
                self.performance_metrics["successful_executions"] = sum(
                    1 for r in recent_results if r.get("profit", 0) > 0
                )
                self.performance_metrics["win_rate"] = self.performance_metrics[
                    "successful_executions"
                ] / len(recent_results)

                profits = [r.get("profit", 0) for r in recent_results]
                self.performance_metrics["average_return"] = np.mean(profits)
                self.performance_metrics["sharpe_ratio"] = np.mean(profits) / (
                    np.std(profits) + 1e-8
                )

                # Update adaptive thresholds
                if self.total_executions % self.adaptation_frequency == 0:
                    self._update_adaptive_thresholds()

            # Check circuit breaker conditions
            self._check_circuit_breaker(execution_result)

        except Exception as e:
            logger.warning(f"Performance update error: {e}")

    def _update_adaptive_thresholds(self):
        """Update adaptive thresholds based on performance"""
        try:
            win_rate = self.performance_metrics["win_rate"]

            if win_rate > 0.6:
                # Good performance - can be more selective
                self.thresholds.base_confidence_threshold = min(
                    self.thresholds.max_confidence_threshold,
                    self.thresholds.base_confidence_threshold * 1.02,
                )
            elif win_rate < 0.4:
                # Poor performance - be less selective
                self.thresholds.base_confidence_threshold = max(
                    self.thresholds.min_confidence_threshold,
                    self.thresholds.base_confidence_threshold * 0.98,
                )

            logger.info(
                f"Updated confidence threshold to {self.thresholds.base_confidence_threshold:.3f}"
            )

        except Exception as e:
            logger.warning(f"Adaptive threshold update error: {e}")

    def _check_circuit_breaker(self, execution_result: Dict[str, Any]):
        """Check if circuit breaker should be activated"""
        try:
            profit = execution_result.get("profit", 0)

            if profit < 0:
                self.consecutive_losses += 1
            else:
                self.consecutive_losses = 0

            # Activate circuit breaker if too many consecutive losses
            if self.consecutive_losses >= self.max_consecutive_losses:
                self.circuit_breaker_active = True
                logger.warning("Circuit breaker activated due to consecutive losses")

            # Deactivate after cooling period
            elif self.circuit_breaker_active and self.consecutive_losses == 0:
                self.circuit_breaker_active = False
                logger.info("Circuit breaker deactivated")

        except Exception as e:
            logger.warning(f"Circuit breaker check error: {e}")

    def get_executor_summary(self) -> Dict[str, Any]:
        """Get comprehensive executor summary"""
        return {
            "adaptive_thresholds": {
                "base_confidence": self.thresholds.base_confidence_threshold,
                "min_confidence": self.thresholds.min_confidence_threshold,
                "max_confidence": self.thresholds.max_confidence_threshold,
                "performance_adjustment": self.thresholds.performance_adjustment,
            },
            "performance_metrics": self.performance_metrics,
            "circuit_breaker_active": self.circuit_breaker_active,
            "consecutive_losses": self.consecutive_losses,
            "current_market_state": self.current_market_state.value,
            "total_executions": self.total_executions,
        }
