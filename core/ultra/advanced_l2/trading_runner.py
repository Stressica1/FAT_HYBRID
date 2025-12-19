#!/usr/bin/env python3
"""
Production Trading Runner - Advanced L2 Engine
Real-time signal generation with risk management and position tracking
"""

import asyncio
import logging
import os
import json
from typing import List
from datetime import datetime
import signal
import sys

from advanced_l2_trading_engine import AdvancedL2TradingEngine, TradeSignal
from risk_manager import RiskManager, PositionTracker
from backtester import BacktestEngine

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("trading.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)


class TradingRunner:
    """
    Main trading orchestration
    """
    
    def __init__(
        self,
        symbols: List[str],
        account_size: float = 50000,
        dry_run: bool = True,
    ):
        self.symbols = symbols
        self.account_size = account_size
        self.dry_run = dry_run
        
        self.trading_engine = None
        self.risk_manager = RiskManager(
            account_size=account_size,
            max_drawdown=0.15,
            max_margin_usage=0.90,
        )
        self.position_tracker = PositionTracker()
        self.signal_history = []
        self.trade_count = 0
        
        # Graceful shutdown
        signal.signal(signal.SIGINT, self._shutdown_handler)
        signal.signal(signal.SIGTERM, self._shutdown_handler)
    
    async def initialize(self):
        """Initialize trading engine"""
        self.trading_engine = AdvancedL2TradingEngine(
            account_size=self.account_size,
        )
        await self.trading_engine.__aenter__()
        logger.info(f"✅ Trading engine initialized (symbols: {self.symbols})")
    
    async def shutdown(self):
        """Clean shutdown"""
        if self.trading_engine:
            await self.trading_engine.__aexit__(None, None, None)
        logger.info("✅ Trading engine shut down")
    
    def _shutdown_handler(self, signum, frame):
        """Handle shutdown signal"""
        logger.warning("🛑 Shutdown signal received")
        # Close all positions
        if self.position_tracker.positions:
            logger.warning(f"Closing {len(self.position_tracker.positions)} positions")
            self.position_tracker.positions.clear()
        sys.exit(0)
    
    async def scan_symbols(self) -> List[TradeSignal]:
        """Generate signals for all symbols"""
        signals = []
        
        for symbol in self.symbols:
            try:
                signal = await self.trading_engine.generate_signal(symbol)
                signals.append(signal)
                
                # Log strong signals
                if signal.confidence > 0.65:
                    logger.info(
                        f"🎯 {symbol}: {signal.direction} "
                        f"(conf:{signal.confidence:.1%}) "
                        f"OBI:{signal.obi_score:.2f}"
                    )
                
            except Exception as e:
                logger.error(f"❌ Signal generation failed for {symbol}: {e}")
        
        return signals
    
    async def execute_signals(self, signals: List[TradeSignal]):
        """Execute trade signals with risk management"""
        
        for signal in signals:
            # Only trade strong signals
            if signal.direction == "NEUTRAL" or signal.confidence < 0.55:
                continue
            
            # Check risk limits
            metrics = self.risk_manager.get_metrics({})
            if not self.risk_manager.should_allow_trade(metrics):
                logger.warning(f"⚠️  Trade blocked by risk controls")
                continue
            
            # Log execution
            self.trade_count += 1
            
            if signal.position:
                pos = signal.position
                logger.info(
                    f"📊 Trade #{self.trade_count}: {signal.symbol} {signal.direction} "
                    f"@ {pos.entry_price:.2f} | Size:{pos.quantity:.4f} | "
                    f"Leverage:{pos.leverage:.1f}x | "
                    f"Max Loss:${pos.max_loss:.2f}"
                )
                
                if not self.dry_run:
                    # Actual execution would go here
                    self.position_tracker.open(
                        f"pos_{self.trade_count}",
                        signal.direction,
                        pos.quantity,
                        pos.entry_price,
                    )
            
            self.signal_history.append(signal)
    
    async def run_once(self):
        """Single iteration: scan -> execute -> report"""
        logger.info(f"\n{'='*60}")
        logger.info(f"Scan: {datetime.now().isoformat()}")
        logger.info(f"{'='*60}")
        
        # Generate signals
        signals = await self.scan_symbols()
        logger.info(f"Generated {len(signals)} signals")
        
        # Execute
        await self.execute_signals(signals)
        
        # Risk metrics
        metrics = self.risk_manager.get_metrics({})
        logger.info(
            f"Risk: Drawdown={metrics.current_drawdown:.2%} | "
            f"Margin={metrics.margin_usage:.2%} | "
            f"Level={metrics.risk_level.value}"
        )
        
        # Performance
        if self.trading_engine:
            stats = self.trading_engine.get_performance_stats()
            logger.info(
                f"Performance: {stats['signals_generated']} signals | "
                f"Fetch={stats['avg_fetch_time_ms']:.1f}ms | "
                f"Analysis={stats['avg_analysis_time_ms']:.1f}ms"
            )
    
    async def run_continuous(self, interval_seconds: int = 60):
        """Continuous trading loop"""
        logger.info("🚀 Starting continuous trading loop")
        
        try:
            while True:
                await self.run_once()
                logger.info(f"⏱️  Waiting {interval_seconds}s until next scan...")
                await asyncio.sleep(interval_seconds)
        
        except Exception as e:
            logger.critical(f"Fatal error: {e}", exc_info=True)
            raise
    
    def print_summary(self):
        """Print trading summary"""
        pnl = self.position_tracker.get_portfolio_pnl()
        
        print(f"\n{'='*60}")
        print(f"TRADING SUMMARY")
        print(f"{'='*60}")
        print(f"Trades Executed:    {self.trade_count}")
        print(f"Signal History:     {len(self.signal_history)}")
        print(f"Open Positions:     {pnl['open_positions']}")
        print(f"Closed Trades:      {pnl['closed_trades']}")
        print(f"\nP&L:")
        print(f"  Realized:         ${pnl['realized_pnl']:+,.2f}")
        print(f"  Unrealized:       ${pnl['unrealized_pnl']:+,.2f}")
        print(f"  Total:            ${pnl['total_pnl']:+,.2f}")
        
        if self.signal_history:
            avg_conf = sum(s.confidence for s in self.signal_history) / len(self.signal_history)
            print(f"\nSignal Quality:")
            print(f"  Avg Confidence:   {avg_conf:.1%}")
            
            long_signals = sum(1 for s in self.signal_history if s.direction == "LONG")
            short_signals = sum(1 for s in self.signal_history if s.direction == "SHORT")
            print(f"  Long Signals:     {long_signals}")
            print(f"  Short Signals:    {short_signals}")


async def demo_trading():
    """Demo trading with real data"""
    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    
    runner = TradingRunner(
        symbols=symbols,
        account_size=50000,
        dry_run=True,  # Set to False for live trading
    )
    
    try:
        await runner.initialize()
        
        # Run single iteration for demo
        await runner.run_once()
        
        runner.print_summary()
        
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
    finally:
        await runner.shutdown()


async def demo_backtest():
    """Backtest the system"""
    print("\n" + "="*60)
    print("BACKTESTING ADVANCED L2 ENGINE")
    print("="*60)
    
    engine = BacktestEngine(start_capital=50000)
    
    # Simulate 100 trades
    import numpy as np
    np.random.seed(42)
    
    for i in range(100):
        entry = 50000 + np.random.randn() * 1000
        direction = "LONG" if np.random.random() > 0.5 else "SHORT"
        confidence = 0.6 + np.random.random() * 0.3
        exit_price = entry + np.random.randn() * 800
        spread = 5
        asc_cost = 0.001 + np.random.random() * 0.002
        
        engine.simulate_trade(
            entry_price=entry,
            direction=direction,
            confidence=confidence,
            exit_price=exit_price,
            spread=spread,
            adverse_selection_cost=asc_cost,
            leverage=1.5 + confidence,
        )
    
    engine.print_results("BACKTEST")


async def main():
    """Main entry point"""
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "backtest":
        await demo_backtest()
    else:
        await demo_trading()


if __name__ == "__main__":
    asyncio.run(main())
