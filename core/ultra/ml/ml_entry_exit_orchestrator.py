#!/usr/bin/env python3
"""
ML Entry/Exit Orchestrator - Unified ML-Driven Trading Decisions
================================================================

Integrates all ML components for intelligent entry and exit decisions:
1. Professional 500Mbps signals as input features
2. XGBoost TP/SL predictions
3. ML position sizing
4. Advanced entry optimization
5. Real-time model inference

Author: FATDOG Trading System
Version: 1.0.0
"""

import asyncio
import logging
import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
from pathlib import Path
import time
import json
from decimal import Decimal
import inspect

# ML imports
import xgboost as xgb
from sklearn.preprocessing import StandardScaler

# FATDOG imports
# Comprehensive scanner deleted - use unified L2 scanner signal
from ..strategies.l2_scanner import L2Signal as ComprehensiveSignal
from ..strategies.unified_scoring_aggregator import UnifiedScore

# Lazy imports to avoid circular dependency
# from ..worker.entry_optimizer import AdvancedEntryOptimizer
# from ..strategies.ml_position_sizer import MLPositionSizer
from .enhanced_tpsl_predictor import EnhancedTPSLPredictor, MarketFeatures

logger = logging.getLogger(__name__)


@dataclass
class MLEntryDecision:
    """ML-driven entry decision"""

    should_enter: bool
    direction: str  # "LONG" or "SHORT"
    confidence: float  # 0-1
    optimal_price: float
    position_size: float  # USDT value
    stop_loss_pct: float
    take_profit_pct: float
    max_hold_time: int  # seconds
    reasoning: List[str]
    model_predictions: Dict[str, float]


@dataclass
class MLExitDecision:
    """ML-driven exit decision"""

    should_exit: bool
    exit_type: str  # "TAKE_PROFIT", "STOP_LOSS", "TRAILING_STOP", "SIGNAL_REVERSAL"
    confidence: float
    optimal_exit_price: float
    partial_exit_pct: float  # 0-1, for scaling out
    reasoning: List[str]
    model_predictions: Dict[str, float]


class MLEntryExitOrchestrator:
    """
    Unified ML orchestrator for entry and exit decisions

    Combines:
    - Professional 500Mbps signal features
    - XGBoost TP/SL predictions
    - ML position sizing
    - Advanced entry optimization
    - Market regime adaptation
    """

    def __init__(self, config: Optional[Dict] = None):
        """Initialize ML orchestrator"""
        self.config = config or {}

        # Initialize components with lazy imports
        try:
            from ..worker.entry_optimizer import AdvancedEntryOptimizer

            self.entry_optimizer = AdvancedEntryOptimizer()
        except Exception as e:
            logger.warning(f"⚠️ Entry Optimizer not available: {e}")
            self.entry_optimizer = None

        self.tpsl_predictor = EnhancedTPSLPredictor()

        # Try to initialize ML position sizer
        try:
            from ..strategies.ml_position_sizer import MLPositionSizer

            self.position_sizer = MLPositionSizer()
            logger.info("✅ ML Position Sizer loaded")
        except Exception as e:
            logger.warning(f"⚠️ ML Position Sizer not available: {e}")
            self.position_sizer = None

        # Feature scalers for model inputs
        self.feature_scaler = StandardScaler()
        self.scaler_fitted = False

        # Model paths
        self.model_dir = Path("models/ai")
        self.entry_model_path = self.model_dir / "ppo_model_vvalidated_1.0.0.pth"
        self.exit_model_path = self.model_dir / "stop_loss_model_vvalidated_1.0.0.pth"

        # Load models if available
        self.entry_model = None
        self.exit_model = None
        self._load_models()

        # Performance tracking
        self.decision_history = []
        self.max_history = 1000

        # GRANULATED SCORING SYSTEM - Market-aware thresholds
        self.scoring_bands = {
            "weak": {
                "signal_score_min": 30.0,
                "confidence_min": 0.3,
                "entry_optimizer_required": False,
                "tpsl_confidence_min": 0.2,
                "combined_confidence_min": 0.4,
                "max_position_pct": 0.5,  # 50% of normal size
                "leverage_multiplier": 0.7,  # Reduce leverage
            },
            "moderate": {
                "signal_score_min": 45.0,
                "confidence_min": 0.5,
                "entry_optimizer_required": True,
                "tpsl_confidence_min": 0.4,
                "combined_confidence_min": 0.55,
                "max_position_pct": 0.8,  # 80% of normal size
                "leverage_multiplier": 0.9,  # Slight leverage reduction
            },
            "strong": {
                "signal_score_min": 60.0,
                "confidence_min": 0.7,
                "entry_optimizer_required": True,
                "tpsl_confidence_min": 0.6,
                "combined_confidence_min": 0.7,
                "max_position_pct": 1.0,  # Full size
                "leverage_multiplier": 1.0,  # Full leverage
            },
        }

        # Market condition awareness
        self.market_conditions = {
            "normal": {
                "volatility_threshold": 0.02,
                "spread_threshold": 0.001,
                "adjustment_factor": 1.0,
            },
            "volatile": {
                "volatility_threshold": 0.05,
                "spread_threshold": 0.002,
                "adjustment_factor": 1.2,  # More lenient in volatile markets
            },
            "quiet": {
                "volatility_threshold": 0.01,
                "spread_threshold": 0.0005,
                "adjustment_factor": 0.8,  # Stricter in quiet markets
            },
        }

        # DYNAMIC THRESHOLDS - Adapt to market conditions and performance
        self.dynamic_thresholds = {
            "signal_score_base": 40.0,
            "confidence_base": 0.4,
            "entry_optimizer_base": 0.3,
            "tpsl_confidence_base": 0.3,
            "combined_confidence_base": 0.4,
        }

        # Performance tracking for threshold adaptation
        self.performance_history = []
        self.max_performance_history = 1000
        self.threshold_adaptation_enabled = True

        logger.info("ML Entry/Exit Orchestrator initialized with granulated scoring")

    def _load_models(self):
        """Load ML models if available"""
        # For now, we'll use the XGBoost models from enhanced_tpsl_predictor
        # PyTorch models need architecture definitions which are missing
        logger.info(
            "Using XGBoost models for predictions (PyTorch models need architecture)"
        )

    @staticmethod
    def _safe_get(obj: Any, key: str, default: Any = None) -> Any:
        try:
            if isinstance(obj, dict):
                return obj.get(key, default)
            return getattr(obj, key, default)
        except Exception:
            return default

    @classmethod
    def _safe_float(cls, obj: Any, key: str, default: float = 0.0) -> float:
        try:
            v = cls._safe_get(obj, key, default)
            return float(v)
        except Exception:
            return float(default)

    def _calculate_granulated_score(
        self,
        signal_score: float,
        unified_confidence: float,
        entry_optimizer_result: Dict,
        tpsl_prediction: Dict,
        market_data: Dict,
        orderbook: Dict,
    ) -> Dict[str, Any]:
        """
        GRANULATED SCORING SYSTEM - Weighted assessment instead of strict binary

        This replaces the strict ALL-AND logic with intelligent weighted scoring
        that considers market conditions and provides nuanced decision making.
        """
        try:
            # 1. Determine market conditions for dynamic thresholds
            market_condition = self._assess_market_condition(market_data, orderbook)

            # 2. Calculate component scores (0-100 scale)
            component_scores = {
                "signal_score": min(max(signal_score, 0), 100),
                "unified_confidence": min(max(unified_confidence * 100, 0), 100),
                "entry_optimizer": min(max(entry_optimizer_result.get("confidence", 0) * 100, 0), 100),
                "tpsl_confidence": min(max(tpsl_prediction.get("model_confidence", 0.3) * 100, 0), 100),
            }

            # 3. Dynamic weighting based on market conditions
            weights = self._calculate_dynamic_weights(market_condition, component_scores)

            # 4. Calculate weighted score
            weighted_score = sum(
                component_scores[comp] * weight
                for comp, weight in weights.items()
            )

            # 5. Determine scoring band (weak/moderate/strong)
            band = self._determine_scoring_band(weighted_score, market_condition)

            # 6. Apply band-specific adjustments
            band_config = self.scoring_bands[band]
            position_multiplier = band_config["max_position_pct"]
            adjusted_confidence = weighted_score / 100.0

            # 7. Market condition adjustments
            condition_adjustment = self.market_conditions[market_condition]["adjustment_factor"]
            adjusted_confidence *= condition_adjustment

            # 8. Ensure reasonable bounds
            adjusted_confidence = min(max(adjusted_confidence, 0.0), 1.0)

            # 9. Build detailed reasoning
            reasoning = self._build_granulated_reasoning(
                component_scores, weights, band, market_condition, weighted_score
            )

            return {
                "confidence": adjusted_confidence,
                "band": band,
                "weighted_score": weighted_score,
                "position_multiplier": position_multiplier,
                "market_condition": market_condition,
                "component_scores": component_scores,
                "weights": weights,
                "reasoning": reasoning,
            }

        except Exception as e:
            logger.error(f"Granulated scoring failed: {e}")
            # Fallback to basic scoring
            basic_confidence = min(
                (signal_score / 100) * 0.4
                + unified_confidence * 0.3
                + entry_optimizer_result.get("confidence", 0) * 0.2
                + tpsl_prediction.get("model_confidence", 0.3) * 0.1,
                1.0,
            )
            return {
                "confidence": basic_confidence,
                "band": "weak",
                "weighted_score": basic_confidence * 100,
                "position_multiplier": 0.5,
                "market_condition": "normal",
                "component_scores": {},
                "weights": {},
                "reasoning": [f"Fallback scoring: {basic_confidence:.2f}"],
            }

    def _assess_market_condition(self, market_data: Dict, orderbook: Dict) -> str:
        """Assess current market conditions for dynamic threshold adjustment"""
        try:
            # Calculate volatility
            volatility = market_data.get("volatility", 0.02)

            # Calculate spread
            if orderbook and orderbook.get("bids") and orderbook.get("asks"):
                best_bid = orderbook["bids"][0][0]
                best_ask = orderbook["asks"][0][0]
                spread_pct = (best_ask - best_bid) / best_bid
            else:
                spread_pct = 0.001

            # Determine condition
            if volatility > self.market_conditions["volatile"]["volatility_threshold"]:
                return "volatile"
            elif volatility < self.market_conditions["quiet"]["volatility_threshold"]:
                return "quiet"
            else:
                return "normal"

        except Exception:
            return "normal"

    def _calculate_dynamic_weights(self, market_condition: str, component_scores: Dict) -> Dict[str, float]:
        """Calculate dynamic weights based on market conditions and component quality"""
        base_weights = {
            "signal_score": 0.35,
            "unified_confidence": 0.30,
            "entry_optimizer": 0.20,
            "tpsl_confidence": 0.15,
        }

        # Adjust weights based on market conditions
        condition_config = self.market_conditions[market_condition]

        if market_condition == "volatile":
            # In volatile markets, prioritize TP/SL confidence and reduce signal weight
            weights = {
                "signal_score": 0.25,
                "unified_confidence": 0.25,
                "entry_optimizer": 0.25,
                "tpsl_confidence": 0.25,
            }
        elif market_condition == "quiet":
            # In quiet markets, prioritize signal quality
            weights = {
                "signal_score": 0.40,
                "unified_confidence": 0.35,
                "entry_optimizer": 0.15,
                "tpsl_confidence": 0.10,
            }
        else:
            # Normal market conditions
            weights = base_weights.copy()

        # Adjust based on component quality (boost strong components, reduce weak ones)
        total_adjustment = 0
        for component, score in component_scores.items():
            if score > 70:
                # Boost strong components
                weights[component] *= 1.2
                total_adjustment += weights[component] * 0.2
            elif score < 30:
                # Reduce weak components
                weights[component] *= 0.8
                total_adjustment -= weights[component] * 0.2

        # Normalize weights to sum to 1.0
        total_weight = sum(weights.values())
        if total_weight > 0:
            weights = {k: v / total_weight for k, v in weights.items()}

        return weights

    def _determine_scoring_band(self, weighted_score: float, market_condition: str) -> str:
        """Determine which scoring band applies based on weighted score and market conditions"""
        # Adjust thresholds based on market conditions
        adjustment = self.market_conditions[market_condition]["adjustment_factor"]

        weak_threshold = 40 * adjustment
        moderate_threshold = 65 * adjustment

        if weighted_score >= moderate_threshold:
            return "strong"
        elif weighted_score >= weak_threshold:
            return "moderate"
        else:
            return "weak"

    def _build_granulated_reasoning(
        self,
        component_scores: Dict[str, float],
        weights: Dict[str, float],
        band: str,
        market_condition: str,
        weighted_score: float,
    ) -> List[str]:
        """Build detailed reasoning for the granulated scoring decision"""
        reasoning = []

        # Market condition
        reasoning.append(f"Market condition: {market_condition}")

        # Band classification
        reasoning.append(f"Scoring band: {band} ({weighted_score:.1f}/100)")

        # Component breakdown
        for component, score in component_scores.items():
            weight = weights.get(component, 0)
            weighted_contribution = score * weight
            reasoning.append(f"{component}: {score:.1f} (weight: {weight:.2f}) = {weighted_contribution:.1f}")

        # Band-specific reasoning
        if band == "strong":
            reasoning.append("Strong signal alignment across all components")
        elif band == "moderate":
            reasoning.append("Moderate signal quality with some component weaknesses")
        else:
            reasoning.append("Weak signal requiring multiple component improvements")

        return reasoning

    def _calculate_dynamic_thresholds(self, market_condition: str) -> Dict[str, float]:
        """Calculate dynamic thresholds based on market conditions and performance history"""
        if not self.threshold_adaptation_enabled or not self.performance_history:
            # Return base thresholds adjusted by market condition
            adjustment = self.market_conditions[market_condition]["adjustment_factor"]
            return {
                "signal_score": self.dynamic_thresholds["signal_score_base"] * adjustment,
                "confidence": self.dynamic_thresholds["confidence_base"] * adjustment,
                "entry_optimizer": self.dynamic_thresholds["entry_optimizer_base"] * adjustment,
                "tpsl_confidence": self.dynamic_thresholds["tpsl_confidence_base"] * adjustment,
                "combined_confidence": self.dynamic_thresholds["combined_confidence_base"] * adjustment,
            }

        # Analyze recent performance to adapt thresholds
        recent_decisions = self.performance_history[-50:]  # Last 50 decisions

        if not recent_decisions:
            return self._calculate_dynamic_thresholds(market_condition)

        # Calculate success rate
        successful_decisions = [d for d in recent_decisions if d.get("success", False)]
        success_rate = len(successful_decisions) / len(recent_decisions)

        # Adjust thresholds based on performance
        performance_adjustment = 1.0
        if success_rate > 0.7:  # Very successful - can be more aggressive
            performance_adjustment = 0.8
        elif success_rate < 0.4:  # Poor performance - be more conservative
            performance_adjustment = 1.3

        # Combine market and performance adjustments
        market_adjustment = self.market_conditions[market_condition]["adjustment_factor"]
        total_adjustment = market_adjustment * performance_adjustment

        return {
            "signal_score": self.dynamic_thresholds["signal_score_base"] * total_adjustment,
            "confidence": self.dynamic_thresholds["confidence_base"] * total_adjustment,
            "entry_optimizer": self.dynamic_thresholds["entry_optimizer_base"] * total_adjustment,
            "tpsl_confidence": self.dynamic_thresholds["tpsl_confidence_base"] * total_adjustment,
            "combined_confidence": self.dynamic_thresholds["combined_confidence_base"] * total_adjustment,
        }

    def _ensemble_decision_making(self, component_scores: Dict[str, float], market_condition: str) -> Dict[str, Any]:
        """Use ensemble approach for final decision making"""
        # Get dynamic thresholds
        thresholds = self._calculate_dynamic_thresholds(market_condition)

        # Component-level decisions
        component_decisions = {
            "signal_score": component_scores["signal_score"] >= thresholds["signal_score"],
            "unified_confidence": component_scores["unified_confidence"] >= thresholds["confidence"] * 100,
            "entry_optimizer": component_scores["entry_optimizer"] >= thresholds["entry_optimizer"] * 100,
            "tpsl_confidence": component_scores["tpsl_confidence"] >= thresholds["tpsl_confidence"] * 100,
        }

        # Weighted voting system
        weights = {
            "signal_score": 0.35,
            "unified_confidence": 0.30,
            "entry_optimizer": 0.20,
            "tpsl_confidence": 0.15,
        }

        # Calculate weighted score
        weighted_score = sum(
            component_decisions[comp] * weight
            for comp, weight in weights.items()
        )

        # Ensemble confidence (combination of all factors)
        ensemble_confidence = sum(
            component_scores[comp] * weights[comp]
            for comp in component_scores.keys()
        ) / 100.0

        # Final decision based on ensemble
        should_enter = ensemble_confidence >= thresholds["combined_confidence"]

        return {
            "should_enter": should_enter,
            "ensemble_confidence": ensemble_confidence,
            "weighted_score": weighted_score,
            "component_decisions": component_decisions,
            "thresholds_used": thresholds,
        }

    async def evaluate_entry_position_granulated(
        self, signal: Dict[str, Any], unified_score: Dict[str, Any],
        market_data: Dict[str, Any], orderbook: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Evaluate whether to enter a position using GRANULATED SCORING

        Uses weighted, market-aware scoring instead of strict binary conditions
        """
        start_time = time.time()

        try:
            symbol = str(self._safe_get(signal, "symbol", ""))
            direction = str(self._safe_get(signal, "direction", "NEUTRAL"))
            signal_score = self._safe_float(signal, "final_score", 0.0)
            unified_confidence = self._safe_float(unified_score, "confidence", 0.0)

            # 1. Extract professional signal features
            features = self._extract_features(
                signal, unified_score, market_data, orderbook
            )

            # 2. Advanced entry optimization
            entry_optimal = {"should_enter": True, "confidence": unified_confidence, "optimal_price": market_data.get("price", 0)}
            if self.entry_optimizer:
                try:
                    # Check if method is async
                    if asyncio.iscoroutinefunction(self.entry_optimizer.calculate_optimal_entry):
                        entry_optimal = await self.entry_optimizer.calculate_optimal_entry(
                            symbol=symbol,
                            direction=direction,
                            current_price=market_data.get("price", 0),
                            orderbook=orderbook,
                            l2_confidence=unified_confidence,
                        )
                    else:
                        # Synchronous call
                        entry_optimal = self.entry_optimizer.calculate_optimal_entry(
                            symbol=symbol,
                            direction=direction,
                            current_price=market_data.get("price", 0),
                            orderbook=orderbook,
                            l2_confidence=unified_confidence,
                        )
                    # Convert to expected format
                    entry_optimal = {
                        "should_enter": entry_optimal.get("fill_probability", 0) > 0.65,
                        "confidence": entry_optimal.get("fill_probability", 0),
                        "optimal_price": entry_optimal.get(
                            "limit_price", market_data.get("price", 0)
                        ),
                    }
                except Exception as e:
                    logger.warning(f"Entry optimizer failed: {e}, using fallback")
                    entry_optimal = {"should_enter": True, "confidence": unified_confidence, "optimal_price": market_data.get("price", 0)}

            # 3. Get TP/SL predictions
            # Create MarketFeatures object from features
            market_features = MarketFeatures(
                imbalance=features[0] if len(features) > 0 else 0.5,
                spread_pct=features[1] if len(features) > 1 else 0.001,
                wall_score=features[2] if len(features) > 2 else 0.5,
                depth_gradient=features[3] if len(features) > 3 else 0.0,
                vacuum_risk=features[4] if len(features) > 4 else 0.5,
                book_pressure_derivative=features[5] if len(features) > 5 else 0.0,
                vpin=features[6] if len(features) > 6 else 0.02,
                kyles_lambda=features[7] if len(features) > 7 else 0.001,
                ofi=features[8] if len(features) > 8 else 0.0,
                flow_acceleration=features[9] if len(features) > 9 else 0.0,
                volatility=features[10] if len(features) > 10 else 0.02,
                trend_strength=features[11] if len(features) > 11 else 0.5,
                regime="ranging",
                leverage=20,
                position_age=0,
                unrealized_pct=0,
                hour_of_day=int(time.time() / 3600) % 24,
                day_of_week=int(time.time() / 86400) % 7,
            )

            tpsl_pred = self.tpsl_predictor.predict_tpsl(market_features)

            # 4. GRANULATED SCORING - Weighted assessment instead of strict binary
            scoring_result = self._calculate_granulated_score(
                signal_score=signal_score,
                unified_confidence=unified_confidence,
                entry_optimizer_result=entry_optimal,
                tpsl_prediction=tpsl_pred,
                market_data=market_data,
                orderbook=orderbook,
            )

            # 5. ENSEMBLE DECISION MAKING - Industry-standard approach
            ensemble_result = self._ensemble_decision_making(
                scoring_result["component_scores"],
                scoring_result["market_condition"]
            )

            # 6. ML position sizing
            position_size = None
            if self.position_sizer and hasattr(
                self.position_sizer, "calculate_position_size"
            ):
                try:
                    sig = inspect.signature(self.position_sizer.calculate_position_size)
                    params = list(sig.parameters.keys())
                    # MLPositionSizer expects: (account_balance, metrics, current_positions, max_positions=..., recent_trades=...)
                    if (
                        len(params) >= 4
                        and params[0] == "account_balance"
                        and params[1] == "metrics"
                    ):
                        account_balance = float(
                            market_data.get("account_balance")
                            or market_data.get("balance")
                            or 0.0
                        )
                        metrics = market_data.get("metrics") or market_data.get(
                            "l2_metrics"
                        )
                        current_positions = int(
                            market_data.get("current_positions") or 0
                        )
                        max_positions = int(market_data.get("max_positions") or 5)
                        recent_trades = market_data.get("recent_trades")
                        if metrics is not None:
                            sizing = self.position_sizer.calculate_position_size(
                                account_balance=account_balance,
                                metrics=metrics,
                                current_positions=current_positions,
                                max_positions=max_positions,
                                recent_trades=recent_trades,
                            )
                            # PositionSizingSignals -> float
                            if hasattr(sizing, "final_size"):
                                position_size = float(
                                    getattr(sizing, "final_size") or 0.0
                                )
                            else:
                                position_size = float(sizing)
                except Exception as e:
                    logger.warning(
                        f"⚠️ ML position sizing unavailable, using fallback sizing: {e}"
                    )

            if position_size is None:
                # Fallback: simple sizing based on confidence
                position_size = min(
                    self.max_position_size_usdt * ensemble_result["ensemble_confidence"],
                    self.max_position_size_usdt,
                )

            try:
                position_size = float(position_size)
            except Exception:
                position_size = 0.0

            # 7. Apply scoring band adjustments
            position_size *= scoring_result["position_multiplier"]
            confidence = ensemble_result["ensemble_confidence"]

            # 8. Final decision based on ensemble approach
            should_enter = ensemble_result["should_enter"]

            # Build reasoning
            reasoning = scoring_result["reasoning"]
            reasoning.append(f"Ensemble confidence: {confidence:.3f}")
            reasoning.append(f"Weighted score: {ensemble_result['weighted_score']:.3f}")

            decision = MLEntryDecision(
                should_enter=should_enter,
                direction=direction,
                confidence=confidence,
                optimal_price=entry_optimal.get(
                    "optimal_price", market_data.get("price", 0)
                ),
                position_size=position_size,
                stop_loss_pct=tpsl_pred.get("stop_loss_pct", 0.01),
                take_profit_pct=tpsl_pred.get("take_profit_pct", 0.025),
                max_hold_time=self.config.get("max_hold_time", 120),
                reasoning=reasoning,
                model_predictions={
                    "signal_score": signal_score,
                    "unified_confidence": unified_confidence,
                    "entry_optimizer": entry_optimal.get("confidence", 0),
                    "tpsl_confidence": tpsl_pred.get("confidence", 0),
                    "scoring_band": scoring_result["band"],
                    "weighted_score": scoring_result["weighted_score"],
                    "ensemble_confidence": confidence,
                    "dynamic_thresholds": ensemble_result["thresholds_used"],
                    "hidden_volume": self._safe_float(signal, "hidden_volume_score", 0.0),
                    "tick_momentum": self._safe_float(signal, "tick_momentum_score", 0.0),
                    "cluster_breakdown": self._safe_float(signal, "cluster_breakdown_score", 0.0),
                },
            )

            # Track decision
            self.decision_history.append(
                {
                    "timestamp": time.time(),
                    "symbol": symbol,
                    "type": "entry",
                    "decision": decision,
                }
            )

            # Clean old history
            if len(self.decision_history) > self.max_history:
                self.decision_history = self.decision_history[-self.max_history :]

            logger.info(
                f"Entry decision for {symbol}: ENTER={decision.should_enter}, "
                f"Conf={decision.confidence:.2f}, Band={scoring_result['band']}, "
                f"Size=${decision.position_size:.2f}"
            )

            return decision

        except Exception as e:
            logger.error(f"Error evaluating entry: {e}")
            return MLEntryDecision(
                should_enter=False,
                direction="NEUTRAL",
                confidence=0.0,
                optimal_price=market_data.get("price", 0),
                position_size=0,
                stop_loss_pct=0.01,
                take_profit_pct=0.025,
                max_hold_time=120,
                reasoning=[f"Error: {str(e)}"],
                model_predictions={},
            )

    async def evaluate_exit(
        self,
        symbol: str,
        position: Dict,
        current_price: float,
        market_data: Dict,
        orderbook: Dict,
    ) -> MLExitDecision:
        """
        Evaluate whether to exit a position using ML

        Args:
            symbol: Trading symbol
            position: Current position info
            current_price: Current market price
            market_data: Current market data
            orderbook: Current orderbook

        Returns:
            MLExitDecision with recommendation
        """
        try:
            # 1. Check basic exit conditions
            entry_price = position.get("entry_price", 0)
            side = position.get("side", "LONG")
            size_usdt = position.get("size_usdt", 0)

            # Calculate PnL
            if side == "LONG":
                pnl_pct = (current_price - entry_price) / entry_price
            else:
                pnl_pct = (entry_price - current_price) / entry_price

            # 2. Get updated TP/SL predictions
            features = self._extract_exit_features(
                symbol, position, market_data, orderbook
            )
            # Create MarketFeatures object for exit prediction
            exit_features = MarketFeatures(
                imbalance=features[0] if len(features) > 0 else 0.5,
                spread_pct=features[1] if len(features) > 1 else 0.001,
                wall_score=features[2] if len(features) > 2 else 0.5,
                depth_gradient=features[3] if len(features) > 3 else 0.0,
                vacuum_risk=features[4] if len(features) > 4 else 0.5,
                book_pressure_derivative=features[5] if len(features) > 5 else 0.0,
                vpin=features[6] if len(features) > 6 else 0.02,
                kyles_lambda=features[7] if len(features) > 7 else 0.001,
                ofi=features[8] if len(features) > 8 else 0.0,
                flow_acceleration=features[9] if len(features) > 9 else 0.0,
                volatility=features[10] if len(features) > 10 else 0.02,
                trend_strength=features[11] if len(features) > 11 else 0.5,
                regime="ranging",
                leverage=20,
                position_age=time.time() - position.get("entry_time", time.time()),
                unrealized_pct=pnl_pct,
                hour_of_day=int(time.time() / 3600) % 24,
                day_of_week=int(time.time() / 86400) % 7,
            )

            tpsl_pred = self.tpsl_predictor.predict_tpsl(exit_features)

            # 3. Signal reversal check
            should_exit_signal = False
            if pnl_pct < -tpsl_pred.get("stop_loss_pct", 0.01):
                should_exit_signal = True
                exit_type = "STOP_LOSS"
            elif pnl_pct > tpsl_pred.get("take_profit_pct", 0.025):
                should_exit_signal = True
                exit_type = "TAKE_PROFIT"
            else:
                # Check for signal deterioration
                # This would need current signal data
                exit_type = "SIGNAL_REVERSAL"

            # 4. Market condition checks
            spread_pct = self._calculate_spread(orderbook)
            if spread_pct > 0.005:  # 0.5%+ spread
                should_exit_signal = True
                exit_type = "MARKET_CONDITION"

            # 5. Time-based exit
            position_age = time.time() - position.get("entry_time", time.time())
            if position_age > self.config.get("max_hold_time", 120):
                should_exit_signal = True
                exit_type = "TIMEOUT"

            # Calculate confidence
            exit_confidence = min(
                tpsl_pred.get("confidence", 0.5) * 0.6
                + (abs(pnl_pct) / 0.05) * 0.4,  # Higher confidence with larger PnL
                1.0,
            )

            # Determine partial exit for large profits
            partial_exit_pct = 0
            if pnl_pct > 0.02:  # 2%+ profit
                partial_exit_pct = min(pnl_pct / 0.05, 0.5)  # Scale out up to 50%

            reasoning = []
            if exit_type == "STOP_LOSS":
                reasoning.append(f"Stop loss triggered: {pnl_pct:.2%}")
            elif exit_type == "TAKE_PROFIT":
                reasoning.append(f"Take profit reached: {pnl_pct:.2%}")
            elif exit_type == "TIMEOUT":
                reasoning.append(f"Position timeout: {position_age:.0f}s")
            elif exit_type == "MARKET_CONDITION":
                reasoning.append(f"Adverse spread: {spread_pct:.2%}")

            decision = MLExitDecision(
                should_exit=should_exit_signal
                and exit_confidence > self.min_exit_confidence,
                exit_type=exit_type,
                confidence=exit_confidence,
                optimal_exit_price=current_price,
                partial_exit_pct=partial_exit_pct,
                reasoning=reasoning,
                model_predictions={
                    "pnl_pct": pnl_pct,
                    "tpsl_confidence": tpsl_pred.get("confidence", 0),
                    "spread_pct": spread_pct,
                    "position_age": position_age,
                },
            )

            # Track decision
            self.decision_history.append(
                {
                    "timestamp": time.time(),
                    "symbol": symbol,
                    "type": "exit",
                    "decision": decision,
                }
            )

            logger.info(
                f"Exit decision for {symbol}: EXIT={decision.should_exit}, "
                f"Type={decision.exit_type}, PnL={pnl_pct:.2%}"
            )

            return decision

        except Exception as e:
            logger.error(f"Error evaluating exit: {e}")
            return MLExitDecision(
                should_exit=False,
                exit_type="ERROR",
                confidence=0.0,
                optimal_exit_price=current_price,
                partial_exit_pct=0,
                reasoning=[f"Error: {str(e)}"],
                model_predictions={},
            )

    def _extract_advanced_features(
        self,
        signal: ComprehensiveSignal,
        unified_score: UnifiedScore,
        market_data: Dict,
        orderbook: Dict,
    ) -> Dict[str, float]:
        """
        Extract advanced features following industry best practices

        Includes:
        - Market microstructure features
        - Order flow analysis
        - Volatility regime detection
        - Sentiment indicators
        - Technical analysis features
        """
        features = {}

        try:
            # 1. Market Microstructure Features
            features.update(self._extract_microstructure_features(orderbook))

            # 2. Order Flow Analysis
            features.update(self._extract_order_flow_features(signal, orderbook))

            # 3. Volatility Regime Features
            features.update(self._extract_volatility_features(market_data, orderbook))

            # 4. Sentiment and Momentum Features
            features.update(self._extract_sentiment_features(signal, market_data))

            # 5. Technical Analysis Features
            features.update(self._extract_technical_features(market_data))

            # 6. Time-based Features
            features.update(self._extract_temporal_features())

        except Exception as e:
            logger.warning(f"Advanced feature extraction failed: {e}")
            # Return basic features as fallback
            features = self._extract_basic_features(signal, unified_score, market_data, orderbook)

        return features

    def _extract_microstructure_features(self, orderbook: Dict) -> Dict[str, float]:
        """Extract market microstructure features"""
        features = {}

        if not orderbook or not orderbook.get("bids") or not orderbook.get("asks"):
            return {f"micro_{k}": 0.0 for k in range(10)}

        bids = orderbook["bids"][:20]
        asks = orderbook["asks"][:20]

        # Kyle's Lambda (market impact coefficient)
        if bids and asks:
            best_bid = bids[0][0]
            best_ask = asks[0][0]
            spread = best_ask - best_bid
            mid_price = (best_bid + best_ask) / 2

            # Estimate Kyle's Lambda from orderbook depth
            bid_depth = sum(b[1] for b in bids[:10])
            ask_depth = sum(a[1] for a in asks[:10])

            if spread > 0:
                kyles_lambda = (spread / mid_price) / (bid_depth + ask_depth)
                features["kyles_lambda"] = min(kyles_lambda * 1000, 1.0)  # Normalize

        # Order book imbalance
        total_volume = sum(b[1] for b in bids[:10]) + sum(a[1] for a in asks[:10])
        if total_volume > 0:
            imbalance = (sum(b[1] for b in bids[:10]) - sum(a[1] for a in asks[:10])) / total_volume
            features["orderbook_imbalance"] = imbalance

        # Depth distribution
        features["depth_gradient"] = self._calculate_depth_gradient(bids, asks)

        # Spread analysis
        if bids and asks:
            features["spread_pct"] = (asks[0][0] - bids[0][0]) / bids[0][0]
            features["spread_volatility"] = self._calculate_spread_volatility(bids, asks)

        return features

    def _extract_order_flow_features(self, signal: ComprehensiveSignal, orderbook: Dict) -> Dict[str, float]:
        """Extract order flow features"""
        features = {}

        # OFI (Order Flow Imbalance)
        features["ofi"] = self._calculate_ofi(orderbook)

        # Flow acceleration (change in OFI)
        features["flow_acceleration"] = self._calculate_flow_acceleration(orderbook)

        # Trade-based VPIN
        features["vpin"] = self._calculate_vpin(signal, orderbook)

        # Market pressure derivative
        features["market_pressure_derivative"] = self._calculate_market_pressure_derivative(orderbook)

        return features

    def _extract_volatility_features(self, market_data: Dict, orderbook: Dict) -> Dict[str, float]:
        """Extract volatility regime features"""
        features = {}

        # Realized volatility
        features["realized_volatility"] = market_data.get("volatility", 0.02)

        # Order book implied volatility
        features["implied_volatility"] = self._calculate_implied_volatility(orderbook)

        # Volatility regime classification
        volatility = features["realized_volatility"]
        if volatility < 0.01:
            features["volatility_regime"] = 0.0  # Quiet
        elif volatility < 0.03:
            features["volatility_regime"] = 0.5  # Normal
        else:
            features["volatility_regime"] = 1.0  # Volatile

        return features

    def _extract_sentiment_features(self, signal: ComprehensiveSignal, market_data: Dict) -> Dict[str, float]:
        """Extract sentiment and momentum features"""
        features = {}

        # Hidden volume detection
        features["hidden_volume_score"] = self._safe_float(signal, "hidden_volume_score", 0.0) / 100

        # Tick momentum
        features["tick_momentum_score"] = self._safe_float(signal, "tick_momentum_score", 0.0) / 100

        # Cluster breakdown
        features["cluster_breakdown_score"] = self._safe_float(signal, "cluster_breakdown_score", 0.0) / 100

        # Price momentum
        features["price_momentum"] = market_data.get("change_24h", 0.0)

        # Volume momentum
        features["volume_momentum"] = market_data.get("volume_change_24h", 0.0)

        return features

    def _extract_technical_features(self, market_data: Dict) -> Dict[str, float]:
        """Extract technical analysis features"""
        features = {}

        # RSI approximation
        features["rsi_14"] = market_data.get("rsi", 50.0) / 100

        # MACD signal
        features["macd_signal"] = market_data.get("macd_signal", 0.0)

        # Bollinger Band position
        features["bollinger_position"] = market_data.get("bb_position", 0.5)

        # Stochastic oscillator
        features["stoch_k"] = market_data.get("stoch_k", 50.0) / 100

        return features

    def _extract_temporal_features(self) -> Dict[str, float]:
        """Extract time-based features"""
        import time

        features = {}
        current_time = time.time()

        # Hour of day (cyclical encoding)
        hour = int(current_time / 3600) % 24
        features["hour_sin"] = np.sin(2 * np.pi * hour / 24)
        features["hour_cos"] = np.cos(2 * np.pi * hour / 24)

        # Day of week (cyclical encoding)
        day = int(current_time / 86400) % 7
        features["day_sin"] = np.sin(2 * np.pi * day / 7)
        features["day_cos"] = np.cos(2 * np.pi * day / 7)

        return features

    def _extract_basic_features(
        self,
        signal: ComprehensiveSignal,
        unified_score: UnifiedScore,
        market_data: Dict,
        orderbook: Dict,
    ) -> Dict[str, float]:
        """Fallback basic feature extraction"""
        return {
            "signal_score": self._safe_float(signal, "final_score", 50.0) / 100,
            "confidence": self._safe_float(unified_score, "confidence", 0.5),
            "price": market_data.get("price", 0) / 100000,  # Normalize
            "volume": market_data.get("volume", 0) / 1000000,  # Normalize
        }

    # Helper methods for advanced features
    def _calculate_ofi(self, orderbook: Dict) -> float:
        """Calculate Order Flow Imbalance"""
        if not orderbook or not orderbook.get("bids") or not orderbook.get("asks"):
            return 0.0

        bids = orderbook["bids"][:10]
        asks = orderbook["asks"][:10]

        bid_volume = sum(b[1] for b in bids)
        ask_volume = sum(a[1] for a in asks)

        total_volume = bid_volume + ask_volume
        if total_volume == 0:
            return 0.0

        return (bid_volume - ask_volume) / total_volume

    def _calculate_flow_acceleration(self, orderbook: Dict) -> float:
        """Calculate flow acceleration (change in OFI)"""
        # This would require historical OFI data
        # For now, return simplified version
        current_ofi = self._calculate_ofi(orderbook)
        return current_ofi * 0.1  # Placeholder

    def _calculate_vpin(self, signal: ComprehensiveSignal, orderbook: Dict) -> float:
        """Calculate Volume-Synchronized Probability of Informed Trading"""
        # Simplified VPIN calculation
        # Real implementation would use trade-by-trade data
        return min(self._safe_float(signal, "volatility_score", 0.02), 0.1)

    def _calculate_market_pressure_derivative(self, orderbook: Dict) -> float:
        """Calculate market pressure derivative"""
        if not orderbook or len(orderbook.get("bids", [])) < 5:
            return 0.0

        # Calculate pressure gradient across orderbook levels
        bids = orderbook["bids"][:10]
        pressures = []

        for i in range(1, len(bids)):
            if bids[i-1][1] > 0:
                pressure = (bids[i][1] - bids[i-1][1]) / bids[i-1][1]
                pressures.append(pressure)

        return np.mean(pressures) if pressures else 0.0

    def _calculate_depth_gradient(self, bids: List, asks: List) -> float:
        """Calculate orderbook depth gradient"""
        if len(bids) < 5 or len(asks) < 5:
            return 0.0

        # Calculate how depth changes with distance from mid
        bid_gradient = np.polyfit(range(len(bids[:10])), [b[1] for b in bids[:10]], 1)[0]
        ask_gradient = np.polyfit(range(len(asks[:10])), [a[1] for a in asks[:10]], 1)[0]

        return (bid_gradient + ask_gradient) / 2

    def _calculate_spread_volatility(self, bids: List, asks: List) -> float:
        """Calculate spread volatility"""
        if len(bids) < 5 or len(asks) < 5:
            return 0.0

        spreads = []
        for i in range(min(10, len(bids), len(asks))):
            spread = asks[i][0] - bids[i][0]
            spreads.append(spread)

        return np.std(spreads) / np.mean(spreads) if spreads and np.mean(spreads) > 0 else 0.0

    def _calculate_implied_volatility(self, orderbook: Dict) -> float:
        """Calculate orderbook-implied volatility"""
        # Simplified calculation based on orderbook depth and spread
        if not orderbook or not orderbook.get("bids") or not orderbook.get("asks"):
            return 0.02

        spread = orderbook["asks"][0][0] - orderbook["bids"][0][0]
        depth = len(orderbook["bids"]) + len(orderbook["asks"])

        # Higher spread and lower depth = higher volatility
        implied_vol = (spread * 100) / max(depth, 1)
        return min(max(implied_vol, 0.005), 0.2)  # Clamp between 0.5% and 20%

    def _extract_exit_features(
        self, symbol: str, position: Dict, market_data: Dict, orderbook: Dict
    ) -> np.ndarray:
        """Extract features for exit decisions"""
        current_price = market_data.get("price", 0)
        entry_price = position.get("entry_price", 0)

        features = [
            # Position metrics
            (current_price - entry_price) / entry_price,  # PnL %
            position.get("size_usdt", 0) / 1000,  # Position size in 1000s
            time.time() - position.get("entry_time", time.time()),  # Age in seconds
            # Market metrics
            market_data.get("volume_24h", 0) / 1000000,
            market_data.get("change_24h", 0),
            # Orderbook metrics
            self._calculate_spread(orderbook),
            self._calculate_depth_ratio(orderbook),
            # Volatility (simplified)
            self._calculate_price_volatility(market_data),
        ]

        return np.array(features)

    def _calculate_spread(self, orderbook: Dict) -> float:
        """Calculate bid-ask spread percentage"""
        if not orderbook or not orderbook.get("bids") or not orderbook.get("asks"):
            return 0.01

        best_bid = orderbook["bids"][0][0] if orderbook["bids"] else 0
        best_ask = orderbook["asks"][0][0] if orderbook["asks"] else 0

        if best_bid > 0 and best_ask > 0:
            return (best_ask - best_bid) / best_bid

        return 0.01

    def _calculate_depth_ratio(self, orderbook: Dict) -> float:
        """Calculate bid/ask depth ratio"""
        if not orderbook or not orderbook.get("bids") or not orderbook.get("asks"):
            return 1.0

        bid_depth = sum(bid[1] for bid in orderbook["bids"][:10])
        ask_depth = sum(ask[1] for ask in orderbook["asks"][:10])

        if ask_depth > 0:
            return bid_depth / ask_depth

        return 1.0

    def _calculate_orderbook_imbalance(self, orderbook: Dict) -> float:
        """Calculate orderbook imbalance (-1 to 1)"""
        if not orderbook or not orderbook.get("bids") or not orderbook.get("asks"):
            return 0.0

        # Weight by price distance from mid
        mid_price = (orderbook["bids"][0][0] + orderbook["asks"][0][0]) / 2

        bid_weighted = sum(
            bid[1] * (mid_price - bid[0]) / mid_price for bid in orderbook["bids"][:10]
        )
        ask_weighted = sum(
            ask[1] * (ask[0] - mid_price) / mid_price for ask in orderbook["asks"][:10]
        )

        total = bid_weighted + ask_weighted
        if total > 0:
            return (bid_weighted - ask_weighted) / total

        return 0.0

    def _calculate_price_volatility(self, market_data: Dict) -> float:
        """Calculate price volatility (simplified)"""
        # In real implementation, use recent price history
        return market_data.get("volatility", 0.02)

    def get_performance_stats(self) -> Dict:
        """Get performance statistics"""
        if not self.decision_history:
            return {}

        entry_decisions = [d for d in self.decision_history if d["type"] == "entry"]
        exit_decisions = [d for d in self.decision_history if d["type"] == "exit"]

        return {
            "total_decisions": len(self.decision_history),
            "entry_decisions": len(entry_decisions),
            "exit_decisions": len(exit_decisions),
            "avg_entry_confidence": (
                np.mean([d["decision"].confidence for d in entry_decisions])
                if entry_decisions
                else 0
            ),
            "avg_exit_confidence": (
                np.mean([d["decision"].confidence for d in exit_decisions])
                if exit_decisions
                else 0
            ),
        }


# Global instance
_ml_orchestrator = None


def get_ml_orchestrator(config: Optional[Dict] = None) -> MLEntryExitOrchestrator:
    """Get global ML orchestrator instance"""
    global _ml_orchestrator
    if _ml_orchestrator is None:
        _ml_orchestrator = MLEntryExitOrchestrator(config)
    return _ml_orchestrator
