"""
Unified TP/SL Manager
═══════════════════════════════════════════════════════════════════════════════
Consolidates all TP/SL prediction methods under a single interface.
Priority-based fallback system ensures robustness.
"""

import logging
import time
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import numpy as np

logger = logging.getLogger(__name__)


class PredictionMethod(Enum):
    """Enum for different TP/SL prediction methods."""

    ENHANCED_XGBOOST = "enhanced_xgboost"
    INSTITUTIONAL_SCORER = "institutional_scorer"
    ML_VPIN = "ml_vpin"
    STATIC_FALLBACK = "static_fallback"


@dataclass
class TPSLPrediction:
    """Container for TP/SL prediction results."""

    take_profit_pct: float
    stop_loss_pct: float
    method: PredictionMethod
    confidence: float
    quality: str
    metadata: Dict[str, Any]
    calculation_time_ms: float


class UnifiedTPSLManager:
    """
    Unified manager for all TP/SL prediction methods.

    Features:
    - Priority-based prediction with fallbacks
    - Performance tracking for each method
    - Confidence-based selection
    - Async support for real-time trading
    - Comprehensive error handling
    """

    def __init__(self, config: Optional[Dict] = None):
        """Initialize unified TP/SL manager."""
        self.config = config or {}
        self.predictors = {}
        self.performance_stats = {}
        self.last_predictions = {}

        # Initialize predictors in priority order
        self._initialize_predictors()

        # Default TP/SL values for fallback
        self.default_tp_pct = self.config.get("default_tp_pct", 0.025)
        self.default_sl_pct = self.config.get("default_sl_pct", 0.01)

        # Method priorities (higher = more preferred)
        self.method_priorities = {
            PredictionMethod.ENHANCED_XGBOOST: 100,
            PredictionMethod.INSTITUTIONAL_SCORER: 80,
            PredictionMethod.ML_VPIN: 60,
            PredictionMethod.STATIC_FALLBACK: 20,
        }

    def _initialize_predictors(self):
        """Initialize all available predictors."""
        # Try to import and initialize enhanced XGBoost predictor
        try:
            from .enhanced_ml_integration import get_enhanced_ml_integration

            self.predictors[PredictionMethod.ENHANCED_XGBOOST] = {
                "instance": get_enhanced_ml_integration(),
                "available": True,
                "name": "Enhanced XGBoost",
            }
            logger.info("✅ Enhanced XGBoost predictor loaded")
        except Exception as e:
            logger.warning(f"⚠️ Enhanced XGBoost predictor not available: {e}")
            self.predictors[PredictionMethod.ENHANCED_XGBOOST] = {
                "available": False,
                "name": "Enhanced XGBoost",
            }

        # Institutional scorer predictor was removed during consolidation.
        self.predictors[PredictionMethod.INSTITUTIONAL_SCORER] = {
            "available": False,
            "name": "Institutional Scorer",
        }

        # Try to import ML VPIN manager
        try:
            from ..worker.ml_tpsl import MLTPSLManager

            ml_manager = MLTPSLManager()
            self.predictors[PredictionMethod.ML_VPIN] = {
                "instance": ml_manager,
                "available": True,
                "name": "ML VPIN Manager",
            }
            logger.info("✅ ML VPIN manager loaded")
        except Exception as e:
            logger.warning(f"⚠️ ML VPIN manager not available: {e}")
            self.predictors[PredictionMethod.ML_VPIN] = {
                "available": False,
                "name": "ML VPIN Manager",
            }

        # Static fallback is always available
        self.predictors[PredictionMethod.STATIC_FALLBACK] = {
            "available": True,
            "name": "Static Fallback",
        }

    async def predict_tpsl_async(
        self,
        symbol: str,
        orderbook: Dict[str, Any],
        recent_trades: List[Dict],
        position_info: Dict[str, Any],
        market_state: Optional[Dict[str, Any]] = None,
    ) -> TPSLPrediction:
        """
        Async version of predict_tpsl for real-time trading.
        """
        import asyncio

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None,
            self.predict_tpsl,
            symbol,
            orderbook,
            recent_trades,
            position_info,
            market_state,
        )

    def predict_tpsl(
        self,
        symbol: str,
        orderbook: Dict[str, Any],
        recent_trades: List[Dict],
        position_info: Dict[str, Any],
        market_state: Optional[Dict[str, Any]] = None,
    ) -> TPSLPrediction:
        """
        Predict TP/SL using the best available method.

        Args:
            symbol: Trading symbol
            orderbook: Current orderbook data
            recent_trades: Recent trades for context
            position_info: Position information (leverage, side, etc.)
            market_state: Market state information

        Returns:
            TPSLPrediction with results and metadata
        """
        start_time = time.perf_counter()

        # Try methods in priority order
        for method in sorted(
            self.method_priorities.keys(),
            key=lambda x: self.method_priorities[x],
            reverse=True,
        ):

            predictor = self.predictors.get(method)

            if not predictor or not predictor.get("available", False):
                continue

            try:
                prediction = self._try_predict(
                    method,
                    symbol,
                    orderbook,
                    recent_trades,
                    position_info,
                    market_state,
                )

                if prediction:
                    # Update performance stats
                    calc_time = (time.perf_counter() - start_time) * 1000
                    self._update_performance_stats(method, calc_time, True)

                    # Cache prediction
                    self.last_predictions[symbol] = {
                        "prediction": prediction,
                        "timestamp": time.time(),
                    }

                    logger.info(
                        f"🎯 TP/SL Prediction: TP={prediction.take_profit_pct:.3%} "
                        f"SL={prediction.stop_loss_pct:.3%} "
                        f"Method={prediction.method.value} "
                        f"Confidence={prediction.confidence:.1%} "
                        f"Quality={prediction.quality}"
                    )

                    return prediction

            except Exception as e:
                logger.warning(f"⚠️ {predictor['name']} failed: {e}")
                self._update_performance_stats(method, 0, False)
                continue

        # All methods failed, use static fallback
        logger.warning("⚠️ All TP/SL predictors failed, using static fallback")
        return self._static_fallback(start_time)

    def _try_predict(
        self,
        method: PredictionMethod,
        symbol: str,
        orderbook: Dict[str, Any],
        recent_trades: List[Dict],
        position_info: Dict[str, Any],
        market_state: Optional[Dict[str, Any]],
    ) -> Optional[TPSLPrediction]:
        """
        Try prediction with a specific method.
        """
        predictor = self.predictors[method]

        if method == PredictionMethod.ENHANCED_XGBOOST:
            result = predictor["instance"].predict_tpsl(
                symbol=symbol,
                orderbook=orderbook,
                recent_trades=recent_trades,
                position_info=position_info,
                market_state=market_state or {},
            )

            return TPSLPrediction(
                take_profit_pct=result["take_profit_pct"],
                stop_loss_pct=result["stop_loss_pct"],
                method=method,
                confidence=result.get("model_confidence", 0.5),
                quality=result.get("prediction_quality", "UNKNOWN"),
                metadata=result,
                calculation_time_ms=0,  # Will be set by caller
            )

        elif method == PredictionMethod.INSTITUTIONAL_SCORER:
            result = predictor["instance"].predict(
                symbol=symbol,
                orderbook=orderbook,
                recent_trades=recent_trades,
                position_info=position_info,
                market_state=market_state or {},
            )

            return TPSLPrediction(
                take_profit_pct=result["take_profit_pct"],
                stop_loss_pct=result["stop_loss_pct"],
                method=method,
                confidence=result.get("model_confidence", 0.5),
                quality=result.get("prediction_quality", "UNKNOWN"),
                metadata=result,
                calculation_time_ms=0,
            )

        elif method == PredictionMethod.ML_VPIN:
            # ML VPIN manager uses different interface
            ml_result = predictor["instance"].calculate_optimal_tpsl(
                symbol, orderbook, position_info.get("leverage", 50)
            )

            if ml_result and "take_profit" in ml_result and "stop_loss" in ml_result:
                return TPSLPrediction(
                    take_profit_pct=ml_result["take_profit"],
                    stop_loss_pct=ml_result["stop_loss"],
                    method=method,
                    confidence=0.6,  # Default confidence for ML VPIN
                    quality="GOOD",
                    metadata=ml_result,
                    calculation_time_ms=0,
                )

        return None

    def _static_fallback(self, start_time: float) -> TPSLPrediction:
        """
        Static fallback when all predictors fail.
        """
        calc_time = (time.perf_counter() - start_time) * 1000

        return TPSLPrediction(
            take_profit_pct=self.default_tp_pct,
            stop_loss_pct=self.default_sl_pct,
            method=PredictionMethod.STATIC_FALLBACK,
            confidence=0.1,  # Very low confidence
            quality="FALLBACK",
            metadata={"reason": "All predictors failed"},
            calculation_time_ms=calc_time,
        )

    def _update_performance_stats(
        self, method: PredictionMethod, calc_time: float, success: bool
    ):
        """
        Update performance statistics for a method.
        """
        if method not in self.performance_stats:
            self.performance_stats[method] = {
                "total_calls": 0,
                "successful_calls": 0,
                "total_time_ms": 0,
                "avg_time_ms": 0,
                "success_rate": 0,
            }

        stats = self.performance_stats[method]
        stats["total_calls"] += 1

        if success:
            stats["successful_calls"] += 1
            stats["total_time_ms"] += calc_time
            stats["avg_time_ms"] = stats["total_time_ms"] / stats["successful_calls"]

        stats["success_rate"] = stats["successful_calls"] / stats["total_calls"]

    def get_cached_prediction(
        self, symbol: str, max_age_seconds: float = 1.0
    ) -> Optional[TPSLPrediction]:
        """
        Get cached prediction if available and fresh.
        """
        if symbol not in self.last_predictions:
            return None

        cached = self.last_predictions[symbol]
        age = time.time() - cached["timestamp"]

        if age < max_age_seconds:
            return cached["prediction"]

        return None

    def get_performance_report(self) -> Dict[str, Any]:
        """
        Get comprehensive performance report.
        """
        report = {
            "available_methods": [],
            "method_performance": {},
            "recommendations": [],
        }

        # List available methods
        for method, predictor in self.predictors.items():
            if predictor.get("available", False):
                report["available_methods"].append(
                    {
                        "method": method.value,
                        "name": predictor["name"],
                        "priority": self.method_priorities[method],
                    }
                )

        # Performance stats
        for method, stats in self.performance_stats.items():
            report["method_performance"][method.value] = {
                "total_calls": stats["total_calls"],
                "success_rate": f"{stats['success_rate']:.1%}",
                "avg_time_ms": f"{stats['avg_time_ms']:.2f}",
            }

            # Add recommendations
            if stats["success_rate"] < 0.5:
                report["recommendations"].append(
                    f"⚠️ {method.value} has low success rate ({stats['success_rate']:.1%})"
                )
            elif stats["avg_time_ms"] > 100:
                report["recommendations"].append(
                    f"⚠️ {method.value} is slow ({stats['avg_time_ms']:.1f}ms avg)"
                )

        return report

    def update_config(self, new_config: Dict[str, Any]):
        """
        Update configuration and reinitialize predictors if needed.
        """
        self.config.update(new_config)

        # Update default values
        self.default_tp_pct = self.config.get("default_tp_pct", self.default_tp_pct)
        self.default_sl_pct = self.config.get("default_sl_pct", self.default_sl_pct)

        # Institutional scorer predictor is disabled; nothing to reinitialize.

    def validate_prediction(self, prediction: TPSLPrediction) -> bool:
        """
        Validate a TP/SL prediction meets minimum requirements.
        """
        # Check ranges
        if not (0.005 <= prediction.take_profit_pct <= 0.15):
            logger.warning(f"TP out of range: {prediction.take_profit_pct:.3%}")
            return False

        if not (0.003 <= prediction.stop_loss_pct <= 0.08):
            logger.warning(f"SL out of range: {prediction.stop_loss_pct:.3%}")
            return False

        # Check risk/reward ratio
        if prediction.take_profit_pct / prediction.stop_loss_pct < 2.0:
            logger.warning(
                f"Risk/reward ratio too low: {prediction.take_profit_pct/prediction.stop_loss_pct:.2f}"
            )
            return False

        return True

    def force_method(self, method: PredictionMethod) -> bool:
        """
        Force use of a specific prediction method (for testing).
        """
        if method in self.predictors and self.predictors[method].get(
            "available", False
        ):
            # Temporarily set highest priority
            old_priority = self.method_priorities[method]
            self.method_priorities = {k: 0 for k in self.method_priorities}
            self.method_priorities[method] = 100
            return True
        return False

    def restore_priorities(self):
        """Restore normal method priorities."""
        self.method_priorities = {
            PredictionMethod.ENHANCED_XGBOOST: 100,
            PredictionMethod.INSTITUTIONAL_SCORER: 80,
            PredictionMethod.ML_VPIN: 60,
            PredictionMethod.STATIC_FALLBACK: 20,
        }


# Factory function
def create_unified_tpsl_manager(config: Optional[Dict] = None) -> UnifiedTPSLManager:
    """Create and return a unified TP/SL manager."""
    return UnifiedTPSLManager(config)


# Singleton instance for global use
_unified_manager = None


def get_unified_tpsl_manager(config: Optional[Dict] = None) -> UnifiedTPSLManager:
    """Get or create the singleton unified TP/SL manager."""
    global _unified_manager
    if _unified_manager is None:
        _unified_manager = UnifiedTPSLManager(config)
    return _unified_manager
