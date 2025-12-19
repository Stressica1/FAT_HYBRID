"""
Metric Backtesting Framework
Tests individual metrics for predictive performance
"""

import asyncio
import time
import json
import pandas as pd
import numpy as np
from decimal import Decimal, getcontext
from typing import Dict, List, Any, Optional, Tuple, Callable
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

@dataclass
class BacktestResult:
    """Results of metric backtest"""
    metric_name: str
    symbol: str
    total_signals: int
    winning_signals: int
    losing_signals: int
    win_rate: float
    avg_return: float
    avg_win: float
    avg_loss: float
    profit_factor: float
    max_drawdown: float
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    total_return: float
    annualized_return: float
    volatility: float
    var_95: float  # Value at Risk 95%
    hit_ratio: float
    avg_holding_period: float  # hours
    best_trade: float
    worst_trade: float
    trades_per_day: float
    expectancy: float

class MetricBacktester:
    """
    Backtests individual trading metrics to assess performance
    """

    def __init__(self, initial_capital: Decimal = Decimal('100000')):
        self.initial_capital = initial_capital
        getcontext().prec = 28

    async def backtest_metric(self,
                            metric_data: List[Dict[str, Any]],
                            price_data: List[Dict[str, Any]],
                            metric_name: str,
                            signal_threshold: float = 0.5,
                            holding_period_hours: int = 1,
                            stop_loss: float = 0.02,
                            take_profit: float = 0.03) -> BacktestResult:
        """
        Backtest a single metric

        Args:
            metric_data: List of metric readings with timestamps
            price_data: List of price data (OHLCV) with timestamps
            metric_name: Name of the metric being tested
            signal_threshold: Minimum signal strength to enter trade
            holding_period_hours: Default holding period
            stop_loss: Stop loss percentage (0.02 = 2%)
            take_profit: Take profit percentage (0.03 = 3%)

        Returns:
            BacktestResult with performance metrics
        """
        logger.info(f"Backtesting {metric_name} with {len(metric_data)} signals")

        # Align data by timestamp
        aligned_data = self._align_data(metric_data, price_data)

        # Generate trades
        trades = self._generate_trades(
            aligned_data,
            signal_threshold,
            holding_period_hours,
            stop_loss,
            take_profit
        )

        # Calculate performance metrics
        result = self._calculate_performance(trades, metric_name)

        logger.info(f"Backtest complete for {metric_name}: Win rate {result.win_rate:.2%}")

        return result

    def _align_data(self, metric_data: List[Dict[str, Any]],
                   price_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Align metric and price data by timestamp"""
        # Convert to DataFrames for easier merging
        metric_df = pd.DataFrame(metric_data)
        price_df = pd.DataFrame(price_data)

        # Convert timestamps
        metric_df['timestamp'] = pd.to_datetime(metric_df['timestamp'], unit='s')
        price_df['timestamp'] = pd.to_datetime(price_df['timestamp'], unit='s')

        # Forward fill price data
        price_df = price_df.set_index('timestamp').resample('1S').ffill().reset_index()

        # Merge data
        merged = pd.merge_asof(
            metric_df.sort_values('timestamp'),
            price_df.sort_values('timestamp'),
            on='timestamp',
            direction='forward'
        )

        return merged.to_dict('records')

    def _generate_trades(self,
                        aligned_data: List[Dict[str, Any]],
                        signal_threshold: float,
                        holding_period_hours: int,
                        stop_loss: float,
                        take_profit: float) -> List[Dict[str, Any]]:
        """Generate trades from signals"""
        trades = []
        open_position = None

        for data in aligned_data:
            current_time = data['timestamp']
            current_price = Decimal(str(data.get('close', data.get('price', 0))))

            # Check if we have an open position
            if open_position:
                # Check exit conditions
                entry_price = open_position['entry_price']
                direction = open_position['direction']

                # Calculate P&L
                if direction == 'LONG':
                    pnl_pct = (current_price - entry_price) / entry_price
                else:
                    pnl_pct = (entry_price - current_price) / entry_price

                # Check exit conditions
                exit_reason = None
                if pnl_pct >= take_profit:
                    exit_reason = 'TAKE_PROFIT'
                elif pnl_pct <= -stop_loss:
                    exit_reason = 'STOP_LOSS'
                elif current_time >= open_position['exit_time']:
                    exit_reason = 'TIME_EXIT'

                if exit_reason:
                    # Close position
                    trade = {
                        'entry_time': open_position['entry_time'],
                        'exit_time': current_time,
                        'direction': direction,
                        'entry_price': float(entry_price),
                        'exit_price': float(current_price),
                        'pnl_pct': float(pnl_pct),
                        'exit_reason': exit_reason,
                        'signal_strength': open_position['signal_strength']
                    }
                    trades.append(trade)
                    open_position = None

            # Check for new signal
            else:
                signal = data.get('signal', {})
                if signal.get('direction') in ['LONG', 'SHORT']:
                    if signal.get('confidence', 0) >= signal_threshold:
                        # Open new position
                        exit_time = current_time + timedelta(hours=holding_period_hours)

                        open_position = {
                            'entry_time': current_time,
                            'entry_price': current_price,
                            'direction': signal['direction'],
                            'exit_time': exit_time,
                            'signal_strength': signal.get('strength', 0)
                        }

        return trades

    def _calculate_performance(self, trades: List[Dict[str, Any]],
                             metric_name: str) -> BacktestResult:
        """Calculate performance metrics from trades"""
        if not trades:
            return self._empty_result(metric_name)

        # Basic metrics
        total_trades = len(trades)
        winning_trades = len([t for t in trades if t['pnl_pct'] > 0])
        losing_trades = len([t for t in trades if t['pnl_pct'] < 0])
        win_rate = winning_trades / total_trades if total_trades > 0 else 0

        # Returns
        returns = [t['pnl_pct'] for t in trades]
        avg_return = np.mean(returns)

        wins = [r for r in returns if r > 0]
        losses = [r for r in returns if r < 0]

        avg_win = np.mean(wins) if wins else 0
        avg_loss = np.mean(losses) if losses else 0

        # Profit factor
        total_wins = sum(wins)
        total_losses = abs(sum(losses))
        profit_factor = total_wins / total_losses if total_losses > 0 else float('inf')

        # Drawdown
        cumulative_returns = np.cumprod(1 + np.array(returns))
        peak = np.maximum.accumulate(cumulative_returns)
        drawdown = (cumulative_returns - peak) / peak
        max_drawdown = abs(np.min(drawdown))

        # Risk metrics
        total_return = cumulative_returns[-1] - 1
        volatility = np.std(returns) * np.sqrt(252)  # Annualized
        sharpe_ratio = avg_return / volatility if volatility > 0 else 0

        # Sortino ratio (downside deviation)
        downside_returns = [r for r in returns if r < 0]
        downside_deviation = np.std(downside_returns) * np.sqrt(252) if downside_returns else 0
        sortino_ratio = avg_return / downside_deviation if downside_deviation > 0 else 0

        # Calmar ratio
        annualized_return = (1 + total_return) ** (252 / len(trades)) - 1
        calmar_ratio = annualized_return / max_drawdown if max_drawdown > 0 else 0

        # Value at Risk
        var_95 = np.percentile(returns, 5)

        # Hit ratio (same as win rate)
        hit_ratio = win_rate

        # Holding period
        holding_periods = []
        for trade in trades:
            entry = pd.to_datetime(trade['entry_time'])
            exit = pd.to_datetime(trade['exit_time'])
            holding_periods.append((exit - entry).total_seconds() / 3600)
        avg_holding_period = np.mean(holding_periods) if holding_periods else 0

        # Best and worst trades
        best_trade = max(returns) if returns else 0
        worst_trade = min(returns) if returns else 0

        # Trades per day
        time_span = (pd.to_datetime(trades[-1]['exit_time']) -
                    pd.to_datetime(trades[0]['entry_time'])).total_seconds() / 86400
        trades_per_day = total_trades / time_span if time_span > 0 else 0

        # Expectancy
        expectancy = (win_rate * avg_win) - ((1 - win_rate) * abs(avg_loss))

        return BacktestResult(
            metric_name=metric_name,
            symbol=trades[0].get('symbol', 'UNKNOWN'),
            total_signals=total_trades,
            winning_signals=winning_trades,
            losing_signals=losing_trades,
            win_rate=win_rate,
            avg_return=avg_return,
            avg_win=avg_win,
            avg_loss=avg_loss,
            profit_factor=profit_factor,
            max_drawdown=max_drawdown,
            sharpe_ratio=sharpe_ratio,
            sortino_ratio=sortino_ratio,
            calmar_ratio=calmar_ratio,
            total_return=total_return,
            annualized_return=annualized_return,
            volatility=volatility,
            var_95=var_95,
            hit_ratio=hit_ratio,
            avg_holding_period=avg_holding_period,
            best_trade=best_trade,
            worst_trade=worst_trade,
            trades_per_day=trades_per_day,
            expectancy=expectancy
        )

    def _empty_result(self, metric_name: str) -> BacktestResult:
        """Return empty result for no trades"""
        return BacktestResult(
            metric_name=metric_name,
            symbol='UNKNOWN',
            total_signals=0,
            winning_signals=0,
            losing_signals=0,
            win_rate=0,
            avg_return=0,
            avg_win=0,
            avg_loss=0,
            profit_factor=0,
            max_drawdown=0,
            sharpe_ratio=0,
            sortino_ratio=0,
            calmar_ratio=0,
            total_return=0,
            annualized_return=0,
            volatility=0,
            var_95=0,
            hit_ratio=0,
            avg_holding_period=0,
            best_trade=0,
            worst_trade=0,
            trades_per_day=0,
            expectancy=0
        )

    async def optimize_parameters(self,
                                metric_data: List[Dict[str, Any]],
                                price_data: List[Dict[str, Any]],
                                metric_name: str) -> Dict[str, Any]:
        """
        Optimize parameters for a metric

        Args:
            metric_data: List of metric readings
            price_data: List of price data
            metric_name: Name of the metric

        Returns:
            Best parameters and results
        """
        logger.info(f"Optimizing parameters for {metric_name}")

        # Parameter grid
        thresholds = [0.3, 0.4, 0.5, 0.6, 0.7]
        holding_periods = [0.5, 1, 2, 4, 8]  # hours
        stop_losses = [0.01, 0.015, 0.02, 0.025, 0.03]
        take_profits = [0.02, 0.025, 0.03, 0.04, 0.05]

        best_result = None
        best_params = {}
        best_sharpe = -float('inf')

        # Grid search
        for threshold in thresholds:
            for holding_period in holding_periods:
                for stop_loss in stop_losses:
                    for take_profit in take_profits:
                        result = await self.backtest_metric(
                            metric_data, price_data, metric_name,
                            threshold, holding_period, stop_loss, take_profit
                        )

                        if result.sharpe_ratio > best_sharpe:
                            best_sharpe = result.sharpe_ratio
                            best_result = result
                            best_params = {
                                'signal_threshold': threshold,
                                'holding_period_hours': holding_period,
                                'stop_loss': stop_loss,
                                'take_profit': take_profit
                            }

        return {
            'best_params': best_params,
            'best_result': best_result,
            'optimization_summary': {
                'total_combinations': len(thresholds) * len(holding_periods) *
                                   len(stop_losses) * len(take_profits),
                'best_sharpe_ratio': best_sharpe
            }
        }

    def generate_report(self, results: List[BacktestResult]) -> str:
        """Generate backtest report"""
        report = ["# Metric Backtest Report\n"]
        report.append(f"Generated: {datetime.now().isoformat()}\n")

        # Summary table
        report.append("## Summary\n")
        report.append("| Metric | Win Rate | Sharpe | Profit Factor | Total Return |")
        report.append("|--------|----------|--------|---------------|--------------|")

        for result in results:
            report.append(
                f"| {result.metric_name} | "
                f"{result.win_rate:.2%} | "
                f"{result.sharpe_ratio:.2f} | "
                f"{result.profit_factor:.2f} | "
                f"{result.total_return:.2%} |"
            )

        # Detailed results
        report.append("\n## Detailed Results\n")
        for result in results:
            report.append(f"\n### {result.metric_name}\n")
            report.append(f"- **Total Signals**: {result.total_signals}")
            report.append(f"- **Win Rate**: {result.win_rate:.2%}")
            report.append(f"- **Average Return**: {result.avg_return:.2%}")
            report.append(f"- **Sharpe Ratio**: {result.sharpe_ratio:.2f}")
            report.append(f"- **Max Drawdown**: {result.max_drawdown:.2%}")
            report.append(f"- **Profit Factor**: {result.profit_factor:.2f}")
            report.append(f"- **Expectancy**: {result.expectancy:.4f}")

        return "\n".join(report)

    async def save_results(self, results: List[BacktestResult],
                          filepath: str = "backtest_results.json"):
        """Save backtest results to file"""
        data = {
            'timestamp': datetime.now().isoformat(),
            'results': [asdict(r) for r in results]
        }

        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)

        logger.info(f"Results saved to {filepath}")


# Example usage
async def run_metric_backtests():
    """Example of running backtests for multiple metrics"""
    backtester = MetricBacktester()

    # Load historical data
    # This would be replaced with actual data loading
    metric_data = []  # Load metric signals
    price_data = []   # Load price data

    # Test different metrics
    metrics = ['microprice_divergence', 'book_gradient', 'momentum', 'volume_profile']
    results = []

    for metric in metrics:
        result = await backtester.backtest_metric(
            metric_data, price_data, metric
        )
        results.append(result)

        # Optimize parameters
        optimization = await backtester.optimize_parameters(
            metric_data, price_data, metric
        )
        logger.info(f"Optimal params for {metric}: {optimization['best_params']}")

    # Generate report
    report = backtester.generate_report(results)
    print(report)

    # Save results
    await backtester.save_results(results)

    return results
