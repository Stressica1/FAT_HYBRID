#!/usr/bin/env python3
"""
Advanced Orderbook Orchestrator

Integration layer that orchestrates all advanced orderbook analysis components.
Provides a clean facade API for the FATDOG trading system.

Features:
- Unified interface for all 7 advanced components
- Real-time data flow management
- Component error handling and fallback
- Performance monitoring and optimization
- Configurable component weights and thresholds
- End-to-end signal pipeline orchestration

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
import time
import json
import warnings

warnings.filterwarnings("ignore")

# Import all advanced components
from ..strategies.advanced_l3_order_processor import AdvancedL3OrderProcessor
from ..strategies.enhanced_l2_market_impact import EnhancedL2MarketImpact
from ..strategies.advanced_directional_bias_generator import (
    AdvancedDirectionalBiasGenerator,
)
from ..worker.adaptive_signal_executor import AdaptiveSignalExecutor
from ..strategies.research_backed_institutional_scorer import (
    ResearchBackedInstitutionalScorer,
)
from ..strategies.vectorized_l2_combo_analyzer import VectorizedL2ComboAnalyzer

logger = logging.getLogger(__name__)


class OrchestratorMode(Enum):
    """Orchestrator operation modes"""

    NORMAL = "normal"
    HIGH_FREQUENCY = "high_frequency"
    RESEARCH_FOCUSED = "research_focused"
    PERFORMANCE_OPTIMIZED = "performance_optimized"
    STRESS_TESTING = "stress_testing"


@dataclass
class OrchestratorConfig:
    """Configuration for the orchestrator"""

    mode: OrchestratorMode = OrchestratorMode.NORMAL
    enable_l3_processing: bool = True
    enable_vectorized_analysis: bool = True
    enable_research_scoring: bool = True
    enable_adaptive_execution: bool = True
    component_timeout: float = 0.1  # 100ms timeout per component
    max_concurrent_symbols: int = 100
    error_tolerance: float = 0.1  # 10% error tolerance
    performance_thresholds: Dict[str, float] = field(
        default_factory=lambda: {
            "max_total_time": 0.5,  # 500ms total processing time
            "min_confidence": 0.87,  # Minimum confidence to execute
            "max_risk_score": 0.8,  # Maximum risk score allowed
        }
    )


@dataclass
class OrchestratorResult:
    """Result from the orchestrator"""

    timestamp: datetime
    symbol: str
    signal: str  # 'LONG', 'SHORT', 'HOLD'
    confidence: float
    position_size: float
    execution_mode: str
    component_results: Dict[str, Any]
    performance_metrics: Dict[str, float]
    risk_metrics: Dict[str, float]
    research_backing: Dict[str, float]
    microstructure_signals: Dict[str, float]
    overall_score: float
    processing_time: float


class AdvancedOrderbookOrchestrator:
    """
    Advanced Orderbook Orchestrator

    Integrates all 7 advanced components:
    1. Advanced L3 Order Event Processor
    2. Enhanced L2 Market Impact Calculator
    3. Advanced Directional Bias Generator
    4. Adaptive Signal Executor
    5. Research-Backed Institutional Scorer
    6. Vectorized L2 Combo Analyzer
    7. Comprehensive Validation Framework
    """

    def __init__(self, config: OrchestratorConfig = None):
        self.config = config or OrchestratorConfig()

        # Performance tracking
        self.performance_history = deque(maxlen=1000)
        self.error_counts = defaultdict(int)
        self.component_health = {}

        # Initialize all components
        self.components = {}
        self._initialize_components()

        # Data flow management
        self.data_cache = {}
        self.result_cache = {}
        self.last_update = {}

        # Orchestration state
        self.current_mode = self.config.mode
        self.active_symbols = set()
        self.processing_queue = asyncio.Queue()

        logger.info(
            f"Advanced Orderbook Orchestrator initialized in {self.config.mode.value} mode"
        )

    def _initialize_components(self):
        """Initialize all advanced components"""
        try:
            # Core analysis components
            self.components["l3_processor"] = AdvancedL3OrderProcessor()
            self.components["l2_impact"] = EnhancedL2MarketImpact()
            self.components["bias_generator"] = AdvancedDirectionalBiasGenerator()
            self.components["signal_executor"] = AdaptiveSignalExecutor()

            # Advanced components
            self.components["research_scorer"] = ResearchBackedInstitutionalScorer()
            self.components["vectorized_analyzer"] = VectorizedL2ComboAnalyzer()

            # Initialize component health
            for name in self.components.keys():
                self.component_health[name] = {
                    "status": "healthy",
                    "last_error": None,
                    "error_count": 0,
                    "avg_response_time": 0.0,
                }

            logger.info("All advanced components initialized successfully")

        except Exception as e:
            logger.error(f"Component initialization failed: {e}")
            raise

    async def analyze_symbol(
        self,
        symbol: str,
        market_data: Dict[str, Any],
        orderbook: Dict[str, Any] = None,
        trades: List[Dict[str, Any]] = None,
        l3_events: List[Any] = None,
    ) -> OrchestratorResult:
        """
        Analyze a single symbol using all advanced components

        Main entry point for symbol analysis.
        """
        start_time = time.time()

        try:
            # Update active symbols
            self.active_symbols.add(symbol)

            # Initialize result tracking
            component_results = {}
            performance_metrics = {}
            risk_metrics = {}

            # Step 0: Detect market regime (used by multiple components)
            volatility = market_data.get("volatility", 0.01)
            momentum = market_data.get("momentum", 0.0)
            current_regime = self.components["research_scorer"].detect_regime(
                volatility, momentum
            )
            market_data["detected_regime"] = current_regime
            logger.debug(
                f"Detected regime for {symbol}: {current_regime} (vol={volatility:.2%}, mom={momentum:+.2f})"
            )

            # Step 1: L3 Order Event Processing
            if self.config.enable_l3_processing and l3_events:
                # Process events one by one and aggregate results
                l3_results = []
                for event in l3_events[:10]:  # Limit to first 10 events for performance
                    try:
                        l3_result = await self._process_with_timeout(
                            self.components["l3_processor"].process_order_event,
                            event,
                            component_name="l3_processor",
                        )
                        l3_results.append(l3_result)
                    except Exception as e:
                        logger.warning(f"L3 event processing failed: {e}")

                # Use the last successful result or create neutral one
                l3_result = (
                    l3_results[-1]
                    if l3_results
                    else self._create_neutral_l3_result(symbol)
                )
                component_results["l3_analysis"] = l3_result
                performance_metrics["l3_processing_time"] = time.time() - start_time

            # Step 2: Enhanced L2 Market Impact Calculation
            l2_result = await self._process_with_timeout(
                self.components["l2_impact"].calculate_market_impact,
                symbol,
                orderbook,
                trades,
                component_name="l2_impact",
            )
            component_results["l2_impact"] = l2_result
            performance_metrics["l2_impact_time"] = time.time() - start_time

            # Step 3: Vectorized L2 Combo Analysis
            if self.config.enable_vectorized_analysis and orderbook:
                vectorized_results = await self._process_with_timeout(
                    self.components[
                        "vectorized_analyzer"
                    ].analyze_vectorized_orderbooks,
                    {symbol: orderbook},
                    component_name="vectorized_analyzer",
                )
                if symbol in vectorized_results:
                    component_results["vectorized_analysis"] = vectorized_results[
                        symbol
                    ]
                    performance_metrics["vectorized_analysis_time"] = (
                        time.time() - start_time
                    )

            # Step 4: Research-Backed Institutional Scoring
            if self.config.enable_research_scoring:
                research_score = await self._process_with_timeout(
                    self.components["research_scorer"].calculate_institutional_score,
                    symbol,
                    market_data,
                    orderbook,
                    trades,
                    component_name="research_scorer",
                )
                component_results["research_score"] = research_score
                performance_metrics["research_scoring_time"] = time.time() - start_time

            # Step 5: Advanced Directional Bias Generation
            # Combine signals from multiple components
            signal_components = self._extract_signal_components(component_results)
            bias_result = await self._process_with_timeout(
                self.components["bias_generator"].generate_directional_bias,
                symbol,
                signal_components,
                market_data,
                component_name="bias_generator",
            )
            component_results["directional_bias"] = bias_result
            performance_metrics["bias_generation_time"] = time.time() - start_time

            # Step 6: Adaptive Signal Execution
            if self.config.enable_adaptive_execution:
                signal_data = self._prepare_signal_data(bias_result, component_results)

                # Ensure market_data has current_price for TP/SL calculation
                if orderbook and "current_price" not in market_data:
                    if orderbook.get("bids") and orderbook.get("asks"):
                        mid_price = (
                            orderbook["bids"][0][0] + orderbook["asks"][0][0]
                        ) / 2
                        market_data["current_price"] = mid_price
                    elif orderbook.get("bids"):
                        market_data["current_price"] = orderbook["bids"][0][0]
                    elif orderbook.get("asks"):
                        market_data["current_price"] = orderbook["asks"][0][0]

                assessment = await self._process_with_timeout(
                    self.components["signal_executor"].assess_signal_quality,
                    signal_data,
                    market_data,
                    component_name="signal_executor",
                )
                decision = await self._process_with_timeout(
                    self.components["signal_executor"].make_execution_decision,
                    assessment,
                    component_name="signal_executor",
                )
                component_results["execution_decision"] = decision
                performance_metrics["execution_time"] = time.time() - start_time

            # Compile final result
            total_processing_time = time.time() - start_time

            # Extract key metrics
            final_signal = (
                decision.direction.value
                if hasattr(decision.direction, "value")
                else (
                    decision.direction
                    if "execution_decision" in component_results
                    else "HOLD"
                )
            )
            final_confidence = (
                assessment.confidence_score if "assessment" in locals() else 0.5
            )
            final_position_size = (
                decision.max_position_size
                if "execution_decision" in component_results
                else 0.0
            )
            execution_mode = (
                decision.execution_mode.value
                if hasattr(decision.execution_mode, "value")
                else (
                    decision.execution_mode
                    if "execution_decision" in component_results
                    else "IMMEDIATE"
                )
            )

            # Calculate overall score
            overall_score = self._calculate_overall_score(component_results)

            # Extract research backing
            research_backing = (
                research_score.research_backing
                if "research_score" in component_results
                else {}
            )

            # Extract microstructure signals
            microstructure_signals = (
                component_results.get("vectorized_analysis", {}).signals
                if "vectorized_analysis" in component_results
                else {}
            )

            # Calculate risk metrics
            risk_metrics = self._calculate_risk_metrics(component_results, market_data)

            result = OrchestratorResult(
                timestamp=datetime.now(),
                symbol=symbol,
                signal=final_signal,
                confidence=final_confidence,
                position_size=final_position_size,
                execution_mode=execution_mode,
                component_results=component_results,
                performance_metrics=performance_metrics,
                risk_metrics=risk_metrics,
                research_backing={
                    source.name: score for source, score in research_backing.items()
                },
                microstructure_signals={
                    signal.name: value
                    for signal, value in microstructure_signals.items()
                },
                overall_score=overall_score,
                processing_time=total_processing_time,
            )

            # Update performance tracking
            self._update_performance_metrics(symbol, result)

            # Cache result
            self.result_cache[symbol] = result
            self.last_update[symbol] = datetime.now()

            return result

        except Exception as e:
            logger.error(f"Orchestrator analysis failed for {symbol}: {e}")
            self.error_counts[symbol] += 1
            return self._create_fallback_result(symbol, start_time)

    async def analyze_multiple_symbols(
        self, symbols_data: Dict[str, Dict[str, Any]]
    ) -> Dict[str, OrchestratorResult]:
        """
        Analyze multiple symbols in parallel

        Optimized for high-frequency multi-symbol analysis.
        """
        try:
            # Limit concurrent symbols based on configuration
            symbols_to_process = list(symbols_data.keys())[
                : self.config.max_concurrent_symbols
            ]

            # Create tasks for parallel processing
            tasks = []
            for symbol in symbols_to_process:
                data = symbols_data[symbol]
                task = self.analyze_symbol(
                    symbol,
                    data.get("market_data", {}),
                    data.get("orderbook"),
                    data.get("trades", []),
                    data.get("l3_events", []),
                )
                tasks.append(task)

            # Execute all tasks concurrently
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Compile results
            final_results = {}
            for i, symbol in enumerate(symbols_to_process):
                if isinstance(results[i], Exception):
                    logger.error(f"Parallel analysis failed for {symbol}: {results[i]}")
                    final_results[symbol] = self._create_fallback_result(
                        symbol, time.time()
                    )
                else:
                    final_results[symbol] = results[i]

            return final_results

        except Exception as e:
            logger.error(f"Multi-symbol analysis failed: {e}")
            return {
                symbol: self._create_fallback_result(symbol, time.time())
                for symbol in symbols_data.keys()
            }

    async def _process_with_timeout(self, func, *args, component_name: str):
        """Process component with timeout and error handling"""
        try:
            result = await asyncio.wait_for(
                func(*args), timeout=self.config.component_timeout
            )

            # Update component health
            self.component_health[component_name]["status"] = "healthy"
            self.component_health[component_name]["last_error"] = None

            return result

        except asyncio.TimeoutError:
            logger.warning(f"Component {component_name} timed out")
            self.component_health[component_name]["status"] = "timeout"
            self.component_health[component_name]["error_count"] += 1
            return None

        except Exception as e:
            logger.warning(f"Component {component_name} failed: {e}")
            self.component_health[component_name]["status"] = "error"
            self.component_health[component_name]["last_error"] = str(e)
            self.component_health[component_name]["error_count"] += 1
            return None

    def _extract_signal_components(
        self, component_results: Dict[str, Any]
    ) -> List[Any]:
        """Extract signal components from component results"""
        from ..strategies.advanced_directional_bias_generator import (
            SignalComponent,
            SignalSource,
        )

        components = []

        # L2 impact signals
        if "l2_impact" in component_results and component_results["l2_impact"]:
            l2_impact = component_results["l2_impact"]
            components.append(
                SignalComponent(
                    source=SignalSource.ORDER_FLOW,
                    value=l2_impact.temporary_impact + l2_impact.permanent_impact,
                    confidence=0.8,
                    timestamp=datetime.now(),
                    weight=1.0,
                    metadata={"ofi_score": l2_impact.ofi_score},
                )
            )

        # Vectorized analysis signals
        if (
            "vectorized_analysis" in component_results
            and component_results["vectorized_analysis"]
        ):
            vectorized = component_results["vectorized_analysis"]
            components.append(
                SignalComponent(
                    source=SignalSource.MICROSTRUCTURE,
                    value=vectorized.composite_score / 100,
                    confidence=vectorized.confidence_level,
                    timestamp=datetime.now(),
                    weight=1.0,
                    metadata={"composite_score": vectorized.composite_score},
                )
            )

        # Research scoring signals
        if (
            "research_score" in component_results
            and component_results["research_score"]
        ):
            research = component_results["research_score"]
            components.append(
                SignalComponent(
                    source=SignalSource.MARKET_IMPACT,
                    value=research.composite_score / 100,
                    confidence=research.confidence_level,
                    timestamp=datetime.now(),
                    weight=1.0,
                    metadata={"research_quality": research.research_quality_score},
                )
            )

        return components

    def _prepare_signal_data(
        self, bias_result: Any, component_results: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare signal data for execution"""
        signal_data = {
            "strength": bias_result.signal_strength if bias_result else 0.5,
            "confidence": bias_result.confidence_score if bias_result else 0.5,
            "direction": (
                bias_result.directional_bias.value
                if bias_result and hasattr(bias_result.directional_bias, "value")
                else bias_result.directional_bias if bias_result else "neutral"
            ),
        }

        # Add component-specific data
        if "l2_impact" in component_results:
            signal_data["market_impact"] = (
                component_results["l2_impact"].__dict__
                if component_results["l2_impact"]
                else {}
            )

        if "research_score" in component_results:
            signal_data["research_score"] = (
                component_results["research_score"].__dict__
                if component_results["research_score"]
                else {}
            )

        return signal_data

    def _calculate_overall_score(self, component_results: Dict[str, Any]) -> float:
        """Calculate overall score from all components"""
        scores = []

        # L2 impact score
        if "l2_impact" in component_results and component_results["l2_impact"]:
            l2_impact = component_results["l2_impact"]
            impact_score = (
                l2_impact.temporary_impact + l2_impact.permanent_impact
            ) * 100
            scores.append(impact_score)

        # Vectorized analysis score
        if (
            "vectorized_analysis" in component_results
            and component_results["vectorized_analysis"]
        ):
            vectorized = component_results["vectorized_analysis"]
            scores.append(vectorized.composite_score)

        # Research scoring
        if (
            "research_score" in component_results
            and component_results["research_score"]
        ):
            research = component_results["research_score"]
            scores.append(research.composite_score)

        # Directional bias
        if (
            "directional_bias" in component_results
            and component_results["directional_bias"]
        ):
            bias = component_results["directional_bias"]
            bias_score = bias.signal_strength * bias.confidence_score * 100
            scores.append(bias_score)

        return np.mean(scores) if scores else 50.0

    def _calculate_risk_metrics(
        self, component_results: Dict[str, Any], market_data: Dict[str, Any]
    ) -> Dict[str, float]:
        """Calculate comprehensive risk metrics"""
        risk_metrics = {}

        # Market volatility risk
        risk_metrics["volatility_risk"] = market_data.get("volatility", 0.01) * 10

        # Liquidity risk
        if "l2_impact" in component_results and component_results["l2_impact"]:
            l2_impact = component_results["l2_impact"]
            risk_metrics["liquidity_risk"] = l2_impact.liquidity_vacuum_risk

        # Execution risk
        if (
            "vectorized_analysis" in component_results
            and component_results["vectorized_analysis"]
        ):
            vectorized = component_results["vectorized_analysis"]
            risk_metrics["execution_risk"] = 1.0 - vectorized.liquidity_quality

        # Research risk
        if (
            "research_score" in component_results
            and component_results["research_score"]
        ):
            research = component_results["research_score"]
            risk_metrics["research_risk"] = 1.0 - research.research_quality_score

        # Overall risk
        risk_metrics["overall_risk"] = np.mean(list(risk_metrics.values()))

        return risk_metrics

    def _update_performance_metrics(self, symbol: str, result: OrchestratorResult):
        """Update performance tracking metrics"""
        self.performance_history.append(
            {
                "symbol": symbol,
                "timestamp": result.timestamp,
                "processing_time": result.processing_time,
                "confidence": result.confidence,
                "overall_score": result.final_score,
            }
        )

        # Update component response times
        for component_name, time_key in [
            ("l3_processor", "l3_processing_time"),
            ("l2_impact", "l2_impact_time"),
            ("vectorized_analyzer", "vectorized_analysis_time"),
            ("research_scorer", "research_scoring_time"),
            ("bias_generator", "bias_generation_time"),
            ("signal_executor", "execution_time"),
        ]:
            if time_key in result.performance_metrics:
                response_time = result.performance_metrics[time_key]
                current_avg = self.component_health[component_name]["avg_response_time"]
                # Exponential moving average
                self.component_health[component_name]["avg_response_time"] = (
                    current_avg * 0.9 + response_time * 0.1
                )

    def _create_fallback_result(
        self, symbol: str, start_time: float
    ) -> OrchestratorResult:
        """Create fallback result when analysis fails"""
        return OrchestratorResult(
            timestamp=datetime.now(),
            symbol=symbol,
            signal="HOLD",
            confidence=0.0,
            position_size=0.0,
            execution_mode="passive",
            component_results={},
            performance_metrics={},
            risk_metrics={},
            research_backing={},
            microstructure_signals={},
            overall_score=0.0,
            processing_time=time.time() - start_time,
        )

    def _create_neutral_l3_result(self, symbol: str):
        """Create a neutral L3 analysis result"""
        from ..strategies.advanced_l3_order_processor import L3AnalysisResult
        from ..strategies.advanced_l3_order_processor import DirectionalBias

        return L3AnalysisResult(
            timestamp=datetime.now(),
            symbol=symbol,
            directional_bias=DirectionalBias.NEUTRAL,
            confidence=0.5,
            pattern_signals={},
            toxicity_score=0.0,
            market_maker_activity=0.5,
            execution_quality=0.5,
            predictive_signals={},
            order_flow_metrics={},
        )

    def get_orchestrator_status(self) -> Dict[str, Any]:
        """Get comprehensive orchestrator status"""
        return {
            "mode": (
                self.current_mode.value
                if hasattr(self.current_mode, "value")
                else self.current_mode
            ),
            "active_symbols": list(self.active_symbols),
            "total_analyzed": len(self.performance_history),
            "component_health": self.component_health,
            "error_counts": dict(self.error_counts),
            "performance_summary": self._calculate_performance_summary(),
            "cache_sizes": {
                "data_cache": len(self.data_cache),
                "result_cache": len(self.result_cache),
            },
        }

    def _calculate_performance_summary(self) -> Dict[str, float]:
        """Calculate performance summary from history"""
        if not self.performance_history:
            return {}

        recent_performance = list(self.performance_history)[-100:]  # Last 100 analyses

        processing_times = [p["processing_time"] for p in recent_performance]
        confidences = [p["confidence"] for p in recent_performance]
        scores = [p["overall_score"] for p in recent_performance]

        return {
            "avg_processing_time": np.mean(processing_times),
            "max_processing_time": np.max(processing_times),
            "min_processing_time": np.min(processing_times),
            "avg_confidence": np.mean(confidences),
            "avg_score": np.mean(scores),
            "success_rate": sum(1 for p in recent_performance if p["confidence"] > 0.5)
            / len(recent_performance),
        }

    def update_mode(self, new_mode: OrchestratorMode):
        """Update orchestrator mode"""
        logger.info(
            f"Updating orchestrator mode from {self.current_mode.value if hasattr(self.current_mode, 'value') else self.current_mode} to {new_mode.value if hasattr(new_mode, 'value') else new_mode}",
        )
        self.current_mode = new_mode

        # Adjust configuration based on mode
        if new_mode == OrchestratorMode.HIGH_FREQUENCY:
            self.config.component_timeout = 0.05  # 50ms for high frequency
            self.config.enable_l3_processing = False  # Skip L3 for speed
        elif new_mode == OrchestratorMode.RESEARCH_FOCUSED:
            self.config.enable_research_scoring = True
            self.config.component_timeout = 0.2  # More time for research
        elif new_mode == OrchestratorMode.STRESS_TESTING:
            self.config.error_tolerance = 0.2  # Higher tolerance for stress

    def clear_caches(self):
        """Clear all caches"""
        self.data_cache.clear()
        self.result_cache.clear()
        logger.info("All caches cleared")

    def get_top_opportunities(self, n: int = 10) -> List[OrchestratorResult]:
        """Get top trading opportunities from recent analyses"""
        # Get recent results with high scores
        recent_results = [
            self.result_cache[symbol]
            for symbol in self.last_update.keys()
            if symbol in self.result_cache
        ]

        # Sort by overall score
        sorted_results = sorted(
            recent_results, key=lambda r: r.overall_score, reverse=True
        )

        return sorted_results[:n]
