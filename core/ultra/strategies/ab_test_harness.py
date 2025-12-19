"""
A/B Test Harness for Signal Configurations
Compares performance between different signal weight configurations
"""

import asyncio
import time
import logging
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from pathlib import Path
import json
from datetime import datetime

from .config_loader import get_signal_config
from .unified_scoring_aggregator import UnifiedScoringAggregator

# Comprehensive scanner deleted - use unified L2 scanner
from .l2_scanner import L2Scanner as ComprehensiveL2Scanner

logger = logging.getLogger(__name__)


@dataclass
class TestResult:
    """Results from a single signal configuration test"""

    config_name: str
    total_signals: int = 0
    profitable_signals: int = 0
    losing_signals: int = 0
    win_rate: float = 0.0
    avg_score: float = 0.0
    avg_confidence: float = 0.0
    signal_quality_score: float = 0.0
    execution_time_ms: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    component_scores: Dict[str, float] = field(default_factory=dict)


@dataclass
class ComparisonResult:
    """Comparison between two configurations"""

    config_a: str
    config_b: str
    winner: str
    win_rate_diff: float
    quality_diff: float
    speed_diff: float
    recommendation: str


class SignalConfigABTester:
    """A/B test harness for signal configurations"""

    def __init__(self, test_data: Optional[List[Dict]] = None):
        self.test_data = test_data or []
        self.results: Dict[str, TestResult] = {}

    async def test_configuration(
        self, config_name: str, symbols: List[str], iterations: int = 10
    ) -> TestResult:
        """Test a single configuration"""
        logger.info(f"Testing configuration: {config_name}")

        # Load signal config
        signal_loader = get_signal_config()
        signal_loader.load_signal_config(config_name)

        # Initialize components with config
        aggregator = UnifiedScoringAggregator(signal_config_loader=signal_loader)
        scanner = ComprehensiveL2Scanner()

        # Track metrics
        total_signals = 0
        scores = []
        confidences = []
        component_totals = {}
        start_time = time.time()

        # Test iterations
        for i in range(iterations):
            for symbol in symbols:
                try:
                    # Simulate market data (in real use, this would be live data)
                    market_data = self._generate_test_market_data(symbol)
                    orderbook = self._generate_test_orderbook()

                    # Scan symbol
                    result = await scanner.scan_symbol(symbol, market_data, orderbook)

                    if result and hasattr(result, "final_score"):
                        total_signals += 1
                        scores.append(result.final_score)
                        confidences.append(result.confidence)

                        # Track component scores
                        for comp_name, comp_score in result.components.items():
                            if comp_name not in component_totals:
                                component_totals[comp_name] = []
                            component_totals[comp_name].append(comp_score.score)

                except Exception as e:
                    logger.error(f"Error testing {symbol}: {e}")
                    continue

        # Calculate metrics
        execution_time = (time.time() - start_time) * 1000  # Convert to ms

        result = TestResult(
            config_name=config_name,
            total_signals=total_signals,
            avg_score=sum(scores) / len(scores) if scores else 0,
            avg_confidence=sum(confidences) / len(confidences) if confidences else 0,
            execution_time_ms=execution_time / max(total_signals, 1),
            component_scores={
                comp: sum(values) / len(values)
                for comp, values in component_totals.items()
            },
        )

        # Calculate quality score (weighted combination)
        result.signal_quality_score = (
            result.avg_score * 0.4
            + result.avg_confidence * 0.3
            + min(100, result.execution_time_ms / 10) * 0.3  # Lower is better
        )

        self.results[config_name] = result
        logger.info(
            f"Completed test for {config_name}: Quality={result.signal_quality_score:.2f}"
        )

        return result

    async def compare_configurations(
        self, config_a: str, config_b: str, symbols: List[str], iterations: int = 10
    ) -> ComparisonResult:
        """Compare two configurations"""
        logger.info(f"Comparing {config_a} vs {config_b}")

        # Test both configurations
        result_a = await self.test_configuration(config_a, symbols, iterations)
        result_b = await self.test_configuration(config_b, symbols, iterations)

        # Determine winner based on quality score
        winner = (
            config_a
            if result_a.signal_quality_score > result_b.signal_quality_score
            else config_b
        )

        # Calculate differences
        win_rate_diff = result_a.win_rate - result_b.win_rate
        quality_diff = result_a.signal_quality_score - result_b.signal_quality_score
        speed_diff = (
            result_b.execution_time_ms - result_a.execution_time_ms
        )  # Positive means A is faster

        # Generate recommendation
        if abs(quality_diff) < 5:
            recommendation = f"Both configurations perform similarly. Consider using {config_a} for simplicity."
        elif quality_diff > 10:
            recommendation = f"{config_a} significantly outperforms {config_b}. Recommended for production."
        else:
            recommendation = f"{config_a} shows improvement over {config_b}. Consider further testing."

        return ComparisonResult(
            config_a=config_a,
            config_b=config_b,
            winner=winner,
            win_rate_diff=win_rate_diff,
            quality_diff=quality_diff,
            speed_diff=speed_diff,
            recommendation=recommendation,
        )

    def _generate_test_market_data(self, symbol: str) -> Dict:
        """Generate test market data"""
        import random

        base_price = 50000 if "BTC" in symbol else 3000 if "ETH" in symbol else 100

        return {
            "symbol": symbol,
            "price": base_price * (1 + random.uniform(-0.02, 0.02)),
            "volume_24h": random.uniform(1000000, 100000000),
            "change_24h": random.uniform(-0.05, 0.05),
            "recent_trades": [
                {
                    "side": random.choice(["buy", "sell"]),
                    "amount": random.uniform(0.1, 10),
                    "price": base_price * (1 + random.uniform(-0.001, 0.001)),
                    "timestamp": int(time.time() * 1000) - i * 1000,
                }
                for i in range(100)
            ],
        }

    def _generate_test_orderbook(self) -> Dict:
        """Generate test orderbook"""
        import random

        base_price = 50000

        bids = []
        asks = []

        for i in range(20):
            bid_price = base_price * (1 - (i + 1) * 0.0001)
            ask_price = base_price * (1 + (i + 1) * 0.0001)

            bids.append([bid_price, random.uniform(10, 1000)])
            asks.append([ask_price, random.uniform(10, 1000)])

        return {"bids": bids, "asks": asks}

    def save_results(self, filepath: str):
        """Save test results to file"""
        results_data = {
            "timestamp": datetime.now().isoformat(),
            "results": {
                name: {
                    "config_name": r.config_name,
                    "total_signals": r.total_signals,
                    "avg_score": r.avg_score,
                    "avg_confidence": r.avg_confidence,
                    "signal_quality_score": r.signal_quality_score,
                    "execution_time_ms": r.execution_time_ms,
                    "component_scores": r.component_scores,
                }
                for name, r in self.results.items()
            },
        }

        with open(filepath, "w") as f:
            json.dump(results_data, f, indent=2)

        logger.info(f"Results saved to {filepath}")


# Test runner
async def run_ab_test():
    """Run A/B test between default and professional configs"""
    tester = SignalConfigABTester()

    # Test symbols
    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "ADAUSDT", "DOTUSDT"]

    # Compare configurations
    comparison = await tester.compare_configurations(
        config_a="default", config_b="signals_500mbps", symbols=symbols, iterations=5
    )

    # Print results
    logger.info("\n" + "=" * 60)
    logger.info("A/B TEST RESULTS")
    logger.info("=" * 60)
    logger.info(f"Winner: {comparison.winner}")
    logger.info(f"Quality Difference: {comparison.quality_diff:.2f}")
    logger.info(f"Speed Difference: {comparison.speed_diff:.2f}ms")
    logger.info(f"\nRecommendation: {comparison.recommendation}")

    # Save results
    tester.save_results("config_test_results.json")

    return comparison


if __name__ == "__main__":
    asyncio.run(run_ab_test())
