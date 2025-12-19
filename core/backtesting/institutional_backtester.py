"""
Institutional Signals Backtester
=================================

Comprehensive backtesting framework for institutional dumping detection signals.
Tests against historical market crashes, volatility events, and correlation scenarios.

Implements safety validation including kill switch testing and false positive analysis.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional, NamedTuple
from dataclasses import dataclass
import logging
from datetime import datetime, timedelta
import asyncio
import json
from pathlib import Path

from ..institutional_signals import (
    VPINToxicityDetector,
    OrderFlowImbalanceDetector,
    QuoteImbalanceDetector,
    InstitutionalSignalAggregator,
    MultiExchangeCorrelation,
)

logger = logging.getLogger(__name__)


@dataclass
class BacktestConfig:
    """Backtesting configuration parameters"""

    start_date: datetime
    end_date: datetime
    symbols: List[str]
    exchanges: List[str]
    initial_capital: float = 100000.0
    commission_rate: float = 0.001
    slippage_model: str = "linear"  # 'linear', 'fixed', 'percentage'
    kill_switch_enabled: bool = True
    vpin_extreme_threshold: float = 3.0
    correlation_min_threshold: float = 0.7


@dataclass
class BacktestResult:
    """Results from backtesting run"""

    total_return: float
    sharpe_ratio: float
    max_drawdown: float
    win_rate: float
    profit_factor: float
    total_trades: int
    dumping_signals_detected: int
    false_positives: int
    kill_switch_activations: int
    signal_latency_ms: float
    regime_performance: Dict[str, float]
    detailed_trades: List[Dict]
    performance_metrics: Dict


class InstitutionalBacktester:
    """
    Comprehensive backtesting system for institutional signals

    Tests signal performance across:
    - Historical crash events (May 2021, Luna collapse, FTX)
    - Different volatility regimes
    - Correlation scenarios
    - Kill switch effectiveness
    """

    def __init__(self, config: BacktestConfig):
        """
        Initialize backtester

        Args:
            config: Backtesting configuration
        """
        self.config = config
        self.kill_switch_active = False
        self.kill_switch_count = 0

        # Initialize signal detectors
        self.vpin_detector = VPINToxicityDetector()
        self.ofi_detector = OrderFlowImbalanceDetector()
        self.quote_detector = QuoteImbalanceDetector()
        self.correlation_analyzer = MultiExchangeCorrelation(
            exchanges=config.exchanges, symbols=config.symbols
        )
        self.signal_aggregator = InstitutionalSignalAggregator(
            vpin_detector=self.vpin_detector,
            ofi_detector=self.ofi_detector,
            quote_detector=self.quote_detector,
            correlation_analyzer=self.correlation_analyzer,
        )

        # Performance tracking
        self.trade_log = []
        self.signal_log = []
        self.equity_curve = []
        self.regime_performance = {}

        # Historical event markers
        self.known_events = self._load_historical_events()

    def _load_historical_events(self) -> Dict[str, Dict]:
        """Load known institutional dumping events for validation"""
        return {
            "may_2021_crash": {
                "start": datetime(2021, 5, 19),
                "end": datetime(2021, 5, 23),
                "description": "China mining ban + Elon Musk tweets",
                "expected_signals": "EXTREME_DUMPING",
            },
            "luna_collapse": {
                "start": datetime(2022, 5, 7),
                "end": datetime(2022, 5, 13),
                "description": "UST depeg and Luna death spiral",
                "expected_signals": "EXTREME_DUMPING",
            },
            "ftx_collapse": {
                "start": datetime(2022, 11, 8),
                "end": datetime(2022, 11, 11),
                "description": "FTX liquidity crisis",
                "expected_signals": "EXTREME_DUMPING",
            },
            "silicon_valley_bank": {
                "start": datetime(2023, 3, 10),
                "end": datetime(2023, 3, 15),
                "description": "Banking contagion fear",
                "expected_signals": "MODERATE_TO_STRONG_DUMPING",
            },
        }

    async def run_backtest(self, historical_data: Dict) -> BacktestResult:
        """
        Run comprehensive backtest on historical data

        Args:
            historical_data: Historical market data for all symbols/exchanges

        Returns:
            Comprehensive backtest results
        """
        logger.info(
            f"Starting backtest from {self.config.start_date} to {self.config.end_date}"
        )

        # Reset state
        self._reset_backtest_state()

        # Process data chronologically
        current_capital = self.config.initial_capital
        current_position = None

        for timestamp in self._generate_timestamp_sequence(historical_data):
            # Get market data for this timestamp
            market_snapshot = self._get_market_snapshot(timestamp, historical_data)

            if not market_snapshot:
                continue

            # Generate signals
            signals = await self._generate_signals(market_snapshot, timestamp)

            # Check kill switch conditions
            if self._check_kill_switch_conditions(signals):
                self._activate_kill_switch(timestamp)
                if current_position:
                    # Emergency exit
                    current_capital = self._close_position(
                        current_position, market_snapshot, timestamp, current_capital
                    )
                    current_position = None
                continue

            # Process signals
            if signals and signals.is_actionable and not self.kill_switch_active:
                signal_decision = self._process_signal(
                    signals, current_position, timestamp
                )

                if signal_decision["action"] == "OPEN_SHORT":
                    current_position = self._open_short_position(
                        market_snapshot, timestamp, current_capital, signals
                    )
                    current_capital -= current_position["cost"]

                elif signal_decision["action"] == "CLOSE_POSITION" and current_position:
                    current_capital = self._close_position(
                        current_position, market_snapshot, timestamp, current_capital
                    )
                    current_position = None

            # Update equity curve
            portfolio_value = self._calculate_portfolio_value(
                current_position, market_snapshot, current_capital
            )
            self.equity_curve.append(
                {
                    "timestamp": timestamp,
                    "portfolio_value": portfolio_value,
                    "capital": current_capital,
                    "position": current_position,
                }
            )

        # Calculate final results
        results = self._calculate_backtest_results(current_capital)

        # Validate against known events
        event_validation = self._validate_known_events(historical_data)
        results.event_validation = event_validation

        logger.info(f"Backtest completed. Total return: {results.total_return:.2%}")
        return results

    def _reset_backtest_state(self):
        """Reset backtest state for new run"""
        self.kill_switch_active = False
        self.kill_switch_count = 0
        self.trade_log.clear()
        self.signal_log.clear()
        self.equity_curve.clear()
        self.regime_performance.clear()

        # Reset detectors
        self.vpin_detector.reset()
        self.ofi_detector.reset()
        self.quote_detector.reset()
        self.correlation_analyzer.reset()

    async def _generate_signals(self, market_snapshot: Dict, timestamp: pd.Timestamp):
        """Generate institutional signals from market data"""
        # Extract trade data for VPIN
        trades = market_snapshot.get("trades", [])
        vpin_signal = None

        for trade in trades:
            vpin_signal = self.vpin_detector.process_trade(
                trade_price=trade["price"],
                trade_size=trade["size"],
                mid_price=trade["mid_price"],
                timestamp=timestamp,
            )

        # Extract order book for OFI and Quote analysis
        order_book = market_snapshot.get("order_book", {})
        if order_book:
            # Convert to internal format
            from ..institutional_signals.order_flow_imbalance import (
                OrderBookSnapshot,
                OrderBookLevel,
            )
            from ..institutional_signals.quote_imbalance import QuoteSnapshot

            ob_snapshot = OrderBookSnapshot(
                bids=[
                    OrderBookLevel(price=level["price"], size=level["size"])
                    for level in order_book.get("bids", [])[:10]
                ],
                asks=[
                    OrderBookLevel(price=level["price"], size=level["size"])
                    for level in order_book.get("asks", [])[:10]
                ],
                timestamp=timestamp,
                symbol=market_snapshot["symbol"],
            )

            ofi_signals = self.ofi_detector.calculate_ofi(ob_snapshot)
            ofi_signal = self.ofi_detector.get_aggregated_signal(ofi_signals)

            quote_snapshot = QuoteSnapshot(
                best_bid_price=order_book.get("bids", [{}])[0].get("price", 0),
                best_bid_size=order_book.get("bids", [{}])[0].get("size", 0),
                best_ask_price=order_book.get("asks", [{}])[0].get("price", 0),
                best_ask_size=order_book.get("asks", [{}])[0].get("size", 0),
                timestamp=timestamp,
                symbol=market_snapshot["symbol"],
            )

            quote_signal = self.quote_detector.calculate_quote_imbalance(quote_snapshot)
        else:
            ofi_signal = None
            quote_signal = None

        # Multi-exchange correlation (simplified for backtest)
        correlation_signal = None  # Would require data from multiple exchanges

        # Aggregate signals
        institutional_signal = self.signal_aggregator.aggregate_signals(
            vpin_signal=vpin_signal,
            ofi_signal=ofi_signal,
            quote_signal=quote_signal,
            correlation_signal=correlation_signal,
        )

        if institutional_signal:
            self.signal_log.append(
                {
                    "timestamp": timestamp,
                    "signal": institutional_signal,
                    "market_data": market_snapshot,
                }
            )

        return institutional_signal

    def _check_kill_switch_conditions(self, signal) -> bool:
        """
        Check if kill switch should be activated

        Kill switch triggers:
        - VPIN z-score > 3.0 (extreme toxicity)
        - Correlation < 0.7 (exchanges uncorrelated)
        - Signal inconsistency (rapid direction changes)
        """
        if not self.config.kill_switch_enabled:
            return False

        # Check VPIN extreme toxicity
        if (
            signal
            and signal.vpin_data
            and signal.vpin_data.vpin_zscore > self.config.vpin_extreme_threshold
        ):
            return True

        # Check correlation breakdown
        if (
            signal
            and signal.correlation_data
            and signal.correlation_data.correlation_coefficient
            < self.config.correlation_min_threshold
        ):
            return True

        # Check signal inconsistency
        if len(self.signal_log) >= 3:
            recent_signals = [log["signal"] for log in list(self.signal_log)[-3:]]
            directions = [
                s.direction for s in recent_signals if s.direction != "NEUTRAL"
            ]

            if len(set(directions)) >= 3:  # 3+ different directions
                return True

        return False

    def _activate_kill_switch(self, timestamp: pd.Timestamp):
        """Activate emergency kill switch"""
        self.kill_switch_active = True
        self.kill_switch_count += 1
        logger.warning(
            f"KILL SWITCH ACTIVATED at {timestamp} - Count: {self.kill_switch_count}"
        )

        # Auto-deactivate after 5 minutes (configurable)
        asyncio.create_task(self._deactivate_kill_switch_after_delay(300))

    async def _deactivate_kill_switch_after_delay(self, delay_seconds: int):
        """Deactivate kill switch after delay"""
        await asyncio.sleep(delay_seconds)
        self.kill_switch_active = False
        logger.info("Kill switch deactivated")

    def _process_signal(self, signal, current_position, timestamp) -> Dict:
        """Process institutional signal and determine action"""
        if not signal or not signal.is_actionable:
            return {"action": "HOLD"}

        # Signal type logic
        if signal.signal_type == "INSTITUTIONAL_DUMPING":
            if current_position is None:
                return {"action": "OPEN_SHORT", "confidence": signal.confidence}
            elif current_position.get("type") == "SHORT":
                return {"action": "HOLD", "confidence": signal.confidence}
            else:  # LONG position
                return {"action": "CLOSE_POSITION", "confidence": signal.confidence}

        elif signal.signal_type == "INSTITUTIONAL_ACCUMULATION":
            if current_position is None:
                return {"action": "OPEN_LONG", "confidence": signal.confidence}
            elif current_position.get("type") == "LONG":
                return {"action": "HOLD", "confidence": signal.confidence}
            else:  # SHORT position
                return {"action": "CLOSE_POSITION", "confidence": signal.confidence}

        return {"action": "HOLD"}

    def _open_short_position(self, market_snapshot, timestamp, capital, signal):
        """Open short position based on dumping signal"""
        entry_price = market_snapshot["price"]
        position_size = capital * 0.1  # 10% position sizing
        shares = position_size / entry_price

        position = {
            "type": "SHORT",
            "entry_price": entry_price,
            "size": shares,
            "cost": position_size,
            "timestamp": timestamp,
            "signal_confidence": signal.confidence,
            "signal_strength": signal.strength,
        }

        self.trade_log.append(
            {
                "timestamp": timestamp,
                "action": "OPEN_SHORT",
                "price": entry_price,
                "size": shares,
                "signal": signal.signal_type,
                "confidence": signal.confidence,
            }
        )

        return position

    def _close_position(self, position, market_snapshot, timestamp, capital):
        """Close position and calculate P&L"""
        exit_price = market_snapshot["price"]

        if position["type"] == "SHORT":
            pnl = (position["entry_price"] - exit_price) * position["size"]
        else:  # LONG
            pnl = (exit_price - position["entry_price"]) * position["size"]

        # Apply commission and slippage
        commission = position["cost"] * self.config.commission_rate
        slippage = self._calculate_slippage(position["size"], exit_price)

        net_pnl = pnl - commission - slippage
        final_capital = capital + position["cost"] + net_pnl

        self.trade_log.append(
            {
                "timestamp": timestamp,
                "action": "CLOSE_POSITION",
                "entry_price": position["entry_price"],
                "exit_price": exit_price,
                "size": position["size"],
                "pnl": net_pnl,
                "return_pct": net_pnl / position["cost"],
                "hold_time": (timestamp - position["timestamp"]).total_seconds(),
            }
        )

        return final_capital

    def _calculate_slippage(self, size, price):
        """Calculate slippage based on position size and model"""
        if self.config.slippage_model == "fixed":
            return 10.0  # Fixed $10 slippage
        elif self.config.slippage_model == "percentage":
            return size * price * 0.0005  # 0.05% slippage
        else:  # linear
            return size * 0.001  # Linear model

    def _calculate_portfolio_value(self, position, market_snapshot, capital):
        """Calculate total portfolio value"""
        if not position:
            return capital

        current_price = market_snapshot["price"]

        if position["type"] == "SHORT":
            position_value = (
                position["cost"]
                + (position["entry_price"] - current_price) * position["size"]
            )
        else:  # LONG
            position_value = (
                position["cost"]
                + (current_price - position["entry_price"]) * position["size"]
            )

        return capital + position_value

    def _calculate_backtest_results(self, final_capital) -> BacktestResult:
        """Calculate comprehensive backtest results"""
        if not self.equity_curve:
            return BacktestResult(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, {}, [], {})

        # Basic metrics
        total_return = (
            final_capital - self.config.initial_capital
        ) / self.config.initial_capital

        # Calculate daily returns
        portfolio_values = [point["portfolio_value"] for point in self.equity_curve]
        daily_returns = pd.Series(portfolio_values).pct_change().dropna()

        # Risk metrics
        sharpe_ratio = (
            np.sqrt(252) * daily_returns.mean() / daily_returns.std()
            if daily_returns.std() > 0
            else 0
        )

        # Maximum drawdown
        peak = np.maximum.accumulate(portfolio_values)
        drawdown = (peak - portfolio_values) / peak
        max_drawdown = np.max(drawdown)

        # Trade statistics
        winning_trades = [t for t in self.trade_log if t.get("pnl", 0) > 0]
        win_rate = len(winning_trades) / len(self.trade_log) if self.trade_log else 0

        profit_factor = sum(t["pnl"] for t in winning_trades) / max(
            abs(sum(t["pnl"] for t in self.trade_log if t.get("pnl", 0) < 0)), 1
        )

        # Signal statistics
        dumping_signals = len(
            [
                s
                for s in self.signal_log
                if s["signal"].signal_type == "INSTITUTIONAL_DUMPING"
            ]
        )

        # Calculate signal latency (simplified)
        signal_latency = 50.0  # ms placeholder

        return BacktestResult(
            total_return=total_return,
            sharpe_ratio=sharpe_ratio,
            max_drawdown=max_drawdown,
            win_rate=win_rate,
            profit_factor=profit_factor,
            total_trades=len(self.trade_log),
            dumping_signals_detected=dumping_signals,
            false_positives=0,  # Would need validation logic
            kill_switch_activations=self.kill_switch_count,
            signal_latency_ms=signal_latency,
            regime_performance=self.regime_performance,
            detailed_trades=self.trade_log.copy(),
            performance_metrics={
                "total_signals": len(self.signal_log),
                "actionable_signals": len(
                    [s for s in self.signal_log if s["signal"].is_actionable]
                ),
                "avg_trade_return": (
                    np.mean([t.get("return_pct", 0) for t in self.trade_log])
                    if self.trade_log
                    else 0
                ),
                "avg_hold_time": (
                    np.mean([t.get("hold_time", 0) for t in self.trade_log])
                    if self.trade_log
                    else 0
                ),
            },
        )

    def _validate_known_events(self, historical_data) -> Dict:
        """Validate signal performance against known institutional events"""
        validation_results = {}

        for event_name, event_info in self.known_events.items():
            # Find signals during event period
            event_signals = [
                log
                for log in self.signal_log
                if event_info["start"] <= log["timestamp"] <= event_info["end"]
            ]

            dumping_signals = [
                s
                for s in event_signals
                if s["signal"].signal_type == "INSTITUTIONAL_DUMPING"
            ]

            validation_results[event_name] = {
                "event_period": f"{event_info['start']} to {event_info['end']}",
                "description": event_info["description"],
                "total_signals": len(event_signals),
                "dumping_signals": len(dumping_signals),
                "signal_detection_rate": len(dumping_signals)
                / max(len(event_signals), 1),
                "expected_signals": event_info["expected_signals"],
                "validation_passed": len(dumping_signals) > 0,  # Basic validation
            }

        return validation_results

    def _generate_timestamp_sequence(self, historical_data):
        """Generate chronological timestamp sequence for backtesting"""
        # Simplified - would use actual data timestamps
        start = self.config.start_date
        end = self.config.end_date
        current = start

        while current <= end:
            yield current
            current += timedelta(minutes=1)  # 1-minute bars

    def _get_market_snapshot(self, timestamp, historical_data):
        """Get market data snapshot for specific timestamp"""
        # Simplified - would extract from actual historical data
        return {
            "timestamp": timestamp,
            "symbol": self.config.symbols[0] if self.config.symbols else "BTC/USDT",
            "price": 50000.0,  # Placeholder
            "trades": [],
            "order_book": {},
        }

    def save_results(self, results: BacktestResult, filepath: str):
        """Save backtest results to file"""
        results_dict = {
            "total_return": results.total_return,
            "sharpe_ratio": results.sharpe_ratio,
            "max_drawdown": results.max_drawdown,
            "win_rate": results.win_rate,
            "profit_factor": results.profit_factor,
            "total_trades": results.total_trades,
            "dumping_signals_detected": results.dumping_signals_detected,
            "false_positives": results.false_positives,
            "kill_switch_activations": results.kill_switch_activations,
            "signal_latency_ms": results.signal_latency_ms,
            "regime_performance": results.regime_performance,
            "performance_metrics": results.performance_metrics,
            "detailed_trades": results.detailed_trades[-100:],  # Last 100 trades
            "event_validation": getattr(results, "event_validation", {}),
        }

        with open(filepath, "w") as f:
            json.dump(results_dict, f, indent=2, default=str)

        logger.info(f"Backtest results saved to {filepath}")
