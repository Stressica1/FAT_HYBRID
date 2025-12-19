# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

#!/usr/bin/env python3
"""
Real-Time Grid Trading Monitor
Live dashboard for signal analysis and grid performance
"""
import logging


import asyncio
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List
import os
import sys

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from src.analysis.signal_accuracy_tracker import SignalAccuracyTracker


class RealTimeGridMonitor:
    """Real-time monitoring dashboard for grid trading"""

    def __init__(self, symbol: str):
        self.symbol = symbol
        self.data_dir = Path("data/signal_analysis")
        self.csv_file = self.data_dir / f"{symbol}_signals.csv"
        self.json_file = self.data_dir / f"{symbol}_summary.json"

        # Initialize signal tracker for live data
        self.signal_tracker = SignalAccuracyTracker(symbol)

        # Performance metrics
        self.last_analysis = {}
        self.current_signals = []
        self.active_features = set()

    async def start_monitoring(self):
        """Start real-time monitoring loop"""
        logger.info("\n" + "=" * 80)
        logger.info(f"🚀 FATDOG GRID TRADING MONITOR - {self.symbol}")
        logger.info("=" * 80)
        logger.info(f"📅 Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"📊 Data File: {self.csv_file}")
        logger.info(f"📈 Analysis: {self.json_file}")
        logger.info("=" * 80)

        while True:
            try:
                # Clear screen (works on Windows and Unix)
                os.system("cls" if os.name == "nt" else "clear")

                # Display header
                self._display_header()

                # Load latest data
                await self._load_latest_data()

                # Display signal performance
                self._display_signal_performance()

                # Display active features
                self._display_active_features()

                # Display top performers
                self._display_top_performers()

                # Display recent signals
                self._display_recent_signals()

                # Wait for update
                await asyncio.sleep(5)

            except KeyboardInterrupt:
                logger.info("\n\n🛑 Monitoring stopped by user")
                break
            except Exception as e:
                logger.error(f"\n❌ Error: {e}")
                await asyncio.sleep(5)

    async def _load_latest_data(self):
        """Load latest signal data and analysis"""
        try:
            # Load analysis if exists
            if self.json_file.exists():
                with open(self.json_file, "r") as f:
                    self.last_analysis = json.load(f)

            # Load recent signals from CSV
            self.current_signals = []
            if self.csv_file.exists():
                with open(self.csv_file, "r") as f:
                    lines = f.readlines()
                    # Get last 10 signals (skip header)
                    for line in lines[-11:-1]:
                        parts = line.strip().split(",")
                        if len(parts) >= 14:
                            self.current_signals.append(
                                {
                                    "timestamp": parts[0],
                                    "signal_type": parts[1],
                                    "features": parts[2].split(","),
                                    "prediction": parts[3],
                                    "entry_price": float(parts[4]),
                                    "profit_5m": float(parts[10]) if parts[10] else 0,
                                    "hit_5m": parts[12] == "True",
                                }
                            )
                            self.active_features.update(parts[2].split(","))

        except Exception as e:
            logger.error(f"Error loading data: {e}")

    def _display_header(self):
        """Display dashboard header"""
        logger.info("\n" + "=" * 80)
        logger.info(f"📊 FATDOG GRID TRADING MONITOR - {self.symbol}")
        logger.info(f"⏰ {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info("=" * 80)

    def _display_signal_performance(self):
        """Display overall signal performance"""
        logger.info("\n📈 SIGNAL PERFORMANCE")
        logger.info("-" * 40)

        if "overall" in self.last_analysis:
            overall = self.last_analysis["overall"]
            logger.info(f"Total Signals: {overall.get('total_signals', 0):,}")
            logger.info(f"Hit Rate (5m): {overall.get('hit_rate_5m', 0):.1%}")
            logger.info(f"Avg Profit (5m): {overall.get('avg_profit_5m', 0):.2%}")
            logger.info(f"Profit Factor: {overall.get('profit_factor', 0):.2f}")
            logger.info(f"Sharpe Ratio: {overall.get('sharpe_ratio', 0):.2f}")
        else:
            logger.info("Waiting for data...")

    def _display_active_features(self):
        """Display currently active features"""
        logger.info("\n🎯 ACTIVE FEATURES")
        logger.info("-" * 40)

        feature_counts = {}
        for signal in self.current_signals[-20:]:  # Last 20 signals
            for feature in signal["features"]:
                feature_counts[feature] = feature_counts.get(feature, 0) + 1

        # Sort by frequency
        sorted_features = sorted(
            feature_counts.items(), key=lambda x: x[1], reverse=True
        )

        for feature, count in sorted_features[:10]:
            bar = "█" * int(count / 2)
            logger.info(f"{feature:<20}: {bar:<10} ({count})")

    def _display_top_performers(self):
        """Display top performing signal types and features"""
        logger.info("\n🏆 TOP PERFORMERS")
        logger.info("-" * 40)

        # Top signal types
        if "by_signal_type" in self.last_analysis:
            logger.info("\n📊 By Signal Type:")
            signal_types = self.last_analysis["by_signal_type"]
            sorted_types = sorted(
                signal_types.items(),
                key=lambda x: x[1].get("avg_profit", 0),
                reverse=True,
            )

            for sig_type, stats in sorted_types[:3]:
                print(
                    f"  {sig_type:<15}: {stats.get('avg_profit', 0):.2%} profit | "
                    f"{stats.get('hit_rate', 0):.1%} hit rate"
                )

        # Top features
        if "by_feature" in self.last_analysis:
            logger.info("\n🎯 Best Features:")
            features = self.last_analysis["by_feature"]
            sorted_features = sorted(
                features.items(), key=lambda x: x[1].get("edge", 0), reverse=True
            )

            for feature, stats in sorted_features[:3]:
                edge = stats.get("edge", 0)
                logger.info(f"  {feature:<15}: +{edge:.2%} edge")

    def _display_recent_signals(self):
        """Display recent signals with outcomes"""
        logger.info("\n📋 RECENT SIGNALS")
        logger.info("-" * 40)

        for signal in self.current_signals[-5:]:
            timestamp = datetime.fromisoformat(signal["timestamp"]).strftime("%H:%M:%S")
            status = "✅" if signal["hit_5m"] else "❌"
            profit = signal["profit_5m"]

            print(
                f"{timestamp} {status} {signal['signal_type']:<15} "
                f"{signal['prediction']:<4} @ ${signal['entry_price']:.6f} "
                f"PnL: {profit:.2%}"
            )

            # Show features for this signal
            if signal["features"] and signal["features"] != [""]:
                logger.info(f"         Features: {', '.join(signal['features'][:3])}")

    def print_summary_report(self):
        """Print a detailed summary report"""
        if not self.last_analysis:
            logger.info("No analysis data available")
            return

        logger.info("\n" + "=" * 80)
        logger.info("📊 DETAILED PERFORMANCE REPORT")
        logger.info("=" * 80)

        # Overall stats
        if "overall" in self.last_analysis:
            overall = self.last_analysis["overall"]
            logger.info(f"\n📈 OVERALL PERFORMANCE")
            logger.info(f"  Total Signals Analyzed: {overall.get('total_signals', 0):,}")
            logger.info(f"  Hit Rate (5 min): {overall.get('hit_rate_5m', 0):.1%}")
            logger.info(f"  Average Profit (5 min): {overall.get('avg_profit_5m', 0):.2%}")
            logger.info(f"  Profit Factor: {overall.get('profit_factor', 0):.2f}")
            logger.info(f"  Sharpe Ratio: {overall.get('sharpe_ratio', 0):.2f}")

        # Feature combinations
        if "feature_combinations" in self.last_analysis:
            logger.info(f"\n💎 TOP FEATURE COMBINATIONS")
            combos = self.last_analysis["feature_combinations"]
            sorted_combos = sorted(
                combos.items(), key=lambda x: x[1].get("avg_profit", 0), reverse=True
            )

            for combo, stats in sorted_combos[:5]:
                logger.info(f"\n  {combo}:")
                logger.info(f"    Profit: {stats.get('avg_profit', 0):.2%}")
                logger.info(f"    Hit Rate: {stats.get('hit_rate', 0):.1%}")
                logger.info(f"    Signals: {stats.get('count', 0)}")
                logger.info(f"    Profit Factor: {stats.get('profit_factor', 0):.2f}")


async def main():
    """Main monitoring function"""
    import sys

    symbol = sys.argv[1] if len(sys.argv) > 1 else ""
    monitor = RealTimeGridMonitor(symbol)

    # Check if we should show summary or live monitoring
    if len(sys.argv) > 1 and sys.argv[1] == "--summary":
        await monitor._load_latest_data()
        monitor.print_summary_report()
    else:
        await monitor.start_monitoring()


if __name__ == "__main__":
    asyncio.run(main())
