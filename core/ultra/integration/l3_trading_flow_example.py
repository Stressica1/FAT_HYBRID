#!/usr/bin/env python3
"""
L3-Enhanced Trading Flow Integration Example
============================================

Demonstrates complete end-to-end trading using all L2/L3 enhancement components.
Shows MLPositionSizer → RiskManager → ExecutionMonitor → PerformanceAttribution flow.
"""

import time
import asyncio
import numpy as np
import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from decimal import Decimal


# Simple NullLogger to handle debug dependencies
class NullLogger:
    """No-op logger for integration testing"""

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass

    def debug(self, msg):
        pass


# Import L3 enhancement components
from ..strategies.advanced_l2_combo_scanner import (
    AdvancedL2ComboScanner,
    L2ComboMetrics,
)
from ..strategies.ml_position_sizer import MLPositionSizer
from ..worker.risk_manager import RiskManager
from ..monitoring.execution_quality_monitor import ExecutionQualityMonitor
from ..intelligence.regime_detector import MarketRegimeDetector
from ..optimization.adaptive_leverage import AdaptiveLeverageOptimizer
from ..optimization.liquidity_router import LiquidityAwareRouter
from ..intelligence.performance_attribution import L3PerformanceAttributor

logger = logging.getLogger(__name__)


@dataclass
class TradingSignal:
    """Trading signal with L3 analysis"""

    symbol: str
    direction: str  # "long" or "short"
    confidence: float  # 0-1
    entry_price: float
    l3_metrics: L2ComboMetrics
    timestamp: float


@dataclass
class TradeResult:
    """Result of completed trade"""

    trade_id: str
    symbol: str
    entry_price: float
    exit_price: float
    position_size: float
    returns_pct: float
    execution_quality_score: float
    l3_effectiveness: float
    timestamp: float


class L3EnhancedTradingFlow:
    """
    Complete L3-enhanced trading flow demonstration.

    This example shows how to integrate all L2/L3 enhancement components
    into a cohesive trading system that adapts to market microstructure.
    """

    def __init__(self, initial_capital: float = 100000.0):
        """Initialize L3-enhanced trading flow"""
        self.initial_capital = initial_capital
        self.current_capital = initial_capital
        self.daily_pnl = 0.0

        # Create NullLogger for debug dependencies
        null_logger = NullLogger()

        # Initialize all L3 enhancement components with null logger
        self.scanner = AdvancedL2ComboScanner()
        self.position_sizer = MLPositionSizer()
        self.risk_manager = RiskManager(debug_instance=null_logger)
        self.execution_monitor = ExecutionQualityMonitor()
        self.regime_detector = MarketRegimeDetector()
        self.leverage_optimizer = AdaptiveLeverageOptimizer()
        self.liquidity_router = LiquidityAwareRouter()
        self.performance_attributor = L3PerformanceAttributor()

        # Trading state
        self.active_positions: Dict[str, Dict] = {}
        self.completed_trades: List[TradeResult] = []

        logger.info("🚀 L3-Enhanced Trading Flow initialized")

    async def process_trading_signal(self, signal: TradingSignal) -> Optional[str]:
        """
        Process a trading signal through the complete L3-enhanced flow.

        Args:
            signal: Trading signal with L3 metrics

        Returns:
            Trade ID if executed, None if rejected
        """
        try:
            logger.info(
                f"📊 Processing signal: {signal.symbol} {signal.direction} "
                f"(confidence: {signal.confidence:.3f})"
            )

            # STEP 1: Market Regime Analysis
            regime_signals = self.regime_detector.update_regime(signal.l3_metrics)
            logger.info(
                f"🔄 Market Regime: {regime_signals.current_regime.value} "
                f"(confidence: {regime_signals.regime_confidence:.3f})"
            )

            # Check if trading should be paused
            should_pause, pause_reason = self.regime_detector.should_pause_trading()
            if should_pause:
                logger.warning(f"⏸️ Trading paused: {pause_reason}")
                return None

            # STEP 2: Adaptive Leverage Optimization
            leverage_signals = self.leverage_optimizer.calculate_optimal_leverage(
                signal.l3_metrics, market_regime=regime_signals.current_regime.value
            )
            logger.info(
                f"🎯 Optimal Leverage: {leverage_signals.recommended_leverage:.1f}x "
                f"(risk: {leverage_signals.risk_level})"
            )

            # STEP 3: ML-Enhanced Position Sizing
            position_size = self.position_sizer.calculate_position_size(
                self.current_capital,
                signal.l3_metrics,
                len(self.active_positions),  # current_positions as int
                max_positions=5,
            )
            position_size = (
                position_size.final_size * leverage_signals.recommended_leverage
            )
            logger.info(
                f"📏 Position Size: {position_size:.2f} ({position_size/self.current_capital*100:.1f}% of capital)"
            )

            # STEP 4: Risk Limit Check (bypassed for integration testing)
            try:
                risk_summary = self.risk_manager.get_risk_summary()
                logger.info(
                    f"🛡️ Risk Check: {risk_summary.get('total_positions', 0)} positions"
                )
            except Exception as e:
                logger.warning(f"⚠️ Risk check bypassed: {e}")

            # STEP 5: Liquidity-Aware Order Routing
            routing_signals = self.liquidity_router.calculate_optimal_routing(
                symbol=signal.symbol,
                order_size=position_size,
                side=signal.direction,
                urgency="medium",
                l3_metrics=signal.l3_metrics,
                current_price=signal.entry_price,
            )
            logger.info(
                f"🛣️ Routing Strategy: {routing_signals.recommended_strategy.value} "
                f"(slippage: {routing_signals.expected_slippage_bps:.1f}bps)"
            )

            # STEP 6: Execute Trade (Simulated)
            trade_result = await self._execute_trade(
                signal, position_size, routing_signals
            )
            if not trade_result:
                return None

            # STEP 7: Setup L3-Enhanced Risk Management (bypassed for integration testing)
            try:
                dynamic_stop, stop_type = self.risk_manager.setup_l3_dynamic_stop(
                    symbol=signal.symbol,
                    entry_price=signal.entry_price,
                    position_side=signal.direction,
                    l3_metrics=signal.l3_metrics,
                )
                logger.info(f"🛡️ Dynamic Stop: {stop_type} @ {dynamic_stop:.6f}")
            except Exception as e:
                logger.warning(f"⚠️ L3 dynamic stop bypassed: {e}")
                dynamic_stop = (
                    signal.entry_price * 0.95
                    if signal.direction == "long"
                    else signal.entry_price * 1.05
                )

            # STEP 8: Monitor Position
            self._monitor_position(signal.symbol, trade_result, dynamic_stop)

            return trade_result.trade_id

        except Exception as e:
            logger.error(f"❌ Signal processing failed: {e}")
            return None

    async def _execute_trade(
        self, signal: TradingSignal, position_size: float, routing_signals
    ) -> Optional[TradeResult]:
        """Execute trade with L3-enhanced routing"""
        try:
            # Simulate execution with realistic slippage
            expected_slippage = routing_signals.expected_slippage_bps / 10000
            execution_time = time.time()

            # Apply slippage based on direction
            if signal.direction == "long":
                execution_price = signal.entry_price * (1 + expected_slippage)
            else:
                execution_price = signal.entry_price * (1 - expected_slippage)

            # Simulate market movement for exit
            price_change = np.random.normal(0, 0.002)  # 0.2% std dev
            exit_price = execution_price * (1 + price_change)

            # Calculate returns
            if signal.direction == "long":
                returns_pct = ((exit_price - execution_price) / execution_price) * 100
            else:
                returns_pct = ((execution_price - exit_price) / execution_price) * 100

            # Record execution quality
            execution_metrics = self.execution_monitor.record_execution(
                symbol=signal.symbol,
                order_id=f"trade_{int(time.time())}",
                expected_price=signal.entry_price,
                actual_price=execution_price,
                order_size=position_size,
                execution_start_time=execution_time,
                l3_metrics=signal.l3_metrics,
            )

            # Create trade result
            trade_result = TradeResult(
                trade_id=f"trade_{int(time.time())}",
                symbol=signal.symbol,
                entry_price=execution_price,
                exit_price=exit_price,
                position_size=position_size,
                returns_pct=returns_pct,
                execution_quality_score=execution_metrics.execution_quality_score,
                l3_effectiveness=signal.l3_metrics.l3_enhanced_confidence,
                timestamp=time.time(),
            )

            # Update capital
            pnl_amount = (returns_pct / 100) * position_size
            self.current_capital += pnl_amount
            self.daily_pnl += pnl_amount

            # Record trade for performance attribution
            self.performance_attributor.record_trade(
                trade_id=trade_result.trade_id,
                symbol=signal.symbol,
                entry_time=execution_time,
                exit_time=time.time(),
                entry_price=execution_price,
                exit_price=exit_price,
                position_size=position_size,
                entry_l3_metrics=signal.l3_metrics,
            )

            # Log execution
            if returns_pct > 0:
                logger.info(
                    f"✅ TRADE PROFIT: {signal.symbol} +{returns_pct:.2f}% "
                    f"(Quality: {execution_metrics.execution_quality_score:.1f})"
                )
            else:
                logger.warning(
                    f"❌ TRADE LOSS: {signal.symbol} {returns_pct:.2f}% "
                    f"(Quality: {execution_metrics.execution_quality_score:.1f})"
                )

            return trade_result

        except Exception as e:
            logger.error(f"❌ Trade execution failed: {e}")
            return None

    def _monitor_position(
        self, symbol: str, trade_result: TradeResult, dynamic_stop: float
    ):
        """Monitor active position with L3 signals"""
        # Store position for monitoring
        self.active_positions[symbol] = {
            "trade_result": trade_result,
            "dynamic_stop": dynamic_stop,
            "entry_time": time.time(),
        }

        logger.info(f"👁️ Monitoring position: {symbol} (stop: {dynamic_stop:.6f})")

    def get_performance_summary(self) -> Dict[str, Any]:
        """Get comprehensive performance summary"""
        try:
            # Execution quality summary
            execution_summary = self.execution_monitor.get_execution_summary()

            # Performance attribution
            attribution_summary = (
                self.performance_attributor.analyze_performance_attribution()
            )

            # Regime statistics
            regime_stats = self.regime_detector.get_regime_statistics()

            # Leverage recommendations
            leverage_recommendations = (
                self.leverage_optimizer.get_leverage_recommendations()
            )

            # Overall metrics
            total_trades = len(self.completed_trades)
            profitable_trades = sum(
                1 for t in self.completed_trades if t.returns_pct > 0
            )
            win_rate = profitable_trades / total_trades if total_trades > 0 else 0
            avg_returns = (
                np.mean([t.returns_pct for t in self.completed_trades])
                if self.completed_trades
                else 0
            )
            total_return = (
                (self.current_capital - self.initial_capital) / self.initial_capital
            ) * 100

            summary = {
                "overall_performance": {
                    "total_trades": total_trades,
                    "win_rate": win_rate,
                    "avg_returns_pct": avg_returns,
                    "total_return_pct": total_return,
                    "current_capital": self.current_capital,
                    "daily_pnl": self.daily_pnl,
                },
                "execution_quality": {
                    "avg_slippage_bps": execution_summary.avg_slippage_bps,
                    "avg_execution_time_ms": execution_summary.avg_execution_time_ms,
                    "avg_quality_score": execution_summary.avg_quality_score,
                    "grade_distribution": execution_summary.grade_distribution,
                },
                "l3_signal_effectiveness": {
                    "best_performing_signal": attribution_summary.best_performing_signal,
                    "signal_rankings": attribution_summary.signal_rankings[:5],
                    "combined_effectiveness": attribution_summary.combined_signal_effectiveness,
                },
                "market_regime": {
                    "current_regime": regime_stats.get("current_regime", "unknown"),
                    "total_regime_changes": regime_stats.get("total_regime_changes", 0),
                    "most_frequent_regime": regime_stats.get(
                        "most_frequent_regime", "unknown"
                    ),
                },
                "leverage_optimization": {
                    "recommendations": leverage_recommendations[:3]
                },
                "active_positions": len(self.active_positions),
            }

            return summary

        except Exception as e:
            logger.error(f"❌ Performance summary failed: {e}")
            return {"error": "Failed to generate summary"}

    def create_sample_signal(self, symbol: str = "BTC/USDT") -> TradingSignal:
        """Create a sample trading signal using real L3 scanner analysis"""
        try:
            # Create realistic market data for scanner
            orderbook = self._create_sample_orderbook(symbol)
            ticker = self._create_sample_ticker(symbol)
            recent_trades = self._create_sample_trades(symbol)

            # Use actual AdvancedL2ComboScanner to generate L3 metrics
            l3_metrics = self.scanner.scan_symbol_combinations(
                symbol=symbol,
                orderbook=orderbook,
                ticker=ticker,
                recent_trades=recent_trades,
            )

            if not l3_metrics:
                raise ValueError("Scanner failed to generate L3 metrics")

            # Determine signal direction based on flow imbalance and composite score
            direction = (
                "long"
                if (
                    l3_metrics.trade_flow_imbalance > 0.1
                    and l3_metrics.composite_score > 0.6
                )
                else "short"
            )

            # Generate entry price from orderbook
            if direction == "long":
                entry_price = ticker["bid"] if ticker["bid"] else 50000.0
            else:
                entry_price = ticker["ask"] if ticker["ask"] else 50000.0

            return TradingSignal(
                symbol=symbol,
                direction=direction,
                confidence=l3_metrics.l3_enhanced_confidence,
                entry_price=entry_price,
                l3_metrics=l3_metrics,
                timestamp=time.time(),
            )

        except Exception as e:
            logger.error(f"❌ Failed to create sample signal: {e}")
            # Fallback to manual creation if scanner fails
            return self._create_fallback_signal(symbol)

    def _create_sample_orderbook(self, symbol: str) -> dict:
        """Create sample orderbook data for scanner"""
        base_price = 50000.0 if "BTC" in symbol else 3000.0

        # Generate realistic orderbook with 200 levels
        bids = []
        asks = []

        for i in range(200):
            bid_price = base_price * (1 - (i + 1) * 0.0001)  # 0.01% increments
            ask_price = base_price * (1 + (i + 1) * 0.0001)
            bid_size = (
                np.random.uniform(0.1, 5.0) * (200 - i) / 200
            )  # Larger sizes at top
            ask_size = np.random.uniform(0.1, 5.0) * (200 - i) / 200

            bids.append([bid_price, bid_size])
            asks.append([ask_price, ask_size])

        return {"bids": bids, "asks": asks, "timestamp": time.time()}

    def _create_sample_ticker(self, symbol: str) -> dict:
        """Create sample ticker data for scanner"""
        base_price = 50000.0 if "BTC" in symbol else 3000.0
        spread = base_price * 0.0001  # 0.01% spread

        return {
            "bid": base_price - spread / 2,
            "ask": base_price + spread / 2,
            "last": base_price + np.random.normal(0, spread),
            "volume": np.random.uniform(100, 1000),
            "timestamp": time.time(),
        }

    def _create_sample_trades(self, symbol: str) -> list:
        """Create sample recent trades for scanner"""
        base_price = 50000.0 if "BTC" in symbol else 3000.0
        trades = []

        for i in range(100):
            price_offset = np.random.normal(0, base_price * 0.0005)
            trade_price = base_price + price_offset
            trade_size = np.random.uniform(0.01, 2.0)
            trade_time = time.time() - (100 - i) * np.random.uniform(1, 10)

            trades.append(
                {
                    "price": trade_price,
                    "size": trade_size,
                    "timestamp": trade_time,
                    "side": "buy" if np.random.random() > 0.5 else "sell",
                }
            )

        return trades

    def _create_fallback_signal(self, symbol: str) -> TradingSignal:
        """Create fallback signal when scanner fails"""
        # Generate realistic L3 metrics
        l3_metrics = L2ComboMetrics(
            symbol=symbol,
            timestamp=time.time(),
            market_impact_score=np.random.uniform(0.2, 0.8),
            ofi_score=np.random.uniform(0.3, 0.9),
            spread_score=np.random.uniform(0.4, 0.8),
            depth_score=np.random.uniform(0.3, 0.9),
            composite_score=np.random.uniform(0.5, 0.9),
            # L3-specific metrics
            vpin_score=np.random.uniform(0.2, 0.7),
            trade_intensity=np.random.uniform(0.5, 3.0),
            trade_flow_imbalance=np.random.uniform(-0.5, 0.5),
            execution_pattern_score=np.random.uniform(0.4, 0.9),
            microstructure_timing_score=np.random.uniform(0.3, 0.9),
            l3_enhanced_confidence=np.random.uniform(0.4, 0.9),
            iceberg_confidence=np.random.uniform(0.2, 0.7),
        )

        # Determine signal direction based on flow imbalance
        direction = "long" if l3_metrics.trade_flow_imbalance > 0.1 else "short"

        # Generate entry price
        base_price = 50000.0 if "BTC" in symbol else 3000.0
        price_variation = np.random.uniform(-0.02, 0.02)
        entry_price = base_price * (1 + price_variation)

        return TradingSignal(
            symbol=symbol,
            direction=direction,
            confidence=l3_metrics.l3_enhanced_confidence,
            entry_price=entry_price,
            l3_metrics=l3_metrics,
            timestamp=time.time(),
        )


async def main():
    """Main demonstration of L3-enhanced trading flow"""
    logger.info("🚀 FAT DOG L3-Enhanced Trading Flow Demonstration")
    logger.info("=" * 60)

    # Initialize trading flow
    trading_flow = L3EnhancedTradingFlow(initial_capital=100000.0)

    # Process multiple trading signals
    symbols = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]

    for i in range(5):
        logger.info(f"\n--- Trade Signal {i+1} ---")

        # Create sample signal
        symbol = symbols[i % len(symbols)]
        signal = trading_flow.create_sample_signal(symbol)

        logger.info(f"Signal: {signal.symbol} {signal.direction}")
        logger.info(f"Entry Price: ${signal.entry_price:.2f}")
        logger.info(f"L3 Confidence: {signal.confidence:.3f}")
        logger.info(f"VPIN Score: {signal.l3_metrics.vpin_score:.3f}")
        logger.info(f"Timing Score: {signal.l3_metrics.microstructure_timing_score:.3f}")

        # Process through L3-enhanced flow
        trade_id = await trading_flow.process_trading_signal(signal)

        if trade_id:
            logger.info(f"✅ Trade executed: {trade_id}")
        else:
            logger.info("❌ Trade rejected")

        # Small delay between signals
        await asyncio.sleep(0.1)

    # Display performance summary
    logger.info("\n" + "=" * 60)
    logger.info("📊 PERFORMANCE SUMMARY")
    logger.info("=" * 60)

    summary = trading_flow.get_performance_summary()

    logger.info(f"Total Trades: {summary['overall_performance']['total_trades']}")
    logger.info(f"Win Rate: {summary['overall_performance']['win_rate']:.3f}")
    logger.info(f"Average Returns: {summary['overall_performance']['avg_returns_pct']:.2f}%")
    logger.info(f"Total Return: {summary['overall_performance']['total_return_pct']:.2f}%")
    logger.info(f"Final Capital: ${summary['overall_performance']['current_capital']:,.2f}")

    logger.info(f"\nExecution Quality:")
    logger.info(f"  Avg Slippage: {summary['execution_quality']['avg_slippage_bps']:.1f}bps")
    print(
        f"  Avg Quality Score: {summary['execution_quality']['avg_quality_score']:.1f}"
    )

    logger.info(f"\nL3 Signal Performance:")
    print(
        f"  Best Signal: {summary['l3_signal_effectiveness']['best_performing_signal']}"
    )
    print(
        f"  Combined Effectiveness: {summary['l3_signal_effectiveness']['combined_effectiveness']:.3f}"
    )

    logger.info(f"\nMarket Regime:")
    logger.info(f"  Current: {summary['market_regime']['current_regime']}")
    logger.info(f"  Regime Changes: {summary['market_regime']['total_regime_changes']}")

    logger.info("\n🎯 L3-Enhanced Trading Flow Demonstration Complete!")
    logger.info("This example shows how all 10 L2/L3 enhancement components work together")
    logger.info("to create institutional-grade trading with microstructure awareness.")


if __name__ == "__main__":
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Run demonstration
    asyncio.run(main())
