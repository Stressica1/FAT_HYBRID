#!/usr/bin/env python3
"""
Signal Accuracy Tracker - Identify Most Profitable Signals
Logs predictions vs actual outcomes for performance analysis
"""

import json
import csv
import asyncio
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Callable, Deque
from collections import deque
import statistics
import logging

logger = logging.getLogger(__name__)


class SignalAccuracyTracker:
    """Track signal accuracy and profitability in real-time"""

    def __init__(self, symbol: str, data_dir: str = None):
        # Handle None symbol for dynamic selection
        if symbol is None:
            self.symbol = "UNKNOWN"
            self._pending_symbol_update = True
        else:
            self.symbol = symbol
            self._pending_symbol_update = False

        if data_dir is None:
            data_dir = os.path.join("data", "signal_analysis")
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # Initialize data structures
        self.pending_signals: Deque[Dict] = deque()  # Use deque for O(1) popleft()
        self.completed_signals: List[Dict] = []  # Keep as list - no popleft needed

        # File paths - only initialize if we have a real symbol
        if not self._pending_symbol_update:
            # Sanitize symbol name for file path
            safe_symbol = self.symbol.replace("/", "_").replace(":", "_")
            self.csv_file = self.data_dir / f"{safe_symbol}_signals.csv"
            self.json_file = self.data_dir / f"{safe_symbol}_summary.json"
            # Initialize CSV if it doesn't exist
            self._init_csv()
        else:
            self.csv_file = None
            self.json_file = None

    def update_symbol(self, new_symbol: str):
        """Update symbol after dynamic selection"""
        if self._pending_symbol_update and new_symbol is not None:
            self.symbol = new_symbol
            self._pending_symbol_update = False

            # Now initialize file paths
            safe_symbol = self.symbol.replace("/", "_").replace(":", "_")
            self.csv_file = self.data_dir / f"{safe_symbol}_signals.csv"
            self.json_file = self.data_dir / f"{safe_symbol}_summary.json"

            # Initialize CSV if it doesn't exist
            self._init_csv()

            logger.info(f"✅ SignalAccuracyTracker updated with symbol: {self.symbol}")

    def _init_csv(self):
        """Initialize CSV file with headers"""
        if not self.csv_file.exists():
            with open(self.csv_file, "w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(
                    [
                        "timestamp",
                        "signal_type",
                        "features_active",
                        "prediction",
                        "entry_price",
                        "confidence",
                        "outcome_1m",
                        "outcome_5m",
                        "outcome_15m",
                        "profit_1m",
                        "profit_5m",
                        "profit_15m",
                        "hit_1m",
                        "hit_5m",
                        "hit_15m",
                    ]
                )

    def log_signal(
        self,
        signal_type: str,
        features: List[str],
        prediction: str,
        entry_price: float,
        confidence: float = 1.0,
    ):
        """Log a new signal prediction"""
        signal = {
            "timestamp": datetime.now(),
            "signal_type": signal_type,
            "features_active": features,
            "prediction": prediction,  # 'UP' or 'DOWN'
            "entry_price": entry_price,
            "confidence": confidence,
            "outcome_time": datetime.now() + timedelta(minutes=15),
        }

        self.pending_signals.append(signal)

        # Also log immediately for real-time monitoring
        print(
            f"🔔 SIGNAL: {signal_type} | Features: {features} | "
            f"Pred: {prediction} @ ${entry_price:.6f} | Conf: {confidence:.2f}"
        )

    async def check_outcomes(self, get_current_price: Callable):
        """Check if any pending signals have hit their targets - O(n) implementation"""
        if not self.pending_signals:
            return

        try:
            # Get current price data
            price_data = await get_current_price()

            # Extract price from ticker dict if needed
            if isinstance(price_data, dict):
                current_price = float(
                    price_data.get("last", price_data.get("close", 0))
                )
            else:
                current_price = float(price_data)

            if current_price == 0:
                logger.info("Invalid current price (0), skipping outcome check")
                return
        except Exception as e:
            logger.error(f"Error getting current price: {e}")
            return

        current_time = datetime.now()

        # Process signals efficiently - use while loop with popleft() to avoid O(n²)
        processed_count = 0
        while (
            self.pending_signals
            and current_time >= self.pending_signals[0]["outcome_time"]
        ):
            signal = self.pending_signals.popleft()  # O(1) operation
            processed_count += 1

            # Calculate outcomes at different timeframes
            outcomes = await self._calculate_outcomes(signal, current_price)

            # Write to CSV
            self._write_signal_to_csv(signal, outcomes)

            # Move to completed signals
            signal["outcomes"] = outcomes
            self.completed_signals.append(signal)

            # Print result
            hit_5m = outcomes["hit_5m"]
            profit_5m = outcomes["profit_5m"]
            print(
                f"{'✅' if hit_5m else '❌'} {signal['signal_type']} | "
                f"Profit: {profit_5m:.2%}"
            )

        # Invalidate cache if we processed any signals
        if processed_count > 0:
            self._stats_cache = None

    async def _calculate_outcomes(self, signal: Dict, current_price: float) -> Dict:
        """Calculate outcomes at different timeframes"""
        entry_price = signal["entry_price"]
        prediction = signal["prediction"]

        # Simulate getting historical prices (in real implementation,
        # you'd store price history or fetch from API)
        # For now, use current price for all timeframes

        outcomes = {}

        for timeframe in ["1m", "5m", "15m"]:
            price_change = (current_price - entry_price) / entry_price

            if prediction == "UP":
                hit = price_change > 0
                profit = price_change
            else:  # DOWN
                hit = price_change < 0
                profit = -price_change

            outcomes[f"outcome_{timeframe}"] = current_price
            outcomes[f"profit_{timeframe}"] = profit
            outcomes[f"hit_{timeframe}"] = hit

        return outcomes

    def _write_signal_to_csv(self, signal: Dict, outcomes: Dict):
        """Write signal and outcomes to CSV"""
        with open(self.csv_file, "a", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    signal["timestamp"].isoformat(),
                    signal["signal_type"],
                    ",".join(signal["features_active"]),
                    signal["prediction"],
                    signal["entry_price"],
                    signal["confidence"],
                    outcomes["outcome_1m"],
                    outcomes["outcome_5m"],
                    outcomes["outcome_15m"],
                    outcomes["profit_1m"],
                    outcomes["profit_5m"],
                    outcomes["profit_15m"],
                    outcomes["hit_1m"],
                    outcomes["hit_5m"],
                    outcomes["hit_15m"],
                ]
            )

    def analyze_performance(self) -> Dict:
        """Analyze performance by signal type and features"""
        if not self.completed_signals:
            return {}

        analysis = {
            "overall": {},
            "by_signal_type": {},
            "by_feature": {},
            "feature_combinations": {},
        }

        # Overall performance
        all_profits_5m = [s["outcomes"]["profit_5m"] for s in self.completed_signals]
        all_hits_5m = [s["outcomes"]["hit_5m"] for s in self.completed_signals]

        analysis["overall"] = {
            "total_signals": len(self.completed_signals),
            "hit_rate_5m": statistics.mean(all_hits_5m),
            "avg_profit_5m": statistics.mean(all_profits_5m),
            "profit_factor": self._calculate_profit_factor(all_profits_5m),
            "sharpe_ratio": self._calculate_sharpe_ratio(all_profits_5m),
        }

        # By signal type
        signal_types = set(s["signal_type"] for s in self.completed_signals)
        for sig_type in signal_types:
            signals = [
                s for s in self.completed_signals if s["signal_type"] == sig_type
            ]
            profits = [s["outcomes"]["profit_5m"] for s in signals]
            hits = [s["outcomes"]["hit_5m"] for s in signals]

            analysis["by_signal_type"][sig_type] = {
                "count": len(signals),
                "hit_rate": statistics.mean(hits),
                "avg_profit": statistics.mean(profits),
                "profit_factor": self._calculate_profit_factor(profits),
            }

        # By individual feature
        all_features = set()
        for s in self.completed_signals:
            all_features.update(s["features_active"])

        for feature in all_features:
            with_feature = [
                s for s in self.completed_signals if feature in s["features_active"]
            ]
            without_feature = [
                s for s in self.completed_signals if feature not in s["features_active"]
            ]

            if with_feature and without_feature:
                with_profits = [s["outcomes"]["profit_5m"] for s in with_feature]
                without_profits = [s["outcomes"]["profit_5m"] for s in without_feature]

                analysis["by_feature"][feature] = {
                    "with_count": len(with_feature),
                    "without_count": len(without_feature),
                    "with_hit_rate": statistics.mean(
                        [s["outcomes"]["hit_5m"] for s in with_feature]
                    ),
                    "without_hit_rate": statistics.mean(
                        [s["outcomes"]["hit_5m"] for s in without_feature]
                    ),
                    "with_avg_profit": statistics.mean(with_profits),
                    "without_avg_profit": statistics.mean(without_profits),
                    "edge": statistics.mean(with_profits)
                    - statistics.mean(without_profits),
                }

        # Best feature combinations (min 5 signals)
        combos = {}
        for s in self.completed_signals:
            combo = tuple(sorted(s["features_active"]))
            if combo not in combos:
                combos[combo] = []
            combos[combo].append(s)

        valid_combos = {k: v for k, v in combos.items() if len(v) >= 5}

        for combo, signals in valid_combos.items():
            profits = [s["outcomes"]["profit_5m"] for s in signals]
            hits = [s["outcomes"]["hit_5m"] for s in signals]

            analysis["feature_combinations"][",".join(combo)] = {
                "count": len(signals),
                "hit_rate": statistics.mean(hits),
                "avg_profit": statistics.mean(profits),
                "profit_factor": self._calculate_profit_factor(profits),
            }

        # Save analysis
        with open(self.json_file, "w") as f:
            json.dump(analysis, f, indent=2)

        return analysis

    def _calculate_profit_factor(self, profits: List[float]) -> float:
        """Calculate profit factor (gross profit / gross loss)"""
        gross_profit = sum(p for p in profits if p > 0)
        gross_loss = abs(sum(p for p in profits if p < 0))
        return gross_profit / gross_loss if gross_loss > 0 else float("inf")

    def _calculate_sharpe_ratio(self, profits: List[float]) -> float:
        """Calculate Sharpe ratio"""
        if not profits or len(profits) < 2:
            return 0

        mean_return = statistics.mean(profits)
        std_return = statistics.stdev(profits)
        return mean_return / std_return if std_return > 0 else 0

    def print_top_performers(self, analysis: Dict):
        """Print the best performing signals and features"""
        logger.info("\n" + "=" * 60)
        logger.info("🏆 TOP PERFORMING SIGNALS")
        logger.info("=" * 60)

        # Top signal types
        if "by_signal_type" in analysis:
            logger.info("\n📊 By Signal Type (5min):")
            sorted_types = sorted(
                analysis["by_signal_type"].items(),
                key=lambda x: x[1]["avg_profit"],
                reverse=True,
            )

            for sig_type, stats in sorted_types[:5]:
                print(
                    f"  {sig_type}: {stats['avg_profit']:.2%} profit | "
                    f"{stats['hit_rate']:.1%} hit rate | "
                    f"{stats['profit_factor']:.2f} PF | "
                    f"{stats['count']} signals"
                )

        # Top features
        if "by_feature" in analysis:
            logger.info("\n🎯 Best Individual Features:")
            sorted_features = sorted(
                analysis["by_feature"].items(), key=lambda x: x[1]["edge"], reverse=True
            )

            for feature, stats in sorted_features[:5]:
                print(
                    f"  {feature}: +{stats['edge']:.2%} edge | "
                    f"With: {stats['with_avg_profit']:.2%} | "
                    f"Without: {stats['without_avg_profit']:.2%}"
                )

        # Top combinations
        if "feature_combinations" in analysis:
            logger.info("\n💎 Best Feature Combinations:")
            sorted_combos = sorted(
                analysis["feature_combinations"].items(),
                key=lambda x: x[1]["avg_profit"],
                reverse=True,
            )

            for combo, stats in sorted_combos[:5]:
                print(
                    f"  {combo}: {stats['avg_profit']:.2%} profit | "
                    f"{stats['hit_rate']:.1%} hit rate | "
                    f"{stats['profit_factor']:.2f} PF"
                )

        logger.info("\n" + "=" * 60)


# Example usage
async def test_tracker():
    """Test the signal tracker with sample data"""
    tracker = SignalAccuracyTracker("BTCUSDT")

    # Simulate some signals
    def get_price():
        return 50000 + (hash(str(time.time())) % 1000 - 500)  # Random price

    # Log sample signals
    tracker.log_signal("grid_entry", ["imbalance", "atr_spacing"], "UP", 50000, 0.8)
    tracker.log_signal("grid_exit", ["toxic_flow", "spoofing"], "DOWN", 50100, 0.9)
    tracker.log_signal(
        "grid_reversal", ["spread_widen", "volatility"], "UP", 49900, 0.7
    )

    # Wait and check outcomes
    await asyncio.sleep(1)
    await tracker.check_outcomes(lambda: get_price())

    # Analyze
    analysis = tracker.analyze_performance()
    tracker.print_top_performers(analysis)


if __name__ == "__main__":
    asyncio.run(test_tracker())
