#!/usr/bin/env python3
"""
Brute Force Cycle Tester for Advanced Orderbook System

Comprehensive stress testing framework that runs the system through
thousands of cycles with various edge cases and market conditions.

Features:
- 10,000+ cycle testing with synthetic data
- Edge case injection (empty books, extreme spreads, etc.)
- Memory leak detection and performance monitoring
- Component failure simulation and recovery testing
- Concurrent processing stress tests
- Real-time performance regression detection
- Automated failure analysis and reporting

Author: FATDOG Institutional Trading System
Date: December 2025
"""

import asyncio
import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Any, Union, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import logging
import time
import gc
import psutil
import tracemalloc
import random
from collections import defaultdict, deque
import json
import warnings

warnings.filterwarnings("ignore")

# Import system components
from ..orchestrator.advanced_orderbook_orchestrator import (
    AdvancedOrderbookOrchestrator,
    OrchestratorConfig,
    OrchestratorMode,
)
from .synthetic_data_generator import (
    SyntheticDataGenerator,
    SyntheticDataConfig,
    MarketRegime,
)
from .comprehensive_validation_framework import (
    ComprehensiveValidationFramework,
    TestLevel,
)

logger = logging.getLogger(__name__)


class TestIntensity(Enum):
    """Test intensity levels"""

    LIGHT = "light"  # 1,000 cycles
    MODERATE = "moderate"  # 10,000 cycles
    HEAVY = "heavy"  # 100,000 cycles
    EXTREME = "extreme"  # 1,000,000 cycles


class FailureType(Enum):
    """Types of failures to simulate"""

    MEMORY_PRESSURE = "memory_pressure"
    NETWORK_TIMEOUT = "network_timeout"
    DATA_CORRUPTION = "data_corruption"
    COMPONENT_CRASH = "component_crash"
    EXTERNAL_API_FAILURE = "external_api_failure"
    CONCURRENT_OVERLOAD = "concurrent_overload"


@dataclass
class CycleTestConfig:
    """Configuration for cycle testing"""

    intensity: TestIntensity = TestIntensity.MODERATE
    enable_memory_tracking: bool = True
    enable_performance_monitoring: bool = True
    enable_failure_simulation: bool = True
    max_concurrent_cycles: int = 10
    cycle_timeout: float = 1.0  # 1 second per cycle
    memory_limit_mb: float = 2048  # 2GB memory limit
    performance_degradation_threshold: float = 0.2  # 20% degradation allowed
    failure_injection_rate: float = 0.01  # 1% failure injection


@dataclass
class CycleResult:
    """Result of a single test cycle"""

    cycle_id: int
    timestamp: datetime
    success: bool
    processing_time: float
    memory_usage_mb: float
    error_message: Optional[str] = None
    component_failures: List[str] = field(default_factory=list)
    performance_metrics: Dict[str, float] = field(default_factory=dict)
    signal_generated: bool = False
    signal_confidence: float = 0.0


@dataclass
class CycleTestReport:
    """Comprehensive cycle test report"""

    test_id: str
    start_time: datetime
    end_time: datetime
    total_cycles: int
    successful_cycles: int
    failed_cycles: int
    success_rate: float
    avg_processing_time: float
    max_processing_time: float
    min_processing_time: float
    memory_leak_detected: bool
    performance_regression_detected: bool
    failure_analysis: Dict[str, int]
    performance_trend: List[float]
    recommendations: List[str]


class BruteForceCycleTester:
    """
    Brute Force Cycle Tester

    Stress tests the system through thousands of cycles:
    - Synthetic data generation with various regimes
    - Component failure simulation
    - Memory leak detection
    - Performance regression monitoring
    - Concurrent processing validation
    """

    def __init__(self, config: CycleTestConfig = None):
        self.config = config or CycleTestConfig()

        # Initialize test components
        self.orchestrator = AdvancedOrderbookOrchestrator()
        self.data_generator = SyntheticDataGenerator()
        self.validation_framework = ComprehensiveValidationFramework()

        # Test state
        self.current_test_id = None
        self.cycle_results = deque(maxlen=10000)
        self.performance_baseline = None
        self.memory_baseline = None

        # Monitoring
        self.process = psutil.Process()
        self.memory_samples = deque(maxlen=1000)
        self.performance_samples = deque(maxlen=1000)

        # Failure simulation
        self.failure_simulators = {
            FailureType.MEMORY_PRESSURE: self._simulate_memory_pressure,
            FailureType.NETWORK_TIMEOUT: self._simulate_network_timeout,
            FailureType.DATA_CORRUPTION: self._simulate_data_corruption,
            FailureType.COMPONENT_CRASH: self._simulate_component_crash,
            FailureType.EXTERNAL_API_FAILURE: self._simulate_api_failure,
            FailureType.CONCURRENT_OVERLOAD: self._simulate_concurrent_overload,
        }

        # Test statistics
        self.test_stats = {
            "total_cycles": 0,
            "successful_cycles": 0,
            "failed_cycles": 0,
            "component_failures": defaultdict(int),
            "error_types": defaultdict(int),
        }

        logger.info(
            f"Brute Force Cycle Tester initialized for {self.config.intensity.value} testing"
        )

    async def run_brute_force_test(self, test_id: str = None) -> CycleTestReport:
        """
        Run comprehensive brute force cycle test

        Main entry point for stress testing.
        """
        try:
            self.current_test_id = test_id or f"brute_force_{int(time.time())}"

            logger.info(f"Starting brute force cycle test: {self.current_test_id}")

            # Initialize monitoring
            if self.config.enable_memory_tracking:
                tracemalloc.start()
                self.memory_baseline = self._get_memory_usage()

            # Establish performance baseline
            self.performance_baseline = await self._establish_performance_baseline()

            # Run test cycles
            await self._execute_test_cycles()

            # Generate comprehensive report
            report = await self._generate_test_report()

            # Cleanup
            if self.config.enable_memory_tracking:
                tracemalloc.stop()

            logger.info(
                f"Brute force cycle test completed: {report.success_rate:.2%} success rate"
            )

            return report

        except Exception as e:
            logger.error(f"Brute force test failed: {e}")
            return self._create_error_report(test_id or "unknown", str(e))

    async def _execute_test_cycles(self):
        """Execute all test cycles based on intensity"""
        try:
            # Determine number of cycles based on intensity
            cycle_counts = {
                TestIntensity.LIGHT: 1000,
                TestIntensity.MODERATE: 10000,
                TestIntensity.HEAVY: 100000,
                TestIntensity.EXTREME: 1000000,
            }

            total_cycles = cycle_counts[self.config.intensity]

            logger.info(f"Executing {total_cycles:,} test cycles")

            # Run cycles in batches for memory efficiency
            batch_size = 1000
            for batch_start in range(0, total_cycles, batch_size):
                batch_end = min(batch_start + batch_size, total_cycles)
                batch_cycles = batch_end - batch_start

                # Execute batch
                await self._execute_cycle_batch(batch_start, batch_end)

                # Periodic cleanup and monitoring
                if batch_start % 5000 == 0:
                    await self._periodic_cleanup()
                    await self._check_performance_regression()

                # Progress logging
                if batch_start % 10000 == 0:
                    progress = batch_end / total_cycles
                    logger.info(
                        f"Progress: {progress:.1%} ({batch_end:,}/{total_cycles:,})"
                    )

        except Exception as e:
            logger.error(f"Cycle execution failed: {e}")
            raise

    async def _execute_cycle_batch(self, start_cycle: int, end_cycle: int):
        """Execute a batch of test cycles"""
        try:
            # Create tasks for concurrent execution
            tasks = []
            for cycle_id in range(start_cycle, end_cycle):
                task = self._execute_single_cycle(cycle_id)
                tasks.append(task)

            # Execute with concurrency limit
            semaphore = asyncio.Semaphore(self.config.max_concurrent_cycles)

            async def bounded_execute(task):
                async with semaphore:
                    return await task

            bounded_tasks = [bounded_execute(task) for task in tasks]
            results = await asyncio.gather(*bounded_tasks, return_exceptions=True)

            # Process results
            for result in results:
                if isinstance(result, Exception):
                    logger.warning(f"Cycle failed with exception: {result}")
                    self.test_stats["failed_cycles"] += 1
                else:
                    self.cycle_results.append(result)
                    if result.success:
                        self.test_stats["successful_cycles"] += 1
                    else:
                        self.test_stats["failed_cycles"] += 1

                    self.test_stats["total_cycles"] += 1

        except Exception as e:
            logger.error(f"Batch execution failed: {e}")
            raise

    async def _execute_single_cycle(self, cycle_id: int) -> CycleResult:
        """Execute a single test cycle"""
        start_time = time.time()

        try:
            # Randomly select market regime
            regime = random.choice(list(MarketRegime))
            self.data_generator.set_regime(regime)

            # Generate test data
            symbol = f"SYMBOL_{cycle_id % 100}"  # Rotate through 100 symbols
            market_data = self.data_generator.generate_market_data(symbol)

            # Inject failures if enabled
            if (
                self.config.enable_failure_simulation
                and random.random() < self.config.failure_injection_rate
            ):
                failure_type = random.choice(list(FailureType))
                await self._inject_failure(failure_type, market_data)

            # Process through orchestrator
            result = await self.orchestrator.analyze_symbol(
                symbol,
                market_data.get("market_data", {}),
                market_data.get("orderbook"),
                market_data.get("trades", []),
                market_data.get("l3_events", []),
            )

            # Monitor memory usage
            memory_usage = (
                self._get_memory_usage() if self.config.enable_memory_tracking else 0
            )

            # Calculate processing time
            processing_time = time.time() - start_time

            # Check for timeout
            if processing_time > self.config.cycle_timeout:
                raise TimeoutError(
                    f"Cycle {cycle_id} exceeded timeout: {processing_time:.3f}s"
                )

            # Create cycle result
            cycle_result = CycleResult(
                cycle_id=cycle_id,
                timestamp=datetime.now(),
                success=True,
                processing_time=processing_time,
                memory_usage_mb=memory_usage,
                signal_generated=result.signal != "HOLD",
                signal_confidence=result.confidence,
                performance_metrics=result.performance_metrics,
                component_failures=[],
            )

            # Update monitoring samples
            self.performance_samples.append(processing_time)
            if memory_usage > 0:
                self.memory_samples.append(memory_usage)

            return cycle_result

        except Exception as e:
            processing_time = time.time() - start_time
            memory_usage = (
                self._get_memory_usage() if self.config.enable_memory_tracking else 0
            )

            # Track error types
            error_type = type(e).__name__
            self.test_stats["error_types"][error_type] += 1

            return CycleResult(
                cycle_id=cycle_id,
                timestamp=datetime.now(),
                success=False,
                processing_time=processing_time,
                memory_usage_mb=memory_usage,
                error_message=str(e),
                component_failures=self._identify_failed_components(e),
            )

    async def _inject_failure(
        self, failure_type: FailureType, market_data: Dict[str, Any]
    ):
        """Inject simulated failure into test cycle"""
        try:
            simulator = self.failure_simulators.get(failure_type)
            if simulator:
                await simulator(market_data)
        except Exception as e:
            logger.warning(f"Failure injection failed: {e}")

    async def _simulate_memory_pressure(self, market_data: Dict[str, Any]):
        """Simulate memory pressure conditions"""
        # Allocate large temporary objects
        large_arrays = []
        for _ in range(10):
            large_arrays.append(np.random.random((1000, 1000)))

        # Force garbage collection after delay
        await asyncio.sleep(0.1)
        del large_arrays
        gc.collect()

    async def _simulate_network_timeout(self, market_data: Dict[str, Any]):
        """Simulate network timeout"""
        # Add delay to simulate timeout
        await asyncio.sleep(self.config.cycle_timeout * 1.1)

        # Corrupt some data
        if "orderbook" in market_data:
            market_data["orderbook"]["bids"] = []

    async def _simulate_data_corruption(self, market_data: Dict[str, Any]):
        """Simulate data corruption"""
        # Inject invalid values
        if "orderbook" in market_data:
            market_data["orderbook"]["bids"].append((-1000.0, -100.0))
            market_data["orderbook"]["asks"].append((0.0, float("inf")))

        if "market_data" in market_data:
            market_data["market_data"]["volatility"] = -1.0

    async def _simulate_component_crash(self, market_data: Dict[str, Any]):
        """Simulate component crash"""
        # Temporarily disable a component
        original_config = self.orchestrator.config
        self.orchestrator.config.enable_l3_processing = False

        # Restore after delay
        await asyncio.sleep(0.05)
        self.orchestrator.config = original_config

    async def _simulate_api_failure(self, market_data: Dict[str, Any]):
        """Simulate external API failure"""
        # Remove critical data
        if "trades" in market_data:
            market_data["trades"] = []

        if "l3_events" in market_data:
            market_data["l3_events"] = []

    async def _simulate_concurrent_overload(self, market_data: Dict[str, Any]):
        """Simulate concurrent processing overload"""
        # Create many concurrent tasks
        tasks = []
        for _ in range(50):
            task = asyncio.create_task(asyncio.sleep(0.1))
            tasks.append(task)

        # Wait for all to complete
        await asyncio.gather(*tasks)

    def _identify_failed_components(self, error: Exception) -> List[str]:
        """Identify which components failed based on error message"""
        error_str = str(error).lower()
        failed_components = []

        if "l3" in error_str:
            failed_components.append("l3_processor")
        if "l2" in error_str or "impact" in error_str:
            failed_components.append("l2_impact")
        if "bias" in error_str or "directional" in error_str:
            failed_components.append("bias_generator")
        if "executor" in error_str or "execution" in error_str:
            failed_components.append("signal_executor")
        if "research" in error_str or "scorer" in error_str:
            failed_components.append("research_scorer")
        if "vectorized" in error_str or "analyzer" in error_str:
            failed_components.append("vectorized_analyzer")

        return failed_components

    async def _establish_performance_baseline(self) -> Dict[str, float]:
        """Establish performance baseline with warmup cycles"""
        try:
            logger.info("Establishing performance baseline...")

            # Run warmup cycles
            warmup_cycles = 100
            warmup_times = []

            for i in range(warmup_cycles):
                start_time = time.time()

                # Simple test case
                market_data = self.data_generator.generate_market_data("BASELINE")
                result = await self.orchestrator.analyze_symbol(
                    "BASELINE",
                    market_data.get("market_data", {}),
                    market_data.get("orderbook"),
                    market_data.get("trades", []),
                    market_data.get("l3_events", []),
                )

                processing_time = time.time() - start_time
                warmup_times.append(processing_time)

            baseline = {
                "avg_time": np.mean(warmup_times),
                "p95_time": np.percentile(warmup_times, 95),
                "max_time": np.max(warmup_times),
                "min_time": np.min(warmup_times),
                "std_time": np.std(warmup_times),
            }

            logger.info(
                f"Performance baseline established: avg={baseline['avg_time']:.3f}s"
            )

            return baseline

        except Exception as e:
            logger.error(f"Baseline establishment failed: {e}")
            return {
                "avg_time": 0.1,
                "p95_time": 0.2,
                "max_time": 0.5,
                "min_time": 0.01,
                "std_time": 0.05,
            }

    async def _check_performance_regression(self):
        """Check for performance regression during test"""
        try:
            if not self.performance_samples or len(self.performance_samples) < 100:
                return

            recent_samples = list(self.performance_samples)[-100:]
            avg_recent = np.mean(recent_samples)

            if self.performance_baseline:
                baseline_avg = self.performance_baseline["avg_time"]
                degradation = (avg_recent - baseline_avg) / baseline_avg

                if degradation > self.config.performance_degradation_threshold:
                    logger.warning(
                        f"Performance regression detected: {degradation:.1%} degradation"
                    )
                    self.test_stats["performance_regression"] = True

        except Exception as e:
            logger.warning(f"Performance regression check failed: {e}")

    async def _periodic_cleanup(self):
        """Perform periodic cleanup during long tests"""
        try:
            # Force garbage collection
            gc.collect()

            # Clear caches if memory is high
            if (
                self.memory_samples
                and self.memory_samples[-1] > self.config.memory_limit_mb * 0.8
            ):
                self.orchestrator.clear_caches()
                logger.info("Performed cache cleanup due to memory pressure")

        except Exception as e:
            logger.warning(f"Periodic cleanup failed: {e}")

    def _get_memory_usage(self) -> float:
        """Get current memory usage in MB"""
        try:
            memory_info = self.process.memory_info()
            return memory_info.rss / 1024 / 1024
        except Exception:
            return 0.0

    async def _generate_test_report(self) -> CycleTestReport:
        """Generate comprehensive test report"""
        try:
            end_time = datetime.now()

            # Calculate statistics
            successful_cycles = self.test_stats["successful_cycles"]
            total_cycles = self.test_stats["total_cycles"]
            success_rate = successful_cycles / total_cycles if total_cycles > 0 else 0

            # Performance metrics
            processing_times = [
                r.processing_time for r in self.cycle_results if r.success
            ]
            avg_processing_time = np.mean(processing_times) if processing_times else 0
            max_processing_time = np.max(processing_times) if processing_times else 0
            min_processing_time = np.min(processing_times) if processing_times else 0

            # Memory analysis
            memory_leak_detected = False
            if self.memory_samples and len(self.memory_samples) > 100:
                early_memory = np.mean(list(self.memory_samples)[:50])
                late_memory = np.mean(list(self.memory_samples)[-50:])
                memory_growth = late_memory - early_memory
                memory_leak_detected = memory_growth > 100  # 100MB growth threshold

            # Performance regression
            performance_regression_detected = self.test_stats.get(
                "performance_regression", False
            )

            # Performance trend
            if len(processing_times) > 100:
                # Simple linear trend
                x = np.arange(len(processing_times))
                trend = np.polyfit(x, processing_times, 1)[0]
                performance_trend = [
                    trend * i for i in range(min(100, len(processing_times)))
                ]
            else:
                performance_trend = []

            # Recommendations
            recommendations = self._generate_recommendations()

            report = CycleTestReport(
                test_id=self.current_test_id,
                start_time=end_time
                - timedelta(seconds=sum(r.processing_time for r in self.cycle_results)),
                end_time=end_time,
                total_cycles=total_cycles,
                successful_cycles=successful_cycles,
                failed_cycles=self.test_stats["failed_cycles"],
                success_rate=success_rate,
                avg_processing_time=avg_processing_time,
                max_processing_time=max_processing_time,
                min_processing_time=min_processing_time,
                memory_leak_detected=memory_leak_detected,
                performance_regression_detected=performance_regression_detected,
                failure_analysis=dict(self.test_stats["error_types"]),
                performance_trend=performance_trend,
                recommendations=recommendations,
            )

            return report

        except Exception as e:
            logger.error(f"Report generation failed: {e}")
            return self._create_error_report(self.current_test_id or "unknown", str(e))

    def _generate_recommendations(self) -> List[str]:
        """Generate recommendations based on test results"""
        recommendations = []

        # Success rate recommendations
        success_rate = (
            self.test_stats["successful_cycles"] / self.test_stats["total_cycles"]
        )
        if success_rate < 0.95:
            recommendations.append(
                "Success rate below 95% - investigate component failures"
            )

        # Performance recommendations
        if self.test_stats.get("performance_regression", False):
            recommendations.append(
                "Performance regression detected - optimize critical paths"
            )

        # Memory recommendations
        if (
            self.memory_samples
            and max(self.memory_samples) > self.config.memory_limit_mb * 0.9
        ):
            recommendations.append(
                "High memory usage - implement better caching strategies"
            )

        # Error type recommendations
        common_errors = sorted(
            self.test_stats["error_types"].items(), key=lambda x: x[1], reverse=True
        )[:3]
        if common_errors:
            recommendations.append(
                f"Most common errors: {', '.join(e[0] for e in common_errors)}"
            )

        # Component failure recommendations
        if self.test_stats["component_failures"]:
            worst_component = max(
                self.test_stats["component_failures"].items(), key=lambda x: x[1]
            )
            recommendations.append(
                f"Component {worst_component[0]} failed {worst_component[1]} times - review implementation"
            )

        return recommendations

    def _create_error_report(self, test_id: str, error_message: str) -> CycleTestReport:
        """Create error report for failed tests"""
        return CycleTestReport(
            test_id=test_id,
            start_time=datetime.now(),
            end_time=datetime.now(),
            total_cycles=0,
            successful_cycles=0,
            failed_cycles=0,
            success_rate=0.0,
            avg_processing_time=0.0,
            max_processing_time=0.0,
            min_processing_time=0.0,
            memory_leak_detected=False,
            performance_regression_detected=False,
            failure_analysis={"test_error": 1},
            performance_trend=[],
            recommendations=[f"Test failed with error: {error_message}"],
        )

    def get_test_status(self) -> Dict[str, Any]:
        """Get current test status"""
        return {
            "test_id": self.current_test_id,
            "intensity": self.config.intensity.value,
            "total_cycles": self.test_stats["total_cycles"],
            "successful_cycles": self.test_stats["successful_cycles"],
            "failed_cycles": self.test_stats["failed_cycles"],
            "success_rate": self.test_stats["successful_cycles"]
            / max(1, self.test_stats["total_cycles"]),
            "current_memory_mb": self._get_memory_usage(),
            "error_types": dict(self.test_stats["error_types"]),
            "component_failures": dict(self.test_stats["component_failures"]),
        }
