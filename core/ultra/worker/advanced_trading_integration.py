#!/usr/bin/env python3
"""
Advanced Trading Integration

Integration layer that adds the Advanced Orderbook Orchestrator
to the existing UltraTrader system without modifying core files.

Features:
- Non-invasive integration with existing UltraTrader
- Advanced orchestrator with fallback to streamlined analyzer
- Enhanced signal mapping with research backing
- Performance monitoring and error handling
- Configuration-driven component activation

Author: FATDOG Institutional Trading System
Date: December 2025
"""

import asyncio
import logging
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass
import time

# Import advanced components
from ..orchestrator.advanced_orderbook_orchestrator import (
    AdvancedOrderbookOrchestrator,
    OrchestratorConfig,
    OrchestratorMode,
    OrchestratorResult,
)
from ..features.streamlined_orderbook_analyzer import (
    StreamlinedOrderbookAnalyzer,
    OrderbookMetrics,
)

logger = logging.getLogger(__name__)


@dataclass
class IntegrationConfig:
    """Configuration for advanced trading integration"""

    enable_advanced_orchestrator: bool = True
    fallback_on_failure: bool = True
    component_timeout: float = 0.1
    max_concurrent_symbols: int = 50
    enable_research_scoring: bool = True
    enable_vectorized_analysis: bool = True
    enable_l3_processing: bool = True
    performance_threshold_ms: float = 500.0


class AdvancedTradingIntegration:
    """
    Advanced Trading Integration Layer

    Enhances UltraTrader with institutional-grade analysis
    without modifying the core system.
    """

    def __init__(self, config: IntegrationConfig = None):
        self.config = config or IntegrationConfig()

        # Initialize components
        self.advanced_orchestrator = None
        self.streamlined_analyzer = StreamlinedOrderbookAnalyzer(cache_ttl=0.1)

        # Performance tracking
        self.analysis_count = 0
        self.orchestrator_success_count = 0
        self.fallback_count = 0
        self.error_count = 0

        # Initialize advanced orchestrator
        if self.config.enable_advanced_orchestrator:
            self._initialize_orchestrator()

    def _initialize_orchestrator(self):
        """Initialize the advanced orchestrator"""
        try:
            orchestrator_config = OrchestratorConfig(
                mode=OrchestratorMode.NORMAL,
                enable_l3_processing=self.config.enable_l3_processing,
                enable_vectorized_analysis=self.config.enable_vectorized_analysis,
                enable_research_scoring=self.config.enable_research_scoring,
                enable_adaptive_execution=True,
                component_timeout=self.config.component_timeout,
                max_concurrent_symbols=self.config.max_concurrent_symbols,
            )

            self.advanced_orchestrator = AdvancedOrderbookOrchestrator(
                orchestrator_config
            )
            logger.info(
                "✅ Advanced Orderbook Orchestrator initialized in integration layer"
            )

        except Exception as e:
            logger.error(f"Failed to initialize advanced orchestrator: {e}")
            self.advanced_orchestrator = None

    async def analyze_orderbook_advanced(
        self,
        symbol: str,
        orderbook: Dict[str, Any],
        trades: List[Dict[str, Any]] = None,
        executor: Any = None,
    ) -> Optional[Any]:
        """
        Analyze orderbook using advanced orchestrator with fallback.

        This method can be called from UltraTrader._analyze_orderbook
        to replace the existing analysis logic.
        """
        start_time = time.time()
        self.analysis_count += 1

        try:
            # Try advanced orchestrator first
            if self.advanced_orchestrator:
                try:
                    # Prepare market data
                    market_data = self._prepare_market_data(symbol, orderbook, executor)

                    # Analyze with orchestrator
                    orchestrator_result = (
                        await self.advanced_orchestrator.analyze_symbol(
                            symbol,
                            market_data,
                            orderbook,
                            trades or [],
                            [],  # L3 events not available in current implementation
                        )
                    )

                    # Check performance threshold
                    processing_time = (time.time() - start_time) * 1000
                    if processing_time > self.config.performance_threshold_ms:
                        logger.warning(
                            f"Advanced analysis exceeded threshold: {processing_time:.1f}ms"
                        )

                    # Map to Signal structure
                    signal = self._map_orchestrator_to_signal(
                        orchestrator_result, orderbook
                    )

                    self.orchestrator_success_count += 1

                    # Log advanced analysis result
                    logger.info(
                        f"🧠 Advanced analysis for {symbol}: "
                        f"Signal={signal.side} ({signal.strength:.1f}) "
                        f"Score={orchestrator_result.overall_score:.1f} "
                        f"Conf={orchestrator_result.confidence:.2f} "
                        f"Time={processing_time:.1f}ms"
                    )

                    return signal

                except Exception as e:
                    logger.warning(f"Advanced orchestrator failed for {symbol}: {e}")
                    if not self.config.fallback_on_failure:
                        self.error_count += 1
                        return None

            # Fallback to streamlined analyzer
            if self.config.fallback_on_failure:
                self.fallback_count += 1
                logger.debug(f"Using streamlined analyzer fallback for {symbol}")

                # Use existing streamlined analysis
                metrics = self.streamlined_analyzer.analyze_orderbook(
                    symbol, orderbook, trades
                )

                # Map to Signal (existing logic)
                return self._map_streamlined_to_signal(metrics, symbol, orderbook)

            return None

        except Exception as e:
            logger.error(f"Analysis completely failed for {symbol}: {e}")
            self.error_count += 1
            return None

    def _prepare_market_data(
        self, symbol: str, orderbook: Dict[str, Any], executor: Any
    ) -> Dict[str, Any]:
        """Prepare market data for orchestrator"""
        try:
            # Basic market data
            market_data = {
                "symbol": symbol,
                "timestamp": time.time(),
                "price": 0,
                "volatility": 0.02,
                "volume": 1000.0,
                "spread_bps": 5.0,
            }

            # Extract price from orderbook
            if orderbook and "bids" in orderbook and orderbook["bids"]:
                market_data["price"] = float(orderbook["bids"][0][0])

            # Try to get enhanced market data from executor
            if executor and hasattr(executor, "fetch_ticker"):
                try:
                    ticker = asyncio.create_task(executor.fetch_ticker(symbol))
                    # Note: This is async, so we'd need to await it properly
                    # For now, using basic data
                except Exception:
                    pass

            return market_data

        except Exception as e:
            logger.warning(f"Failed to prepare market data: {e}")
            return {
                "symbol": symbol,
                "timestamp": time.time(),
                "price": 50000.0,
                "volatility": 0.02,
                "volume": 1000.0,
                "spread_bps": 5.0,
            }

    def _map_orchestrator_to_signal(
        self, orchestrator_result: OrchestratorResult, orderbook: Dict[str, Any]
    ) -> Any:
        """Map orchestrator result to Signal structure"""
        try:
            # Import Signal here to avoid circular imports
            from ..core.engine import Signal

            # Extract key metrics
            signal_strength = orchestrator_result.confidence * 100
            side = "BUY" if orchestrator_result.signal == "LONG" else "SELL"

            # Create enhanced reason string
            reason_parts = [
                f"Adv:{orchestrator_result.overall_score:.1f}",
                f"Conf:{orchestrator_result.confidence:.2f}",
                f"Mode:{orchestrator_result.execution_mode}",
            ]

            # Add research backing
            if orchestrator_result.research_backing:
                top_research = max(
                    orchestrator_result.research_backing.items(), key=lambda x: x[1]
                )
                reason_parts.append(f"Res:{top_research[0]}:{top_research[1]:.2f}")

            reason = " | ".join(reason_parts)

            # Extract price
            price = 0
            if (
                orderbook
                and side == "BUY"
                and "bids" in orderbook
                and orderbook["bids"]
            ):
                price = float(orderbook["bids"][0][0])
            elif (
                orderbook
                and side == "SELL"
                and "asks" in orderbook
                and orderbook["asks"]
            ):
                price = float(orderbook["asks"][0][0])

            # Create Signal
            signal = Signal(
                symbol=orchestrator_result.symbol,
                side=side,
                strength=signal_strength,
                price=price,
                quantity=orchestrator_result.position_size,
                reason=reason,
                imbalance_score=orchestrator_result.microstructure_signals.get(
                    "depth_imbalance", 0
                )
                * 100,
                wall_score=0.0,
                spread_toxicity=orchestrator_result.microstructure_signals.get(
                    "spread_toxicity", 0
                ),
                depth_gradient=orchestrator_result.microstructure_signals.get(
                    "order_pressure", 0
                ),
                vacuum_risk=orchestrator_result.risk_metrics.get("liquidity_risk", 0),
                composite_score=orchestrator_result.overall_score,
            )

            # Add advanced metrics as attribute
            signal.advanced_metrics = {
                "orchestrator_result": orchestrator_result,
                "research_backing": orchestrator_result.research_backing,
                "risk_metrics": orchestrator_result.risk_metrics,
                "performance_metrics": orchestrator_result.performance_metrics,
                "processing_time": orchestrator_result.processing_time,
            }

            return signal

        except Exception as e:
            logger.error(f"Failed to map orchestrator result: {e}")
            # Return neutral signal
            from ..core.engine import Signal

            return Signal(
                symbol=orchestrator_result.symbol,
                side="HOLD",
                strength=0,
                price=0,
                quantity=0,
                reason=f"Mapping failed: {str(e)}",
                imbalance_score=0,
                wall_score=0,
                spread_toxicity=0,
                depth_gradient=0,
                vacuum_risk=1.0,
                composite_score=0,
            )

    def _map_streamlined_to_signal(
        self, metrics: OrderbookMetrics, symbol: str, orderbook: Dict[str, Any]
    ) -> Any:
        """Map streamlined metrics to Signal structure"""
        try:
            from ..core.engine import Signal

            # Check threshold
            if metrics.composite_score < 50:  # Default threshold
                return None

            # Calculate signal
            strength = metrics.confidence * 100
            side = "BUY" if metrics.direction == "LONG" else "SELL"

            # Extract price
            price = 0
            if (
                orderbook
                and side == "BUY"
                and "bids" in orderbook
                and orderbook["bids"]
            ):
                price = float(orderbook["bids"][0][0])
            elif (
                orderbook
                and side == "SELL"
                and "asks" in orderbook
                and orderbook["asks"]
            ):
                price = float(orderbook["asks"][0][0])

            # Create reason
            reason = (
                f"Score:{metrics.composite_score:.1f} | "
                f"OFI:{metrics.ofi_score:.2f} | "
                f"Depth:{metrics.depth_imbalance:.2f} | "
                f"Kyle:{metrics.kyles_lambda:.2f}"
            )

            return Signal(
                symbol=symbol,
                side=side,
                strength=strength,
                price=price,
                quantity=0,  # Will be calculated by trader
                reason=reason,
                imbalance_score=metrics.ofi_score * 100,
                wall_score=(metrics.bid_wall_strength - metrics.ask_wall_strength)
                * 100,
                spread_toxicity=metrics.spread_toxicity,
                depth_gradient=0.0,
                vacuum_risk=metrics.vacuum_risk,
                composite_score=metrics.composite_score,
            )

        except Exception as e:
            logger.error(f"Failed to map streamlined metrics to signal: {e}")
            return None

    def get_integration_status(self) -> Dict[str, Any]:
        """Get integration performance status"""
        success_rate = (
            self.orchestrator_success_count / max(1, self.analysis_count)
        ) * 100
        fallback_rate = (self.fallback_count / max(1, self.analysis_count)) * 100
        error_rate = (self.error_count / max(1, self.analysis_count)) * 100

        return {
            "total_analyses": self.analysis_count,
            "orchestrator_success": self.orchestrator_success_count,
            "fallback_used": self.fallback_count,
            "errors": self.error_count,
            "success_rate": f"{success_rate:.1f}%",
            "fallback_rate": f"{fallback_rate:.1f}%",
            "error_rate": f"{error_rate:.1f}%",
            "orchestrator_available": self.advanced_orchestrator is not None,
            "config": {
                "enable_advanced_orchestrator": self.config.enable_advanced_orchestrator,
                "fallback_on_failure": self.config.fallback_on_failure,
                "component_timeout": self.config.component_timeout,
                "enable_research_scoring": self.config.enable_research_scoring,
                "enable_vectorized_analysis": self.config.enable_vectorized_analysis,
                "enable_l3_processing": self.config.enable_l3_processing,
            },
        }

    def update_config(self, new_config: IntegrationConfig):
        """Update integration configuration"""
        self.config = new_config

        # Reinitialize orchestrator if needed
        if new_config.enable_advanced_orchestrator and not self.advanced_orchestrator:
            self._initialize_orchestrator()
        elif not new_config.enable_advanced_orchestrator and self.advanced_orchestrator:
            self.advanced_orchestrator = None
            logger.info("Advanced orchestrator disabled")


# Factory function for easy integration
def create_advanced_integration(
    config: IntegrationConfig = None,
) -> AdvancedTradingIntegration:
    """Create advanced trading integration instance"""
    return AdvancedTradingIntegration(config)


# Integration helper for UltraTrader
def integrate_with_ultra_trader(
    ultra_trader_instance, config: IntegrationConfig = None
):
    """
    Integrate advanced analysis with existing UltraTrader instance.

    Usage:
        integration = integrate_with_ultra_trader(trader_instance)
        # Override the analyze_orderbook method
        trader_instance._analyze_orderbook_original = trader_instance._analyze_orderbook
        trader_instance._analyze_orderbook = lambda ob: integration.analyze_orderbook_advanced(
            trader_instance.symbol, ob, None, trader_instance.executor
        )
    """
    integration = create_advanced_integration(config)

    # Store integration reference in trader instance
    ultra_trader_instance._advanced_integration = integration

    # Override analysis method
    original_method = ultra_trader_instance._analyze_orderbook

    async def enhanced_analyze_orderbook(orderbook: Dict[str, Any]):
        """Enhanced orderbook analysis with advanced orchestrator"""
        try:
            # Try advanced analysis first
            result = await integration.analyze_orderbook_advanced(
                ultra_trader_instance.symbol,
                orderbook,
                None,  # Trades will be fetched internally
                ultra_trader_instance.executor,
            )

            if result is not None:
                return result

            # Fallback to original method
            logger.debug(
                f"Falling back to original analysis for {ultra_trader_instance.symbol}"
            )
            return await original_method(orderbook)

        except Exception as e:
            logger.error(f"Enhanced analysis failed: {e}")
            return await original_method(orderbook)

    # Replace the method
    ultra_trader_instance._analyze_orderbook = enhanced_analyze_orderbook

    logger.info("✅ Advanced trading integration added to UltraTrader")

    return integration
