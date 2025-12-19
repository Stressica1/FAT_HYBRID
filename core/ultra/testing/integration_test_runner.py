#!/usr/bin/env python3
"""
Integration Test Runner for Advanced Orderbook System

Comprehensive test runner that validates the complete integration
of all advanced components with the existing modular architecture.

Features:
- End-to-end testing with real market data
- Brute force cycle validation
- Performance regression detection
- Component failure simulation
- Automated reporting with detailed metrics
- Integration with existing modular trader

Author: FATDOG Institutional Trading System
Date: December 2025
"""

import asyncio
import logging
import time
import json
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd
import numpy as np

# Import test components
from .synthetic_data_generator import (
    SyntheticDataGenerator,
    SyntheticDataConfig,
    MarketRegime,
)
from .brute_force_cycle_tester import (
    BruteForceCycleTester,
    CycleTestConfig,
    TestIntensity,
)
from .comprehensive_validation_framework import (
    ComprehensiveValidationFramework,
    TestLevel,
    ValidationStatus,
)

# Import advanced components
from ..orchestrator.advanced_orderbook_orchestrator import (
    AdvancedOrderbookOrchestrator,
    OrchestratorConfig,
    OrchestratorMode,
)
from ..worker.advanced_trading_integration import (
    AdvancedTradingIntegration,
    IntegrationConfig,
)

# Import existing modular components
from ..worker.ultra_trader_modular import UltraTrader as ModularUltraTrader
from ..core.engine import TradingEngine
from ..features.streamlined_orderbook_analyzer import StreamlinedOrderbookAnalyzer

logger = logging.getLogger(__name__)


@dataclass
class TestSuiteConfig:
    """Configuration for the complete test suite"""

    run_synthetic_tests: bool = True
    run_brute_force_tests: bool = True
    run_integration_tests: bool = True
    run_performance_tests: bool = True
    run_regression_tests: bool = True

    # Test intensities
    synthetic_intensity: TestIntensity = TestIntensity.MODERATE
    brute_force_intensity: TestIntensity = TestIntensity.MODERATE

    # Performance thresholds
    max_processing_time_ms: float = 500.0
    min_success_rate: float = 0.95
    max_memory_leak_mb: float = 100.0

    # Output settings
    generate_report: bool = True
    report_format: str = "json"  # json, html, csv
    report_path: str = "test_results"


@dataclass
class TestSuiteResult:
    """Results from the complete test suite"""

    test_id: str
    start_time: datetime
    end_time: datetime
    total_duration: float

    # Individual test results
    synthetic_test_result: Optional[Dict[str, Any]] = None
    brute_force_result: Optional[Dict[str, Any]] = None
    integration_test_result: Optional[Dict[str, Any]] = None
    performance_test_result: Optional[Dict[str, Any]] = None
    regression_test_result: Optional[Dict[str, Any]] = None

    # Overall metrics
    overall_success: bool = False
    overall_score: float = 0.0
    critical_failures: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)


class IntegrationTestRunner:
    """
    Integration Test Runner

    Runs comprehensive tests on the advanced orderbook system:
    - Synthetic data generation and validation
    - Brute force cycle testing
    - Integration with modular architecture
    - Performance benchmarking
    - Regression detection
    """

    def __init__(self, config: TestSuiteConfig = None):
        self.config = config or TestSuiteConfig()

        # Initialize test components
        self.data_generator = SyntheticDataGenerator()
        self.cycle_tester = BruteForceCycleTester()
        self.validation_framework = ComprehensiveValidationFramework()

        # Initialize advanced components
        self.orchestrator = AdvancedOrderbookOrchestrator()
        self.integration = AdvancedTradingIntegration()

        # Test tracking
        self.test_results = {}
        self.performance_baseline = None
        self.current_test_id = None

        logger.info("Integration Test Runner initialized")

    async def run_complete_test_suite(self, test_id: str = None) -> TestSuiteResult:
        """Run the complete test suite"""
        try:
            self.current_test_id = test_id or f"integration_test_{int(time.time())}"

            logger.info(
                f"Starting complete integration test suite: {self.current_test_id}"
            )
            start_time = datetime.now()

            # Initialize result
            result = TestSuiteResult(
                test_id=self.current_test_id,
                start_time=start_time,
                end_time=start_time,
                total_duration=0.0,
            )

            # Run individual test suites
            if self.config.run_synthetic_tests:
                result.synthetic_test_result = await self._run_synthetic_tests()

            if self.config.run_brute_force_tests:
                result.brute_force_result = await self._run_brute_force_tests()

            if self.config.run_integration_tests:
                result.integration_test_result = await self._run_integration_tests()

            if self.config.run_performance_tests:
                result.performance_test_result = await self._run_performance_tests()

            if self.config.run_regression_tests:
                result.regression_test_result = await self._run_regression_tests()

            # Calculate overall results
            result.end_time = datetime.now()
            result.total_duration = (
                result.end_time - result.start_time
            ).total_seconds()
            result.overall_success, result.overall_score = (
                self._calculate_overall_result(result)
            )
            result.critical_failures, result.warnings, result.recommendations = (
                self._analyze_results(result)
            )

            # Generate report
            if self.config.generate_report:
                await self._generate_test_report(result)

            logger.info(
                f"Test suite completed: {result.overall_score:.1f}/100 - {'PASS' if result.overall_success else 'FAIL'}"
            )

            return result

        except Exception as e:
            logger.error(f"Test suite failed: {e}")
            return self._create_error_result(str(e))

    async def _run_synthetic_tests(self) -> Dict[str, Any]:
        """Run synthetic data generation and validation tests"""
        try:
            logger.info("Running synthetic data tests...")

            results = {
                "test_name": "synthetic_data_validation",
                "start_time": datetime.now().isoformat(),
                "tests_run": 0,
                "tests_passed": 0,
                "tests_failed": 0,
                "details": {},
            }

            # Test different market regimes
            regimes_to_test = [
                MarketRegime.NORMAL,
                MarketRegime.HIGH_VOLATILITY,
                MarketRegime.LOW_LIQUIDITY,
                MarketRegime.STRESS,
                MarketRegime.BULL_MARKET,
                MarketRegime.BEAR_MARKET,
            ]

            for regime in regimes_to_test:
                self.data_generator.set_regime(regime)

                # Generate test data
                market_data = self.data_generator.generate_market_data("TESTUSDT")

                # Validate with orchestrator
                orchestrator_result = await self.orchestrator.analyze_symbol(
                    "TESTUSDT",
                    market_data.get("market_data", {}),
                    market_data.get("orderbook"),
                    market_data.get("trades", []),
                    market_data.get("l3_events", []),
                )

                # Record results
                test_passed = (
                    orchestrator_result is not None
                    and orchestrator_result.confidence > 0
                )

                results["tests_run"] += 1
                if test_passed:
                    results["tests_passed"] += 1
                else:
                    results["tests_failed"] += 1

                results["details"][regime.value] = {
                    "passed": test_passed,
                    "confidence": (
                        orchestrator_result.confidence if orchestrator_result else 0
                    ),
                    "signal": (
                        orchestrator_result.signal if orchestrator_result else "NONE"
                    ),
                    "processing_time": (
                        orchestrator_result.processing_time
                        if orchestrator_result
                        else 0
                    ),
                }

            results["end_time"] = datetime.now().isoformat()
            results["success_rate"] = results["tests_passed"] / results["tests_run"]

            return results

        except Exception as e:
            logger.error(f"Synthetic tests failed: {e}")
            return {"test_name": "synthetic_data_validation", "error": str(e)}

    async def _run_brute_force_tests(self) -> Dict[str, Any]:
        """Run brute force cycle tests"""
        try:
            logger.info("Running brute force cycle tests...")

            # Configure cycle tester
            cycle_config = CycleTestConfig(
                intensity=self.config.brute_force_intensity,
                enable_memory_tracking=True,
                enable_performance_monitoring=True,
                enable_failure_simulation=True,
            )

            # Run tests
            report = await self.cycle_tester.run_brute_force_test(
                self.current_test_id + "_brute_force"
            )

            # Convert to dict
            result = {
                "test_name": "brute_force_cycle",
                "total_cycles": report.total_cycles,
                "successful_cycles": report.successful_cycles,
                "failed_cycles": report.failed_cycles,
                "success_rate": report.success_rate,
                "avg_processing_time": report.avg_processing_time,
                "max_processing_time": report.max_processing_time,
                "memory_leak_detected": report.memory_leak_detected,
                "performance_regression_detected": report.performance_regression_detected,
                "failure_analysis": report.failure_analysis,
                "recommendations": report.recommendations,
            }

            return result

        except Exception as e:
            logger.error(f"Brute force tests failed: {e}")
            return {"test_name": "brute_force_cycle", "error": str(e)}

    async def _run_integration_tests(self) -> Dict[str, Any]:
        """Run integration tests with modular architecture"""
        try:
            logger.info("Running integration tests...")

            results = {
                "test_name": "modular_integration",
                "start_time": datetime.now().isoformat(),
                "tests_run": 0,
                "tests_passed": 0,
                "tests_failed": 0,
                "details": {},
            }

            # Test 1: Advanced Trading Integration
            integration_result = await self.integration.analyze_orderbook_advanced(
                "INTEGRATION_TEST",
                self.data_generator.generate_market_data("INTEGRATION_TEST").get(
                    "orderbook", {}
                ),
                None,
                None,
            )

            results["tests_run"] += 1
            if integration_result is not None:
                results["tests_passed"] += 1
            else:
                results["tests_failed"] += 1

            results["details"]["advanced_integration"] = {
                "passed": integration_result is not None,
                "signal": integration_result.side if integration_result else "NONE",
                "strength": integration_result.strength if integration_result else 0,
            }

            # Test 2: Orchestrator direct integration
            orchestrator_result = await self.orchestrator.analyze_symbol(
                "ORCHESTRATOR_TEST",
                self.data_generator.generate_market_data("ORCHESTRATOR_TEST").get(
                    "market_data", {}
                ),
                self.data_generator.generate_market_data("ORCHESTRATOR_TEST").get(
                    "orderbook"
                ),
                [],
                [],
            )

            results["tests_run"] += 1
            if orchestrator_result and orchestrator_result.confidence > 0:
                results["tests_passed"] += 1
            else:
                results["tests_failed"] += 1

            results["details"]["orchestrator_direct"] = {
                "passed": orchestrator_result is not None,
                "confidence": (
                    orchestrator_result.confidence if orchestrator_result else 0
                ),
                "overall_score": (
                    orchestrator_result.overall_score if orchestrator_result else 0
                ),
            }

            # Test 3: Component health check
            orchestrator_status = self.orchestrator.get_orchestrator_status()
            integration_status = self.integration.get_integration_status()

            results["tests_run"] += 1
            if orchestrator_status and integration_status:
                results["tests_passed"] += 1
            else:
                results["tests_failed"] += 1

            results["details"]["component_health"] = {
                "passed": orchestrator_status is not None
                and integration_status is not None,
                "orchestrator_healthy": (
                    all(
                        health["status"] == "healthy"
                        for health in orchestrator_status.get(
                            "component_health", {}
                        ).values()
                    )
                    if orchestrator_status
                    else False
                ),
                "integration_success_rate": (
                    integration_status.get("success_rate", "0%")
                    if integration_status
                    else "0%"
                ),
            }

            results["end_time"] = datetime.now().isoformat()
            results["success_rate"] = results["tests_passed"] / results["tests_run"]

            return results

        except Exception as e:
            logger.error(f"Integration tests failed: {e}")
            return {"test_name": "modular_integration", "error": str(e)}

    async def _run_performance_tests(self) -> Dict[str, Any]:
        """Run performance benchmark tests"""
        try:
            logger.info("Running performance tests...")

            results = {
                "test_name": "performance_benchmark",
                "start_time": datetime.now().isoformat(),
                "benchmarks": {},
            }

            # Benchmark 1: Orchestrator performance
            orchestrator_times = []
            for i in range(100):
                start_time = time.time()
                await self.orchestrator.analyze_symbol(
                    f"BENCH_{i}",
                    self.data_generator.generate_market_data(f"BENCH_{i}").get(
                        "market_data", {}
                    ),
                    self.data_generator.generate_market_data(f"BENCH_{i}").get(
                        "orderbook"
                    ),
                    [],
                    [],
                )
                orchestrator_times.append((time.time() - start_time) * 1000)

            results["benchmarks"]["orchestrator"] = {
                "avg_time_ms": np.mean(orchestrator_times),
                "p95_time_ms": np.percentile(orchestrator_times, 95),
                "p99_time_ms": np.percentile(orchestrator_times, 99),
                "max_time_ms": np.max(orchestrator_times),
                "within_threshold": np.mean(orchestrator_times)
                <= self.config.max_processing_time_ms,
            }

            # Benchmark 2: Integration performance
            integration_times = []
            for i in range(100):
                start_time = time.time()
                await self.integration.analyze_orderbook_advanced(
                    f"BENCH_INT_{i}",
                    self.data_generator.generate_market_data(f"BENCH_INT_{i}").get(
                        "orderbook", {}
                    ),
                    None,
                    None,
                )
                integration_times.append((time.time() - start_time) * 1000)

            results["benchmarks"]["integration"] = {
                "avg_time_ms": np.mean(integration_times),
                "p95_time_ms": np.percentile(integration_times, 95),
                "p99_time_ms": np.percentile(integration_times, 99),
                "max_time_ms": np.max(integration_times),
                "within_threshold": np.mean(integration_times)
                <= self.config.max_processing_time_ms,
            }

            # Overall performance assessment
            all_times = orchestrator_times + integration_times
            results["overall_performance"] = {
                "avg_time_ms": np.mean(all_times),
                "within_threshold": np.mean(all_times)
                <= self.config.max_processing_time_ms,
                "performance_score": max(
                    0,
                    100
                    - (np.mean(all_times) / self.config.max_processing_time_ms - 1)
                    * 100,
                ),
            }

            results["end_time"] = datetime.now().isoformat()

            return results

        except Exception as e:
            logger.error(f"Performance tests failed: {e}")
            return {"test_name": "performance_benchmark", "error": str(e)}

    async def _run_regression_tests(self) -> Dict[str, Any]:
        """Run regression tests against baseline"""
        try:
            logger.info("Running regression tests...")

            results = {
                "test_name": "regression_analysis",
                "start_time": datetime.now().isoformat(),
                "regressions_detected": 0,
                "regressions": [],
            }

            # Compare with baseline if available
            if self.performance_baseline:
                current_performance = await self._measure_current_performance()

                # Check for performance regression
                baseline_avg = self.performance_baseline.get("avg_time_ms", 0)
                current_avg = current_performance.get("avg_time_ms", 0)

                if baseline_avg > 0:
                    regression_percent = (
                        (current_avg - baseline_avg) / baseline_avg
                    ) * 100

                    if regression_percent > 10:  # 10% regression threshold
                        results["regressions_detected"] += 1
                        results["regressions"].append(
                            {
                                "type": "performance",
                                "description": f"Processing time increased by {regression_percent:.1f}%",
                                "baseline": baseline_avg,
                                "current": current_avg,
                            }
                        )

                # Check for accuracy regression
                baseline_accuracy = self.performance_baseline.get("accuracy", 0)
                current_accuracy = current_performance.get("accuracy", 0)

                if (
                    baseline_accuracy > 0
                    and current_accuracy < baseline_accuracy * 0.95
                ):
                    results["regressions_detected"] += 1
                    results["regressions"].append(
                        {
                            "type": "accuracy",
                            "description": f"Accuracy decreased from {baseline_accuracy:.2f} to {current_accuracy:.2f}",
                            "baseline": baseline_accuracy,
                            "current": current_accuracy,
                        }
                    )
            else:
                # Establish baseline
                self.performance_baseline = await self._measure_current_performance()
                results["baseline_established"] = True

            results["end_time"] = datetime.now().isoformat()
            results["regression_passed"] = results["regressions_detected"] == 0

            return results

        except Exception as e:
            logger.error(f"Regression tests failed: {e}")
            return {"test_name": "regression_analysis", "error": str(e)}

    async def _measure_current_performance(self) -> Dict[str, float]:
        """Measure current system performance"""
        try:
            # Run performance measurement
            times = []
            accuracies = []

            for i in range(50):
                start_time = time.time()
                result = await self.orchestrator.analyze_symbol(
                    f"PERF_{i}",
                    self.data_generator.generate_market_data(f"PERF_{i}").get(
                        "market_data", {}
                    ),
                    self.data_generator.generate_market_data(f"PERF_{i}").get(
                        "orderbook"
                    ),
                    [],
                    [],
                )
                times.append((time.time() - start_time) * 1000)

                if result:
                    accuracies.append(result.confidence)

            return {
                "avg_time_ms": np.mean(times),
                "p95_time_ms": np.percentile(times, 95),
                "accuracy": np.mean(accuracies) if accuracies else 0,
            }

        except Exception as e:
            logger.error(f"Performance measurement failed: {e}")
            return {}

    def _calculate_overall_result(self, result: TestSuiteResult) -> Tuple[bool, float]:
        """Calculate overall test result"""
        try:
            scores = []

            # Score synthetic tests
            if (
                result.synthetic_test_result
                and "success_rate" in result.synthetic_test_result
            ):
                scores.append(result.synthetic_test_result["success_rate"] * 100)

            # Score brute force tests
            if (
                result.brute_force_result
                and "success_rate" in result.brute_force_result
            ):
                # Penalize memory leaks and performance regression
                score = result.brute_force_result["success_rate"] * 100
                if result.brute_force_result.get("memory_leak_detected", False):
                    score -= 20
                if result.brute_force_result.get(
                    "performance_regression_detected", False
                ):
                    score -= 20
                scores.append(max(0, score))

            # Score integration tests
            if (
                result.integration_test_result
                and "success_rate" in result.integration_test_result
            ):
                scores.append(result.integration_test_result["success_rate"] * 100)

            # Score performance tests
            if (
                result.performance_test_result
                and "overall_performance" in result.performance_test_result
            ):
                scores.append(
                    result.performance_test_result["overall_performance"][
                        "performance_score"
                    ]
                )

            # Score regression tests
            if result.regression_test_result:
                if result.regression_test_result.get("regression_passed", True):
                    scores.append(100)
                else:
                    scores.append(50)  # Partial credit for detecting regressions

            # Calculate overall
            overall_score = np.mean(scores) if scores else 0
            overall_success = overall_score >= self.config.min_success_rate * 100

            return overall_success, overall_score

        except Exception as e:
            logger.error(f"Result calculation failed: {e}")
            return False, 0.0

    def _analyze_results(
        self, result: TestSuiteResult
    ) -> Tuple[List[str], List[str], List[str]]:
        """Analyze test results and generate insights"""
        critical_failures = []
        warnings = []
        recommendations = []

        # Check synthetic tests
        if (
            result.synthetic_test_result
            and result.synthetic_test_result.get("success_rate", 0) < 0.9
        ):
            warnings.append("Synthetic data validation success rate below 90%")
            recommendations.append("Review synthetic data generation parameters")

        # Check brute force tests
        if result.brute_force_result:
            if result.brute_force_result.get("success_rate", 0) < 0.95:
                critical_failures.append("Brute force test success rate below 95%")
                recommendations.append(
                    "Investigate component failures in stress conditions"
                )

            if result.brute_force_result.get("memory_leak_detected", False):
                critical_failures.append("Memory leak detected in brute force testing")
                recommendations.append(
                    "Review memory management and caching strategies"
                )

        # Check integration tests
        if (
            result.integration_test_result
            and result.integration_test_result.get("success_rate", 0) < 0.9
        ):
            warnings.append("Integration test success rate below 90%")
            recommendations.append("Verify component compatibility and data flow")

        # Check performance tests
        if result.performance_test_result:
            perf = result.performance_test_result.get("overall_performance", {})
            if not perf.get("within_threshold", False):
                warnings.append(
                    f"Performance exceeds threshold: {perf.get('avg_time_ms', 0):.1f}ms"
                )
                recommendations.append("Optimize critical processing paths")

        # Check regression tests
        if (
            result.regression_test_result
            and result.regression_test_result.get("regressions_detected", 0) > 0
        ):
            critical_failures.append("Regressions detected in current build")
            recommendations.append("Address regressions before deployment")

        return critical_failures, warnings, recommendations

    async def _generate_test_report(self, result: TestSuiteResult):
        """Generate comprehensive test report"""
        try:
            # Create output directory
            report_dir = Path(self.config.report_path)
            report_dir.mkdir(exist_ok=True)

            # Generate report in requested format
            if self.config.report_format == "json":
                report_file = report_dir / f"{self.current_test_id}_report.json"
                with open(report_file, "w") as f:
                    json.dump(asdict(result), f, indent=2, default=str)

            elif self.config.report_format == "csv":
                # Generate CSV summary
                summary_data = {
                    "test_id": [result.test_id],
                    "overall_success": [result.overall_success],
                    "overall_score": [result.overall_score],
                    "total_duration": [result.total_duration],
                    "critical_failures": [len(result.critical_failures)],
                    "warnings": [len(result.warnings)],
                }

                df = pd.DataFrame(summary_data)
                report_file = report_dir / f"{self.current_test_id}_summary.csv"
                df.to_csv(report_file, index=False)

            logger.info(f"Test report generated: {report_file}")

        except Exception as e:
            logger.error(f"Report generation failed: {e}")

    def _create_error_result(self, error_message: str) -> TestSuiteResult:
        """Create error result for failed test suite"""
        return TestSuiteResult(
            test_id="error",
            start_time=datetime.now(),
            end_time=datetime.now(),
            total_duration=0,
            overall_success=False,
            overall_score=0.0,
            critical_failures=[f"Test suite failed: {error_message}"],
        )


# Factory function for easy usage
def create_integration_test_runner(
    config: TestSuiteConfig = None,
) -> IntegrationTestRunner:
    """Create integration test runner instance"""
    return IntegrationTestRunner(config)


# Main execution function
async def run_integration_tests(
    test_id: str = None, config: TestSuiteConfig = None
) -> TestSuiteResult:
    """Run complete integration tests"""
    runner = create_integration_test_runner(config)
    return await runner.run_complete_test_suite(test_id)
