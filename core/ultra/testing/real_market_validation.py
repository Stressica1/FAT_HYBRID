#!/usr/bin/env python3
"""
Real Market Data Validation

Validates the advanced orderbook system using real market data
from Bitget API. This ensures the system works with actual market
conditions, not just synthetic data.

Features:
- Real-time market data streaming from Bitget
- Live orderbook analysis validation
- Performance testing with real data
- Error handling for network issues
- Comparison with baseline metrics

Author: FATDOG Institutional Trading System
Date: December 2025
"""

import asyncio
import logging
import os
import time
import json
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd
import numpy as np

# Import real data components
from ..worker.trade_executor.executor import BitgetTradeExecutor
from ..worker.market_data_live import LiveMarketDataProvider
from ..orchestrator.advanced_orderbook_orchestrator import (
    AdvancedOrderbookOrchestrator,
    OrchestratorConfig,
    OrchestratorMode,
)
from ..worker.advanced_trading_integration import (
    AdvancedTradingIntegration,
    IntegrationConfig,
)
from .integration_test_runner import IntegrationTestRunner, TestSuiteConfig

logger = logging.getLogger(__name__)


@dataclass
class RealDataValidationConfig:
    """Configuration for real market data validation"""

    symbols: List[str] = field(
        default_factory=lambda: ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    )
    validation_duration_minutes: int = 10
    sample_interval_seconds: float = 5.0
    min_samples_per_symbol: int = 50
    performance_threshold_ms: float = 1000.0  # Higher threshold for real data
    enable_websocket_streaming: bool = True
    fallback_to_rest: bool = True
    save_samples: bool = True
    output_path: str = "real_data_validation_results"


@dataclass
class RealDataValidationResult:
    """Results from real market data validation"""

    validation_id: str
    start_time: datetime
    end_time: datetime
    symbols_validated: List[str]
    total_samples: int
    successful_samples: int
    failed_samples: int

    # Performance metrics
    avg_processing_time_ms: float
    max_processing_time_ms: float
    p95_processing_time_ms: float

    # Accuracy metrics
    signal_generation_rate: float
    avg_signal_confidence: float
    signal_distribution: Dict[str, int]

    # Error analysis
    error_types: Dict[str, int]
    network_errors: int
    component_errors: int

    # Overall assessment
    validation_passed: bool
    overall_score: float


class RealMarketDataValidator:
    """
    Real Market Data Validator

    Tests the advanced orderbook system with real market data:
    - Live orderbook streaming from Bitget
    - Real-time analysis validation
    - Performance measurement under real conditions
    - Error handling and recovery testing
    """

    def __init__(self, config: RealDataValidationConfig = None):
        self.config = config or RealDataValidationConfig()

        # Initialize real data components
        self.executor = None
        self.market_data_manager = None
        self.orchestrator = AdvancedOrderbookOrchestrator(
            OrchestratorConfig(
                mode=OrchestratorMode.NORMAL,
                component_timeout=0.5,  # Longer timeout for real data
                max_concurrent_symbols=10,
            )
        )
        self.integration = AdvancedTradingIntegration(
            IntegrationConfig(
                component_timeout=0.5,
                performance_threshold_ms=self.config.performance_threshold_ms,
            )
        )

        # Validation state
        self.validation_results = []
        self.error_counts = {}
        self.performance_samples = []
        self.current_validation_id = None

        logger.info("Real Market Data Validator initialized")

    async def validate_with_real_data(
        self, validation_id: str = None
    ) -> RealDataValidationResult:
        """Run validation using real market data"""
        try:
            self.current_validation_id = (
                validation_id or f"real_validation_{int(time.time())}"
            )

            logger.info(
                f"Starting real market data validation: {self.current_validation_id}"
            )

            # Initialize real data connections
            await self._initialize_real_data_connections()

            # Run validation for each symbol
            start_time = datetime.now()
            all_results = []

            for symbol in self.config.symbols:
                logger.info(f"Validating symbol: {symbol}")
                symbol_results = await self._validate_symbol(symbol)
                all_results.extend(symbol_results)

            end_time = datetime.now()

            # Compile results
            result = self._compile_validation_results(all_results, start_time, end_time)

            # Save results if requested
            if self.config.save_samples:
                await self._save_validation_results(result)

            logger.info(
                f"Real market data validation completed: {result.overall_score:.1f}/100"
            )

            return result

        except Exception as e:
            logger.error(f"Real market data validation failed: {e}")
            return self._create_error_result(str(e))
        finally:
            await self._cleanup_connections()

    async def _initialize_real_data_connections(self):
        """Initialize connections to real market data sources"""
        try:
            # Initialize executor for API access
            api_key = os.getenv("BITGET_API_KEY")
            secret_key = os.getenv("BITGET_SECRET_KEY")
            passphrase = os.getenv("BITGET_PASSPHRASE")

            if not all([api_key, secret_key, passphrase]):
                logger.warning("Missing API credentials - using demo mode")
                self.executor = None
                return

            self.executor = BitgetTradeExecutor(api_key, secret_key, passphrase)

            # Initialize market data provider
            self.market_data_provider = LiveMarketDataProvider()
            await self.market_data_provider.initialize()

            logger.info("Real market data connections initialized")

        except Exception as e:
            logger.error(f"Failed to initialize real data connections: {e}")
            if self.config.fallback_to_rest:
                logger.info("Falling back to REST API only")
                self.market_data_manager = None
            else:
                raise

    async def _validate_symbol(self, symbol: str) -> List[Dict[str, Any]]:
        """Validate a single symbol with real market data"""
        try:
            results = []
            samples_collected = 0
            validation_end = time.time() + (
                self.config.validation_duration_minutes * 60
            )

            while (
                time.time() < validation_end
                and samples_collected < self.config.min_samples_per_symbol
            ):
                try:
                    # Get real market data
                    market_data = await self._get_real_market_data(symbol)

                    if not market_data:
                        logger.warning(f"No market data available for {symbol}")
                        await asyncio.sleep(self.config.sample_interval_seconds)
                        continue

                    # Analyze with orchestrator
                    start_time = time.time()
                    orchestrator_result = await self.orchestrator.analyze_symbol(
                        symbol,
                        market_data.get("market_data", {}),
                        market_data.get("orderbook"),
                        market_data.get("trades", []),
                        market_data.get("l3_events", []),
                    )
                    processing_time = (time.time() - start_time) * 1000

                    # Analyze with integration
                    integration_result = (
                        await self.integration.analyze_orderbook_advanced(
                            symbol,
                            market_data.get("orderbook"),
                            market_data.get("trades", []),
                            self.executor,
                        )
                    )

                    # Record results
                    sample_result = {
                        "timestamp": datetime.now().isoformat(),
                        "symbol": symbol,
                        "success": orchestrator_result is not None,
                        "processing_time_ms": processing_time,
                        "orchestrator_signal": (
                            orchestrator_result.signal
                            if orchestrator_result
                            else "NONE"
                        ),
                        "orchestrator_confidence": (
                            orchestrator_result.confidence if orchestrator_result else 0
                        ),
                        "orchestrator_score": (
                            orchestrator_result.overall_score
                            if orchestrator_result
                            else 0
                        ),
                        "integration_signal": (
                            integration_result.side if integration_result else "NONE"
                        ),
                        "integration_strength": (
                            integration_result.strength if integration_result else 0
                        ),
                        "market_price": market_data.get("price", 0),
                        "market_volume": market_data.get("volume", 0),
                        "spread_bps": market_data.get("spread_bps", 0),
                    }

                    results.append(sample_result)
                    self.performance_samples.append(processing_time)
                    samples_collected += 1

                    logger.debug(
                        f"Sample {samples_collected} for {symbol}: "
                        f"Signal={orchestrator_result.signal if orchestrator_result else 'NONE'} "
                        f"Time={processing_time:.1f}ms"
                    )

                    # Wait for next sample
                    await asyncio.sleep(self.config.sample_interval_seconds)

                except Exception as e:
                    logger.error(f"Error processing sample for {symbol}: {e}")
                    self.error_counts[type(e).__name__] = (
                        self.error_counts.get(type(e).__name__, 0) + 1
                    )

            logger.info(f"Collected {samples_collected} samples for {symbol}")
            return results

        except Exception as e:
            logger.error(f"Symbol validation failed for {symbol}: {e}")
            return []

    async def _get_real_market_data(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Get real market data for a symbol"""
        try:
            if self.market_data_provider:
                # Get ticker data from provider
                ticker_data = await self.market_data_provider.get_ticker_data([symbol])
                if symbol in ticker_data:
                    market_info = ticker_data[symbol]
                    # Get orderbook from executor
                    orderbook = (
                        await self.executor.fetch_orderbook(symbol, limit=100)
                        if self.executor
                        else None
                    )
                    trades = (
                        await self.executor.fetch_recent_trades(symbol, limit=50)
                        if self.executor
                        else None
                    )
                    ticker = {
                        "last": market_info["price"],
                        "baseVolume": market_info["volume"],
                        "priceChangePercent": market_info["change_24h"] * 100,
                    }
            elif self.executor:
                # Use executor directly
                orderbook = await self.executor.fetch_orderbook(symbol, limit=100)
                trades = await self.executor.fetch_recent_trades(symbol, limit=50)
                ticker = await self.executor.fetch_ticker(symbol)
            else:
                # No data source available
                return None

            # Prepare market data
            market_data = {
                "symbol": symbol,
                "timestamp": time.time(),
                "price": float(ticker.get("last", 0)) if ticker else 0,
                "volume": float(ticker.get("baseVolume", 0)) if ticker else 0,
                "spread_bps": self._calculate_spread_bps(orderbook) if orderbook else 0,
                "volatility": 0.02,  # Would need historical data
                "orderbook": orderbook,
                "trades": trades,
                "l3_events": [],  # Not available from Bitget API
            }

            return market_data

        except Exception as e:
            logger.error(f"Failed to get real market data for {symbol}: {e}")
            return None

    def _calculate_spread_bps(self, orderbook: Dict[str, Any]) -> float:
        """Calculate spread in basis points"""
        try:
            if not orderbook or "bids" not in orderbook or "asks" not in orderbook:
                return 0

            bids = orderbook.get("bids", [])
            asks = orderbook.get("asks", [])

            if not bids or not asks:
                return 0

            best_bid = float(bids[0][0])
            best_ask = float(asks[0][0])
            mid_price = (best_bid + best_ask) / 2

            spread_bps = ((best_ask - best_bid) / mid_price) * 10000
            return spread_bps

        except Exception:
            return 0

    def _compile_validation_results(
        self,
        all_results: List[Dict[str, Any]],
        start_time: datetime,
        end_time: datetime,
    ) -> RealDataValidationResult:
        """Compile all validation results into summary"""
        try:
            # Basic metrics
            total_samples = len(all_results)
            successful_samples = sum(1 for r in all_results if r.get("success", False))
            failed_samples = total_samples - successful_samples

            # Performance metrics
            processing_times = [
                r["processing_time_ms"]
                for r in all_results
                if "processing_time_ms" in r
            ]
            avg_processing_time = np.mean(processing_times) if processing_times else 0
            max_processing_time = np.max(processing_times) if processing_times else 0
            p95_processing_time = (
                np.percentile(processing_times, 95) if processing_times else 0
            )

            # Signal metrics
            signal_samples = [
                r for r in all_results if r.get("orchestrator_signal") != "NONE"
            ]
            signal_generation_rate = (
                len(signal_samples) / total_samples if total_samples > 0 else 0
            )

            avg_confidence = (
                np.mean([r["orchestrator_confidence"] for r in signal_samples])
                if signal_samples
                else 0
            )

            # Signal distribution
            signal_distribution = {}
            for r in signal_samples:
                signal = r["orchestrator_signal"]
                signal_distribution[signal] = signal_distribution.get(signal, 0) + 1

            # Error analysis
            error_types = dict(self.error_counts)
            network_errors = sum(
                count
                for error, count in error_types.items()
                if "network" in error.lower()
                or "timeout" in error.lower()
                or "connection" in error.lower()
            )
            component_errors = sum(
                count
                for error, count in error_types.items()
                if error not in ["NetworkError", "TimeoutError", "ConnectionError"]
            )

            # Overall assessment
            performance_score = max(
                0,
                100
                - (avg_processing_time / self.config.performance_threshold_ms - 1)
                * 100,
            )
            reliability_score = (
                (successful_samples / total_samples) * 100 if total_samples > 0 else 0
            )
            signal_quality_score = avg_confidence * 100

            overall_score = (
                performance_score + reliability_score + signal_quality_score
            ) / 3
            validation_passed = (
                reliability_score >= 90  # 90% reliability
                and avg_processing_time
                <= self.config.performance_threshold_ms  # Performance threshold
                and avg_confidence >= 0.5  # Minimum confidence
            )

            return RealDataValidationResult(
                validation_id=self.current_validation_id,
                start_time=start_time,
                end_time=end_time,
                symbols_validated=self.config.symbols,
                total_samples=total_samples,
                successful_samples=successful_samples,
                failed_samples=failed_samples,
                avg_processing_time_ms=avg_processing_time,
                max_processing_time_ms=max_processing_time,
                p95_processing_time_ms=p95_processing_time,
                signal_generation_rate=signal_generation_rate,
                avg_signal_confidence=avg_confidence,
                signal_distribution=signal_distribution,
                error_types=error_types,
                network_errors=network_errors,
                component_errors=component_errors,
                validation_passed=validation_passed,
                overall_score=overall_score,
            )

        except Exception as e:
            logger.error(f"Failed to compile validation results: {e}")
            return self._create_error_result(str(e))

    async def _save_validation_results(self, result: RealDataValidationResult):
        """Save validation results to files"""
        try:
            output_dir = Path(self.config.output_path)
            output_dir.mkdir(exist_ok=True)

            # Save summary
            summary_file = output_dir / f"{self.current_validation_id}_summary.json"
            with open(summary_file, "w") as f:
                json.dump(
                    {
                        "validation_id": result.validation_id,
                        "start_time": result.start_time.isoformat(),
                        "end_time": result.end_time.isoformat(),
                        "symbols_validated": result.symbols_validated,
                        "total_samples": result.total_samples,
                        "successful_samples": result.successful_samples,
                        "failed_samples": result.failed_samples,
                        "avg_processing_time_ms": result.avg_processing_time_ms,
                        "max_processing_time_ms": result.max_processing_time_ms,
                        "p95_processing_time_ms": result.p95_processing_time_ms,
                        "signal_generation_rate": result.signal_generation_rate,
                        "avg_signal_confidence": result.avg_signal_confidence,
                        "signal_distribution": result.signal_distribution,
                        "error_types": result.error_types,
                        "network_errors": result.network_errors,
                        "component_errors": result.component_errors,
                        "validation_passed": result.validation_passed,
                        "overall_score": result.overall_score,
                    },
                    f,
                    indent=2,
                )

            # Save detailed samples
            if self.validation_results:
                samples_file = output_dir / f"{self.current_validation_id}_samples.csv"
                df = pd.DataFrame(self.validation_results)
                df.to_csv(samples_file, index=False)

            logger.info(f"Validation results saved to {output_dir}")

        except Exception as e:
            logger.error(f"Failed to save validation results: {e}")

    async def _cleanup_connections(self):
        """Clean up real data connections"""
        try:
            if self.market_data_provider:
                await self.market_data_provider.shutdown()

            if self.executor:
                await self.executor.close()

            logger.info("Real data connections cleaned up")

        except Exception as e:
            logger.warning(f"Error during cleanup: {e}")

    def _create_error_result(self, error_message: str) -> RealDataValidationResult:
        """Create error result for failed validation"""
        return RealDataValidationResult(
            validation_id="error",
            start_time=datetime.now(),
            end_time=datetime.now(),
            symbols_validated=[],
            total_samples=0,
            successful_samples=0,
            failed_samples=0,
            avg_processing_time_ms=0,
            max_processing_time_ms=0,
            p95_processing_time_ms=0,
            signal_generation_rate=0,
            avg_signal_confidence=0,
            signal_distribution={},
            error_types={"validation_error": 1},
            network_errors=0,
            component_errors=0,
            validation_passed=False,
            overall_score=0,
        )


# Factory function for easy usage
def create_real_market_validator(
    config: RealDataValidationConfig = None,
) -> RealMarketDataValidator:
    """Create real market data validator instance"""
    return RealMarketDataValidator(config)


# Main execution function
async def run_real_market_validation(
    validation_id: str = None, config: RealDataValidationConfig = None
) -> RealDataValidationResult:
    """Run real market data validation"""
    validator = create_real_market_validator(config)
    return await validator.validate_with_real_data(validation_id)
