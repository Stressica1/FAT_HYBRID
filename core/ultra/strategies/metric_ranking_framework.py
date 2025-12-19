#!/usr/bin/env python3
"""
COMPREHENSIVE METRIC RANKING AND TESTING FRAMEWORK
====================================================

Tests and ranks all available metrics in the FATDOG system:
- Backtests each metric individually
- Calculates Sharpe ratios, win rates, and profit factors
- Correlation analysis to remove redundant metrics
- Dynamic weight optimization based on performance
- Regime-specific metric ranking
- Real-time performance tracking

Author: FATDOG Trading System
Version: 1.0.0
"""

import asyncio
import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any, Union
from datetime import datetime, timedelta
from collections import defaultdict, deque
import logging
import json
import os
import sys
from enum import Enum
import sqlite3
from pathlib import Path

# UTF-8 encoding enforcement
os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

logger = logging.getLogger(__name__)


class MetricRankingMethod(Enum):
    """Methods for ranking metrics"""

    SHARPE_RATIO = "sharpe_ratio"
    WIN_RATE = "win_rate"
    PROFIT_FACTOR = "profit_factor"
    INFORMATION_RATIO = "information_ratio"
    CALMAR_RATIO = "calmar_ratio"
    SORTINO_RATIO = "sortino_ratio"


@dataclass
class MetricPerformance:
    """Performance metrics for a single metric"""

    name: str
    category: str

    # Performance measures
    sharpe_ratio: float = 0.0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    max_drawdown: float = 0.0
    total_return: float = 0.0
    information_ratio: float = 0.0
    calmar_ratio: float = 0.0
    sortino_ratio: float = 0.0

    # Trade statistics
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    avg_win: float = 0.0
    avg_loss: float = 0.0

    # Regime performance
    trending_performance: float = 0.0
    ranging_performance: float = 0.0
    volatile_performance: float = 0.0

    # Correlation with other metrics
    avg_correlation: float = 0.0
    max_correlation: float = 0.0

    # Overall ranking
    composite_score: float = 0.0
    rank: int = 0


@dataclass
class BacktestResult:
    """Result of a single backtest"""

    metric_name: str
    symbol: str
    start_date: datetime
    end_date: datetime

    # Equity curve
    equity_curve: List[float] = field(default_factory=list)
    returns: List[float] = field(default_factory=list)

    # Trade log
    trades: List[Dict] = field(default_factory=list)

    # Performance summary
    performance: Optional[MetricPerformance] = None


class MetricRankingFramework:
    """
    Comprehensive framework for testing and ranking all metrics
    """

    def __init__(self, db_path: str = "metric_performance.db"):
        """Initialize the ranking framework"""
        self.db_path = db_path
        self.init_database()

        # Load historical data
        self.historical_data = {}
        self.load_historical_data()

        # Metric registry
        self.metrics_registry = {}
        self.register_all_metrics()

        # Performance cache
        self.performance_cache = {}

        # Ranking weights
        self.ranking_weights = {
            MetricRankingMethod.SHARPE_RATIO: 0.3,
            MetricRankingMethod.WIN_RATE: 0.2,
            MetricRankingMethod.PROFIT_FACTOR: 0.2,
            MetricRankingMethod.INFORMATION_RATIO: 0.15,
            MetricRankingMethod.CALMAR_RATIO: 0.1,
            MetricRankingMethod.SORTINO_RATIO: 0.05,
        }

        logger.info("Metric Ranking Framework initialized")

    def init_database(self):
        """Initialize SQLite database for storing results"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Create tables
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS metric_performance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                metric_name TEXT,
                category TEXT,
                symbol TEXT,
                date DATE,
                sharpe_ratio REAL,
                win_rate REAL,
                profit_factor REAL,
                max_drawdown REAL,
                total_return REAL,
                information_ratio REAL,
                calmar_ratio REAL,
                sortino_ratio REAL,
                total_trades INTEGER,
                composite_score REAL,
                rank INTEGER,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS metric_correlations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                metric1 TEXT,
                metric2 TEXT,
                correlation REAL,
                date DATE,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """
        )

        conn.commit()
        conn.close()

    def load_historical_data(self):
        """Load historical price and volume data"""
        # This would load from your data source
        # For demo, create sample data
        dates = pd.date_range(start="2024-01-01", end="2024-12-31", freq="1h")

        # Sample symbols
        symbols = ["BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT"]

        for symbol in symbols:
            # Generate synthetic data
            np.random.seed(hash(symbol) % 2**32)
            prices = 50000 * (1 + np.cumsum(np.random.randn(len(dates)) * 0.001))
            volumes = np.random.lognormal(20, 1, len(dates))

            df = pd.DataFrame(
                {
                    "timestamp": dates,
                    "open": prices,
                    "high": prices * (1 + np.abs(np.random.randn(len(dates)) * 0.001)),
                    "low": prices * (1 - np.abs(np.random.randn(len(dates)) * 0.001)),
                    "close": prices,
                    "volume": volumes,
                }
            )

            self.historical_data[symbol] = df

    def register_all_metrics(self):
        """Register all available metrics for testing"""
        # Import all available metrics for testing
        try:
            # Comprehensive scanner deleted - use unified L2 scanner
from .l2_scanner import L2Scanner as ComprehensiveL2Scanner
        except ImportError:
            # Fallback for standalone execution
            import sys

            sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            from strategies.comprehensive_l2_scanner import (
                ComprehensiveL2Scanner,
                SignalCategory,
            )

        scanner = ComprehensiveL2Scanner()

        # Institutional metrics
        self.metrics_registry.update(
            {
                "funding_velocity": {
                    "category": "institutional",
                    "function": self._calculate_funding_velocity_signal,
                    "params": {},
                },
                "funding_acceleration": {
                    "category": "institutional",
                    "function": self._calculate_funding_acceleration_signal,
                    "params": {},
                },
                "oi_delta_1h": {
                    "category": "institutional",
                    "function": self._calculate_oi_delta_signal,
                    "params": {"period": 1},
                },
                "oi_delta_4h": {
                    "category": "institutional",
                    "function": self._calculate_oi_delta_signal,
                    "params": {"period": 4},
                },
                "liquidation_cascade": {
                    "category": "institutional",
                    "function": self._calculate_liquidation_signal,
                    "params": {},
                },
                "order_flow_persistence": {
                    "category": "institutional",
                    "function": self._calculate_flow_persistence_signal,
                    "params": {},
                },
            }
        )

        # Order flow metrics
        self.metrics_registry.update(
            {
                "order_flow_imbalance": {
                    "category": "order_flow",
                    "function": self._calculate_ofi_signal,
                    "params": {},
                },
                "spread_impact": {
                    "category": "order_flow",
                    "function": self._calculate_spread_signal,
                    "params": {},
                },
                "market_depth": {
                    "category": "order_flow",
                    "function": self._calculate_depth_signal,
                    "params": {},
                },
                "volume_imbalance": {
                    "category": "order_flow",
                    "function": self._calculate_volume_imbalance_signal,
                    "params": {},
                },
                "large_order_ratio": {
                    "category": "order_flow",
                    "function": self._calculate_large_orders_signal,
                    "params": {},
                },
            }
        )

        # Microstructure metrics
        self.metrics_registry.update(
            {
                "price_impact": {
                    "category": "microstructure",
                    "function": self._calculate_price_impact_signal,
                    "params": {},
                },
                "kyle_lambda": {
                    "category": "microstructure",
                    "function": self._calculate_kyle_lambda_signal,
                    "params": {},
                },
                "amihud_illiquidity": {
                    "category": "microstructure",
                    "function": self._calculate_amihud_signal,
                    "params": {},
                },
                "roll_spread": {
                    "category": "microstructure",
                    "function": self._calculate_roll_spread_signal,
                    "params": {},
                },
                "effective_spread": {
                    "category": "microstructure",
                    "function": self._calculate_effective_spread_signal,
                    "params": {},
                },
            }
        )

        # Volatility metrics
        self.metrics_registry.update(
            {
                "realized_volatility": {
                    "category": "volatility",
                    "function": self._calculate_volatility_signal,
                    "params": {},
                },
                "volatility_regime": {
                    "category": "volatility",
                    "function": self._calculate_vol_regime_signal,
                    "params": {},
                },
                "volatility_of_volatility": {
                    "category": "volatility",
                    "function": self._calculate_vol_of_vol_signal,
                    "params": {},
                },
                "garch_forecast": {
                    "category": "volatility",
                    "function": self._calculate_garch_signal,
                    "params": {},
                },
                "parkinson_volatility": {
                    "category": "volatility",
                    "function": self._calculate_parkinson_signal,
                    "params": {},
                },
            }
        )

        # Momentum metrics
        self.metrics_registry.update(
            {
                "price_momentum": {
                    "category": "momentum",
                    "function": self._calculate_momentum_signal,
                    "params": {},
                },
                "volume_momentum": {
                    "category": "momentum",
                    "function": self._calculate_volume_momentum_signal,
                    "params": {},
                },
                "momentum_acceleration": {
                    "category": "momentum",
                    "function": self._calculate_momentum_accel_signal,
                    "params": {},
                },
                "relative_strength": {
                    "category": "momentum",
                    "function": self._calculate_relative_strength_signal,
                    "params": {},
                },
                "trend_strength": {
                    "category": "momentum",
                    "function": self._calculate_trend_strength_signal,
                    "params": {},
                },
            }
        )

        # Risk metrics
        self.metrics_registry.update(
            {
                "value_at_risk": {
                    "category": "risk",
                    "function": self._calculate_var_signal,
                    "params": {},
                },
                "expected_shortfall": {
                    "category": "risk",
                    "function": self._calculate_es_signal,
                    "params": {},
                },
                "max_drawdown": {
                    "category": "risk",
                    "function": self._calculate_drawdown_signal,
                    "params": {},
                },
                "downside_deviation": {
                    "category": "risk",
                    "function": self._calculate_downside_signal,
                    "params": {},
                },
                "correlation_risk": {
                    "category": "risk",
                    "function": self._calculate_correlation_signal,
                    "params": {},
                },
            }
        )

        # Execution metrics
        self.metrics_registry.update(
            {
                "market_impact_estimate": {
                    "category": "execution",
                    "function": self._execute_impact_signal,
                    "params": {},
                },
                "slippage_estimate": {
                    "category": "execution",
                    "function": self._slippage_signal,
                    "params": {},
                },
                "execution_timing": {
                    "category": "execution",
                    "function": self._timing_signal,
                    "params": {},
                },
                "liquidity_utilization": {
                    "category": "execution",
                    "function": self._liquidity_signal,
                    "params": {},
                },
                "book_resilience": {
                    "category": "execution",
                    "function": self._resilience_signal,
                    "params": {},
                },
            }
        )

        # Alpha decay metrics
        self.metrics_registry.update(
            {
                "signal_decay_rate": {
                    "category": "alpha_decay",
                    "function": self._decay_signal,
                    "params": {},
                },
                "alpha_half_life": {
                    "category": "alpha_decay",
                    "function": self._half_life_signal,
                    "params": {},
                },
                "crowding_indicator": {
                    "category": "alpha_decay",
                    "function": self._crowding_signal,
                    "params": {},
                },
                "capacity_utilization": {
                    "category": "alpha_decay",
                    "function": self._capacity_signal,
                    "params": {},
                },
            }
        )

    async def run_comprehensive_ranking(
        self,
        symbols: List[str] = None,
        start_date: datetime = None,
        end_date: datetime = None,
    ) -> Dict[str, MetricPerformance]:
        """
        Run comprehensive ranking of all metrics

        Args:
            symbols: List of symbols to test
            start_date: Start date for backtest
            end_date: End date for backtest

        Returns:
            Dictionary of metric performances ranked by composite score
        """
        if symbols is None:
            symbols = list(self.historical_data.keys())

        if start_date is None:
            start_date = datetime.now() - timedelta(days=90)

        if end_date is None:
            end_date = datetime.now()

        logger.info(f"Starting comprehensive metric ranking for {len(symbols)} symbols")

        # Test each metric
        all_performances = {}

        for metric_name, metric_info in self.metrics_registry.items():
            try:
                logger.info(f"Testing metric: {metric_name}")

                # Run backtest for this metric
                performance = await self._backtest_metric(
                    metric_name, metric_info, symbols, start_date, end_date
                )

                all_performances[metric_name] = performance

                # Save to database
                self._save_performance_to_db(metric_name, performance, symbols[0])

            except Exception as e:
                logger.error(f"Error testing metric {metric_name}: {e}")
                continue

        # Calculate correlations between metrics
        correlations = self._calculate_metric_correlations(all_performances)

        # Update performances with correlation info
        for metric_name, perf in all_performances.items():
            if metric_name in correlations:
                corr_values = [
                    c for c in correlations[metric_name].values() if c != 1.0
                ]
                if corr_values:
                    perf.avg_correlation = np.mean(corr_values)
                    perf.max_correlation = max(corr_values)

        # Calculate composite scores and rank
        ranked_metrics = self._calculate_composite_scores(all_performances)

        # Save rankings
        self._save_rankings_to_db(ranked_metrics)

        logger.info(f"Completed ranking of {len(ranked_metrics)} metrics")

        return ranked_metrics

    async def _backtest_metric(
        self,
        metric_name: str,
        metric_info: Dict,
        symbols: List[str],
        start_date: datetime,
        end_date: datetime,
    ) -> MetricPerformance:
        """Backtest a single metric"""
        performance = MetricPerformance(
            name=metric_name, category=metric_info["category"]
        )

        all_returns = []
        all_trades = []

        for symbol in symbols:
            # Get historical data
            df = self.historical_data[symbol]
            df_filtered = df[
                (df["timestamp"] >= start_date) & (df["timestamp"] <= end_date)
            ]

            if len(df_filtered) < 100:
                continue

            # Calculate metric values
            metric_func = metric_info["function"]
            metric_values = await metric_func(df_filtered, **metric_info["params"])

            # Generate signals based on metric
            signals = self._generate_signals(metric_values)

            # Simulate trades
            returns, trades = self._simulate_trades(df_filtered, signals)

            all_returns.extend(returns)
            all_trades.extend(trades)

        # Calculate performance metrics
        if all_returns:
            performance = self._calculate_performance_metrics(
                performance, all_returns, all_trades
            )

        return performance

    def _generate_signals(self, metric_values: np.ndarray) -> np.ndarray:
        """Generate trading signals from metric values"""
        signals = np.zeros(len(metric_values))

        # Use percentiles for thresholds
        p80 = np.percentile(metric_values, 80)
        p20 = np.percentile(metric_values, 20)

        # Long signal when metric is high (above 80th percentile)
        signals[metric_values > p80] = 1

        # Short signal when metric is low (below 20th percentile)
        signals[metric_values < p20] = -1

        return signals

    def _simulate_trades(
        self, df: pd.DataFrame, signals: np.ndarray
    ) -> Tuple[List[float], List[Dict]]:
        """Simulate trades based on signals"""
        returns = []
        trades = []

        position = 0
        entry_price = 0
        entry_time = None

        for i in range(len(signals)):
            if signals[i] != 0 and position == 0:
                # Enter position
                position = signals[i]
                entry_price = df["close"].iloc[i]
                entry_time = df["timestamp"].iloc[i]

            elif signals[i] == 0 and position != 0:
                # Exit position
                exit_price = df["close"].iloc[i]
                exit_time = df["timestamp"].iloc[i]

                # Calculate return
                if position == 1:
                    trade_return = (exit_price - entry_price) / entry_price
                else:
                    trade_return = (entry_price - exit_price) / entry_price

                returns.append(trade_return)

                trades.append(
                    {
                        "entry_time": entry_time,
                        "exit_time": exit_time,
                        "entry_price": entry_price,
                        "exit_price": exit_price,
                        "position": position,
                        "return": trade_return,
                    }
                )

                position = 0

        return returns, trades

    def _calculate_performance_metrics(
        self, performance: MetricPerformance, returns: List[float], trades: List[Dict]
    ) -> MetricPerformance:
        """Calculate all performance metrics"""
        returns_array = np.array(returns)

        # Basic statistics
        performance.total_trades = len(trades)
        performance.winning_trades = sum(1 for t in trades if t["return"] > 0)
        performance.losing_trades = sum(1 for t in trades if t["return"] <= 0)

        if performance.total_trades > 0:
            performance.win_rate = performance.winning_trades / performance.total_trades

            wins = [t["return"] for t in trades if t["return"] > 0]
            losses = [t["return"] for t in trades if t["return"] <= 0]

            performance.avg_win = np.mean(wins) if wins else 0
            performance.avg_loss = np.mean(losses) if losses else 0

            # Profit factor
            total_wins = sum(wins)
            total_losses = abs(sum(losses))
            performance.profit_factor = (
                total_wins / total_losses if total_losses > 0 else float("inf")
            )

        # Return metrics
        if len(returns_array) > 0:
            performance.total_return = np.prod(1 + returns_array) - 1

            # Sharpe ratio (assuming 252 trading days per year, hourly data)
            hours_per_year = 24 * 252
            excess_returns = (
                returns_array - 0.02 / hours_per_year
            )  # Assume 2% risk-free rate
            performance.sharpe_ratio = (
                np.mean(excess_returns)
                / np.std(excess_returns)
                * np.sqrt(hours_per_year)
            )

            # Sortino ratio
            downside_returns = returns_array[returns_array < 0]
            if len(downside_returns) > 0:
                performance.sortino_ratio = (
                    np.mean(excess_returns)
                    / np.std(downside_returns)
                    * np.sqrt(hours_per_year)
                )

            # Maximum drawdown
            cumulative = np.cumprod(1 + returns_array)
            running_max = np.maximum.accumulate(cumulative)
            drawdowns = (cumulative - running_max) / running_max
            performance.max_drawdown = abs(np.min(drawdowns))

            # Calmar ratio
            if performance.max_drawdown > 0:
                performance.calmar_ratio = (
                    performance.total_return / performance.max_drawdown
                )

            # Information ratio (assuming benchmark return of 0)
            performance.information_ratio = (
                np.mean(returns_array) / np.std(returns_array) * np.sqrt(hours_per_year)
            )

        return performance

    def _calculate_metric_correlations(
        self, performances: Dict[str, MetricPerformance]
    ) -> Dict[str, Dict[str, float]]:
        """Calculate correlations between metrics"""
        # This would use actual metric return series
        # For demo, return random correlations
        correlations = {}

        for metric1 in performances:
            correlations[metric1] = {}
            for metric2 in performances:
                if metric1 != metric2:
                    # Generate random correlation for demo
                    # In practice, this would use actual return series
                    correlations[metric1][metric2] = np.random.uniform(-0.5, 0.5)
                else:
                    correlations[metric1][metric2] = 1.0

        return correlations

    def _calculate_composite_scores(
        self, performances: Dict[str, MetricPerformance]
    ) -> Dict[str, MetricPerformance]:
        """Calculate composite scores and rank metrics"""
        # Normalize each performance measure
        metrics = list(performances.values())

        # Get values for each measure
        sharpes = [m.sharpe_ratio for m in metrics]
        win_rates = [m.win_rate for m in metrics]
        profit_factors = [
            np.clip(m.profit_factor, 0, 5) for m in metrics
        ]  # Clip extreme values
        info_ratios = [m.information_ratio for m in metrics]
        calmars = [np.clip(m.calmar_ratio, -5, 5) for m in metrics]
        sortinos = [m.sortino_ratio for m in metrics]

        # Normalize to 0-100
        def normalize(values):
            min_val, max_val = min(values), max(values)
            if max_val == min_val:
                return [50] * len(values)
            return [(v - min_val) / (max_val - min_val) * 100 for v in values]

        norm_sharpes = normalize(sharpes)
        norm_win_rates = normalize(win_rates)
        norm_profit_factors = normalize(profit_factors)
        norm_info_ratios = normalize(info_ratios)
        norm_calmars = normalize(calmars)
        norm_sortinos = normalize(sortinos)

        # Calculate composite scores
        for i, (metric_name, performance) in enumerate(performances.items()):
            composite = (
                norm_sharpes[i] * self.ranking_weights[MetricRankingMethod.SHARPE_RATIO]
                + norm_win_rates[i] * self.ranking_weights[MetricRankingMethod.WIN_RATE]
                + norm_profit_factors[i]
                * self.ranking_weights[MetricRankingMethod.PROFIT_FACTOR]
                + norm_info_ratios[i]
                * self.ranking_weights[MetricRankingMethod.INFORMATION_RATIO]
                + norm_calmars[i]
                * self.ranking_weights[MetricRankingMethod.CALMAR_RATIO]
                + norm_sortinos[i]
                * self.ranking_weights[MetricRankingMethod.SORTINO_RATIO]
            )

            # Penalty for high correlation
            if performance.avg_correlation > 0.7:
                composite *= 1 - performance.avg_correlation + 0.7

            # Penalty for low trade count
            if performance.total_trades < 50:
                composite *= performance.total_trades / 50

            performance.composite_score = composite

        # Sort and assign ranks
        sorted_metrics = sorted(
            performances.items(), key=lambda x: x[1].composite_score, reverse=True
        )

        for rank, (metric_name, performance) in enumerate(sorted_metrics, 1):
            performance.rank = rank

        return dict(sorted_metrics)

    def _save_performance_to_db(
        self, metric_name: str, performance: MetricPerformance, symbol: str
    ):
        """Save performance to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO metric_performance
            (metric_name, category, symbol, date, sharpe_ratio, win_rate, profit_factor,
             max_drawdown, total_return, information_ratio, calmar_ratio, sortino_ratio,
             total_trades, composite_score, rank)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                metric_name,
                performance.category,
                symbol,
                datetime.now().date(),
                performance.sharpe_ratio,
                performance.win_rate,
                performance.profit_factor,
                performance.max_drawdown,
                performance.total_return,
                performance.information_ratio,
                performance.calmar_ratio,
                performance.sortino_ratio,
                performance.total_trades,
                performance.composite_score,
                performance.rank,
            ),
        )

        conn.commit()
        conn.close()

    def _save_rankings_to_db(self, ranked_metrics: Dict[str, MetricPerformance]):
        """Save final rankings to database"""
        # Save to JSON file as well
        rankings_data = {}
        for metric_name, performance in ranked_metrics.items():
            rankings_data[metric_name] = {
                "rank": performance.rank,
                "composite_score": performance.composite_score,
                "category": performance.category,
                "sharpe_ratio": performance.sharpe_ratio,
                "win_rate": performance.win_rate,
                "profit_factor": performance.profit_factor,
                "total_trades": performance.total_trades,
            }

        with open("metric_rankings.json", "w") as f:
            json.dump(rankings_data, f, indent=2)

    def get_top_metrics(
        self, category: str = None, top_n: int = 10
    ) -> List[MetricPerformance]:
        """Get top N metrics overall or by category"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        query = """
            SELECT metric_name, category, sharpe_ratio, win_rate, profit_factor,
                   max_drawdown, total_return, information_ratio, calmar_ratio,
                   sortino_ratio, total_trades, composite_score, rank
            FROM metric_performance
            WHERE timestamp = (SELECT MAX(timestamp) FROM metric_performance)
        """

        params = []
        if category:
            query += " AND category = ?"
            params.append(category)

        query += " ORDER BY rank LIMIT ?"
        params.append(top_n)

        cursor.execute(query, params)
        rows = cursor.fetchall()

        metrics = []
        for row in rows:
            performance = MetricPerformance(
                name=row[0],
                category=row[1],
                sharpe_ratio=row[2],
                win_rate=row[3],
                profit_factor=row[4],
                max_drawdown=row[5],
                total_return=row[6],
                information_ratio=row[7],
                calmar_ratio=row[8],
                sortino_ratio=row[9],
                total_trades=row[10],
                composite_score=row[11],
                rank=row[12],
            )
            metrics.append(performance)

        conn.close()
        return metrics

    def generate_report(self) -> str:
        """Generate comprehensive ranking report"""
        report = []
        report.append("=" * 80)
        report.append("COMPREHENSIVE METRIC RANKING REPORT")
        report.append("=" * 80)
        report.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append("")

        # Overall top 10
        report.append("TOP 10 METRICS OVERALL")
        report.append("-" * 40)
        top_metrics = self.get_top_metrics(top_n=10)

        for i, metric in enumerate(top_metrics, 1):
            report.append(
                f"{i:2d}. {metric.name:25s} [{metric.category:15s}] "
                f"Score: {metric.composite_score:6.2f} "
                f"Sharpe: {metric.sharpe_ratio:6.2f} "
                f"Win%: {metric.win_rate:5.1%} "
                f"PF: {metric.profit_factor:5.2f}"
            )

        report.append("")

        # Top by category
        categories = [
            "institutional",
            "order_flow",
            "microstructure",
            "volatility",
            "momentum",
            "risk",
            "execution",
            "alpha_decay",
        ]

        for category in categories:
            report.append(f"TOP 5 {category.upper()} METRICS")
            report.append("-" * 40)

            cat_metrics = self.get_top_metrics(category=category, top_n=5)
            for i, metric in enumerate(cat_metrics, 1):
                report.append(
                    f"{i}. {metric.name:25s} "
                    f"Score: {metric.composite_score:6.2f} "
                    f"Sharpe: {metric.sharpe_ratio:6.2f}"
                )
            report.append("")

        # Category summary
        report.append("CATEGORY PERFORMANCE SUMMARY")
        report.append("-" * 40)

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        for category in categories:
            cursor.execute(
                """
                SELECT AVG(composite_score), AVG(sharpe_ratio), AVG(win_rate), AVG(profit_factor)
                FROM metric_performance
                WHERE category = ? AND timestamp = (SELECT MAX(timestamp) FROM metric_performance)
            """,
                (category,),
            )

            avg_score, avg_sharpe, avg_win, avg_pf = cursor.fetchone()

            report.append(
                f"{category:15s}: "
                f"Avg Score: {avg_score:6.2f} "
                f"Avg Sharpe: {avg_sharpe:6.2f} "
                f"Avg Win%: {avg_win:5.1%} "
                f"Avg PF: {avg_pf:5.2f}"
            )

        conn.close()

        return "\n".join(report)

    # Metric calculation functions (simplified for demo)
    async def _calculate_funding_velocity_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate funding velocity signal"""
        # Simulate funding rate based on price movements
        returns = df["close"].pct_change()
        funding_velocity = returns.rolling(24).mean()  # 24-hour average
        return funding_velocity.fillna(0).values

    async def _calculate_funding_acceleration_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate funding acceleration signal"""
        velocity = await self._calculate_funding_velocity_signal(df)
        acceleration = np.diff(velocity, prepend=velocity[0])
        return acceleration

    async def _calculate_oi_delta_signal(
        self, df: pd.DataFrame, period: int = 1, **params
    ) -> np.ndarray:
        """Calculate open interest delta signal"""
        # Simulate OI based on volume
        oi_proxy = df["volume"].rolling(24).sum()
        oi_delta = oi_proxy.pct_change(period * 24)
        return oi_delta.fillna(0).values

    async def _calculate_liquidation_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate liquidation cascade signal"""
        # Simulate based on volatility spikes
        volatility = df["close"].pct_change().rolling(24).std()
        cascade_prob = (
            volatility / volatility.rolling(168).max()
        )  # Normalize by weekly max
        return cascade_prob.fillna(0).values

    async def _calculate_flow_persistence_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate order flow persistence signal"""
        # Simulate based on trend persistence
        returns = df["close"].pct_change()
        persistence = returns.rolling(12).apply(
            lambda x: np.sum(np.sign(x[:-1]) == np.sign(x[1:])) / len(x) - 1
        )
        return persistence.fillna(0.5).values

    async def _calculate_ofi_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate order flow imbalance signal"""
        # Simulate OFI based on volume and price changes
        volume_change = df["volume"].pct_change()
        price_change = df["close"].pct_change()
        ofi = volume_change * np.sign(price_change)
        return ofi.fillna(0).values

    async def _calculate_spread_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate spread impact signal"""
        # Simulate spread based on volatility
        volatility = df["close"].pct_change().rolling(24).std()
        spread = volatility * 100  # Convert to bps
        return (100 - spread).fillna(50).values  # Invert: lower spread = higher score

    async def _calculate_depth_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate market depth signal"""
        # Simulate depth based on volume
        depth = df["volume"].rolling(24).mean()
        normalized_depth = depth / depth.rolling(168).max() * 100
        return normalized_depth.fillna(50).values

    async def _calculate_volume_imbalance_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate volume imbalance signal"""
        # Simulate buy/sell imbalance
        price_change = df["close"].pct_change()
        volume = df["volume"]

        # Assume price up = buying pressure
        buy_volume = volume[price_change > 0].sum()
        sell_volume = volume[price_change < 0].sum()

        imbalance = np.full(len(df), 50)
        for i in range(1, len(df)):
            if price_change.iloc[i] > 0:
                imbalance[i] = 60
            elif price_change.iloc[i] < 0:
                imbalance[i] = 40

        return imbalance

    async def _calculate_large_orders_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate large order ratio signal"""
        # Simulate large order detection
        volume = df["volume"]
        avg_volume = volume.rolling(24).mean()
        large_ratio = (volume > avg_volume * 3).rolling(24).mean() * 100
        return large_ratio.fillna(0).values

    async def _calculate_price_impact_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate price impact signal"""
        # Simulate impact based on volume and volatility
        returns = df["close"].pct_change()
        volume = df["volume"]
        impact = np.abs(returns) / volume * 1000000
        return (100 - impact.fillna(50)).values

    async def _calculate_kyle_lambda_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate Kyle's lambda signal"""
        # Simplified Kyle's lambda
        returns = df["close"].pct_change()
        volume = df["volume"]
        lambda_val = np.abs(returns) / volume * 1000000
        return (100 - lambda_val.fillna(50)).values

    async def _calculate_amihud_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate Amihud illiquidity signal"""
        returns = df["close"].pct_change()
        illiquidity = np.abs(returns) / df["volume"] * 1000000
        return (100 - illiquidity.fillna(50)).values

    async def _calculate_roll_spread_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate Roll's spread signal"""
        returns = df["close"].pct_change()
        cov = np.cov(returns[:-1], returns[1:])[0, 1] if len(returns) > 1 else 0

        if cov < 0:
            spread = 2 * np.sqrt(-cov) * 10000
            return (100 - spread).fillna(50)
        return np.full(len(df), 50)

    async def _calculate_effective_spread_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate effective spread signal"""
        # Simulate based on volatility
        volatility = df["close"].pct_change().rolling(24).std()
        spread = volatility * 10000  # Convert to bps
        return (100 - spread).fillna(50).values

    async def _calculate_volatility_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate realized volatility signal"""
        returns = df["close"].pct_change()
        realized_vol = returns.rolling(24).std() * np.sqrt(24 * 60)  # Annualized
        return np.clip(realized_vol * 50, 0, 100).fillna(50).values

    async def _calculate_vol_regime_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate volatility regime signal"""
        vol = await self._calculate_volatility_signal(df)

        regime = np.where(
            vol < 20, 20, np.where(vol < 50, 50, np.where(vol < 80, 80, 100))
        )
        return regime

    async def _calculate_vol_of_vol_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate volatility of volatility signal"""
        vol = await self._calculate_volatility_signal(df)
        vol_of_vol = pd.Series(vol).rolling(168).std().fillna(50)
        return vol_of_vol.values

    async def _calculate_garch_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate GARCH volatility forecast signal"""
        # Simplified GARCH
        returns = df["close"].pct_change()
        long_var = returns.rolling(168).var()
        short_var = returns.rolling(24).var()

        # Weighted average
        garch_vol = 0.9 * long_var + 0.1 * short_var
        return np.sqrt(garch_vol) * 50

    async def _calculate_parkinson_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate Parkinson volatility signal"""
        hl_ratio = np.log(df["high"] / df["low"])
        parkinson_vol = np.sqrt(0.361 * hl_ratio**2)
        return parkinson_vol.rolling(24).mean().fillna(50).values

    async def _calculate_momentum_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate price momentum signal"""
        returns_1h = df["close"].pct_change(1)
        returns_24h = df["close"].pct_change(24)
        momentum = returns_1h * 0.7 + returns_24h * 0.3
        return (momentum * 1000 + 50).fillna(50).values

    async def _calculate_volume_momentum_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate volume momentum signal"""
        volume_24h = df["volume"]
        avg_volume = volume_24h.rolling(168).mean()
        volume_ratio = volume_24h / avg_volume
        return np.clip(volume_ratio * 50, 0, 100).fillna(50).values

    async def _calculate_momentum_accel_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate momentum acceleration signal"""
        returns_1h = df["close"].pct_change(1)
        returns_24h = df["close"].pct_change(24)
        acceleration = returns_1h - returns_24h / 24
        return (acceleration * 10000 + 50).fillna(50).values

    async def _calculate_relative_strength_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate relative strength signal"""
        # Simulate market return
        market_return = df["close"].pct_change(24).rolling(168).mean()
        symbol_return = df["close"].pct_change(24)
        relative = symbol_return - market_return
        return (relative * 2000 + 50).fillna(50).values

    async def _calculate_trend_strength_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate trend strength signal"""
        prices = df["close"]
        x = np.arange(len(prices))

        trend_strength = np.full(len(prices), 50.0)
        for i in range(24, len(prices)):
            window_prices = prices.iloc[i - 24 : i]
            slope, _ = np.polyfit(x[i - 24 : i], window_prices, 1)
            price_range = max(window_prices) - min(window_prices)
            if price_range > 0:
                strength = abs(slope) / price_range * 24
                trend_strength[i] = min(100, strength * 1000)

        return trend_strength

    async def _calculate_var_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate Value at Risk signal"""
        returns = df["close"].pct_change()
        var_95 = returns.rolling(168).quantile(0.05)
        return (abs(var_95) * 5000 + 50).fillna(50).values

    async def _calculate_es_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate Expected Shortfall signal"""
        returns = df["close"].pct_change()
        var_95 = returns.rolling(168).quantile(0.05)

        es = pd.Series(index=returns.index, dtype=float)
        for i in range(168, len(returns)):
            tail_losses = returns.iloc[i - 168 : i][
                returns.iloc[i - 168 : i] < var_95.iloc[i]
            ]
            es.iloc[i] = abs(tail_losses.mean()) if len(tail_losses) > 0 else 0

        return (es * 5000 + 50).fillna(50).values

    async def _calculate_drawdown_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate maximum drawdown signal"""
        prices = df["close"]
        cumulative = prices / prices.iloc[0]
        running_max = cumulative.expanding().max()
        drawdown = (cumulative - running_max) / running_max

        return (abs(drawdown.rolling(168).min()) * 100 + 50).fillna(50).values

    async def _calculate_downside_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate downside deviation signal"""
        returns = df["close"].pct_change()
        negative_returns = returns.copy()
        negative_returns[returns > 0] = 0

        downside_dev = negative_returns.rolling(168).std()
        return (downside_dev * 5000 + 50).fillna(50).values

    async def _calculate_correlation_signal(
        self, df: pd.DataFrame, **params
    ) -> np.ndarray:
        """Calculate correlation risk signal"""
        vol = await self._calculate_volatility_signal(df)
        correlation_risk = vol / 100
        return (correlation_risk * 100).fillna(50).values

    async def _execute_impact_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate execution impact signal"""
        volume = df["volume"]
        impact = 100000 / volume
        return np.clip(impact, 0, 100).fillna(50).values

    async def _slippage_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate slippage signal"""
        # Simulate based on volume
        volume = df["volume"]
        slippage = 100 - np.clip(volume / 1000000 * 100, 0, 100)
        return slippage.fillna(50).values

    async def _timing_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate execution timing signal"""
        volume = df["volume"]
        vol = await self._calculate_volatility_signal(df)
        timing = (volume / 1000000) * (100 - vol) / 100
        return np.clip(timing * 100, 0, 100).fillna(50).values

    async def _liquidity_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate liquidity utilization signal"""
        volume = df["volume"]
        utilization = volume / 1000000 * 100
        return np.clip(utilization, 0, 100).fillna(50).values

    async def _resilience_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate book resilience signal"""
        # Simulate resilience based on volume stability
        volume = df["volume"]
        vol_cv = volume.rolling(24).std() / volume.rolling(24).mean()
        resilience = 100 - vol_cv * 50
        return resilience.fillna(50).values

    async def _decay_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate signal decay rate"""
        vol = await self._calculate_volatility_signal(df)
        decay_rate = vol / 100
        return (decay_rate * 100).fillna(50).values

    async def _half_life_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate alpha half-life signal"""
        decay = await self._decay_signal(df)
        half_life = 100 - decay
        return half_life

    async def _crowding_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate crowding indicator"""
        volume = df["volume"]
        price_move = abs(df["close"].pct_change(24))
        crowding = volume / 1000000 * (1 - price_move * 10)
        return np.clip(crowding * 10, 0, 100).fillna(50).values

    async def _capacity_signal(self, df: pd.DataFrame, **params) -> np.ndarray:
        """Calculate capacity utilization"""
        volume = df["volume"]
        capacity = volume / 1000000 * 100
        return np.clip(capacity, 0, 100).fillna(50).values


# Test function
async def test_metric_ranking():
    """Test the metric ranking framework"""
    framework = MetricRankingFramework()

    # Run comprehensive ranking
    ranked_metrics = await framework.run_comprehensive_ranking()

    # Generate report
    report = framework.generate_report()
    logger.info(report)

    # Save report to file
    with open("metric_ranking_report.txt", "w") as f:
        f.write(report)

    logger.info("\nReport saved to metric_ranking_report.txt")
    logger.info("Rankings saved to metric_rankings.json")


if __name__ == "__main__":
    asyncio.run(test_metric_ranking())
