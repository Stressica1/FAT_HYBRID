#!/usr/bin/env python3
"""
Backtester for L2 Trading Engine
Validates historical performance and parameter sensitivity
Implements proper slippage, margin, and liquidation simulation
"""

import json
import logging
from typing import List, Dict, Tuple
from dataclasses import dataclass
from datetime import datetime
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class BacktestResult:
    """Results from backtest run"""
    symbol: str
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    
    total_pnl: float
    pnl_percent: float
    avg_trade_pnl: float
    
    max_drawdown: float
    max_consecutive_losses: int
    
    sharpe_ratio: float
    profit_factor: float
    
    avg_position_size: float
    avg_leverage: float
    liquidations: int
    
    start_capital: float
    end_capital: float


class BacktestEngine:
    """
    Simulate trading with historical L2 data
    Accounts for:
    - Slippage (bid-ask spread + impact)
    - Margin requirements and liquidation
    - Position sizing constraints
    - Adverse selection costs
    """
    
    def __init__(
        self,
        start_capital: float = 50000,
        risk_per_trade: float = 0.02,
        max_leverage: float = 20,
    ):
        self.start_capital = start_capital
        self.capital = start_capital
        self.risk_per_trade = risk_per_trade
        self.max_leverage = max_leverage
        
        self.trades = []
        self.equity_history = [start_capital]
        self.drawdown_history = []
        
    def simulate_trade(
        self,
        entry_price: float,
        direction: str,
        confidence: float,
        exit_price: float,
        spread: float,
        adverse_selection_cost: float,
        leverage: float = 1.0,
    ) -> Dict:
        """
        Simulate single trade with proper execution modeling
        """
        # Slippage = half spread + impact
        slippage = (spread / 2) + (adverse_selection_cost * entry_price)
        
        if direction == "LONG":
            effective_entry = entry_price + slippage
            price_change = exit_price - effective_entry
        else:
            effective_entry = entry_price - slippage
            price_change = effective_entry - exit_price
        
        # Position sizing
        risk_amount = self.capital * self.risk_per_trade
        quantity = risk_amount / (effective_entry * 0.02 + 1e-9)
        
        # Leverage constraints
        notional = quantity * effective_entry
        actual_leverage = min(notional / self.capital, self.max_leverage)
        
        # P&L calculation
        gross_pnl = price_change * quantity
        commission = notional * 0.0002 * 2  # Entry + exit
        net_pnl = gross_pnl - commission
        
        # Margin check - liquidate if margin insufficient
        liquidated = False
        if notional / self.capital > 1 / 0.025:  # Maintenance margin
            liquidated = True
            net_pnl = -risk_amount * 2
        
        # Capital update
        self.capital += net_pnl
        self.equity_history.append(self.capital)
        
        # Draw down calculation
        peak_capital = max(self.equity_history)
        drawdown = (peak_capital - self.capital) / peak_capital if peak_capital > 0 else 0
        self.drawdown_history.append(drawdown)
        
        trade_record = {
            "entry_price": effective_entry,
            "exit_price": exit_price,
            "direction": direction,
            "quantity": quantity,
            "leverage": actual_leverage,
            "gross_pnl": gross_pnl,
            "commission": commission,
            "net_pnl": net_pnl,
            "pnl_percent": net_pnl / risk_amount if risk_amount > 0 else 0,
            "confidence": confidence,
            "liquidated": liquidated,
            "slippage": slippage,
        }
        
        self.trades.append(trade_record)
        return trade_record
    
    def get_results(self, symbol: str = "TEST") -> BacktestResult:
        """Calculate comprehensive backtest metrics"""
        if not self.trades:
            return BacktestResult(
                symbol=symbol, total_trades=0, winning_trades=0, losing_trades=0,
                win_rate=0, total_pnl=0, pnl_percent=0, avg_trade_pnl=0,
                max_drawdown=0, max_consecutive_losses=0, sharpe_ratio=0,
                profit_factor=0, avg_position_size=0, avg_leverage=0,
                liquidations=0, start_capital=self.start_capital, end_capital=self.capital
            )
        
        # Win/loss analysis
        pnls = [t["net_pnl"] for t in self.trades]
        winning = [p for p in pnls if p > 0]
        losing = [p for p in pnls if p < 0]
        
        winning_trades = len(winning)
        losing_trades = len(losing)
        win_rate = winning_trades / len(self.trades) if self.trades else 0
        
        # P&L metrics
        total_pnl = sum(pnls)
        pnl_percent = total_pnl / self.start_capital if self.start_capital > 0 else 0
        avg_trade_pnl = total_pnl / len(self.trades) if self.trades else 0
        
        # Drawdown
        max_dd = max(self.drawdown_history) if self.drawdown_history else 0
        
        # Consecutive losses
        consecutive = 0
        max_consecutive = 0
        for pnl in pnls:
            if pnl < 0:
                consecutive += 1
                max_consecutive = max(max_consecutive, consecutive)
            else:
                consecutive = 0
        
        # Sharpe ratio
        daily_returns = np.diff(self.equity_history) / np.array(self.equity_history[:-1])
        sharpe = np.mean(daily_returns) / (np.std(daily_returns) + 1e-9) * np.sqrt(252) if len(daily_returns) > 1 else 0
        
        # Profit factor
        gross_win = sum(winning) if winning else 0
        gross_loss = abs(sum(losing)) if losing else 0
        profit_factor = gross_win / (gross_loss + 1e-9) if gross_loss > 0 else 0
        
        # Position metrics
        avg_pos_size = np.mean([t["quantity"] for t in self.trades]) if self.trades else 0
        avg_lev = np.mean([t["leverage"] for t in self.trades]) if self.trades else 0
        
        # Liquidations
        liquidations = sum(1 for t in self.trades if t["liquidated"])
        
        return BacktestResult(
            symbol=symbol,
            total_trades=len(self.trades),
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate=win_rate,
            total_pnl=total_pnl,
            pnl_percent=pnl_percent,
            avg_trade_pnl=avg_trade_pnl,
            max_drawdown=max_dd,
            max_consecutive_losses=max_consecutive,
            sharpe_ratio=sharpe,
            profit_factor=profit_factor,
            avg_position_size=avg_pos_size,
            avg_leverage=avg_lev,
            liquidations=liquidations,
            start_capital=self.start_capital,
            end_capital=self.capital,
        )
    
    def print_results(self, symbol: str = "TEST"):
        """Print formatted results"""
        result = self.get_results(symbol)
        
        print(f"\n{'='*60}")
        print(f"BACKTEST RESULTS - {symbol}")
        print(f"{'='*60}")
        print(f"Capital: ${result.start_capital:,.0f} → ${result.end_capital:,.0f}")
        print(f"Return: {result.pnl_percent:+.2%}")
        print(f"\nTrades: {result.total_trades} total")
        print(f"  Wins: {result.winning_trades} ({result.win_rate:.1%})")
        print(f"  Losses: {result.losing_trades}")
        print(f"  Avg Trade: ${result.avg_trade_pnl:+,.2f}")
        print(f"\nRisk Metrics:")
        print(f"  Max Drawdown: {result.max_drawdown:.2%}")
        print(f"  Max Consecutive Losses: {result.max_consecutive_losses}")
        print(f"  Liquidations: {result.liquidations}")
        print(f"  Sharpe Ratio: {result.sharpe_ratio:.2f}")
        print(f"  Profit Factor: {result.profit_factor:.2f}")
        print(f"\nPosition Metrics:")
        print(f"  Avg Size: {result.avg_position_size:.4f}")
        print(f"  Avg Leverage: {result.avg_leverage:.1f}x")


class ParameterSweeper:
    """
    Test different parameter combinations for optimization
    """
    
    def __init__(self, base_config: Dict):
        self.base_config = base_config
        
    def sweep(
        self,
        param_ranges: Dict[str, List],
        test_func,
    ) -> List[Tuple[Dict, float]]:
        """
        Sweep through parameter combinations
        Returns: list of (params, score) sorted by score
        """
        results = []
        
        # Generate all combinations
        import itertools
        keys = list(param_ranges.keys())
        value_lists = [param_ranges[k] for k in keys]
        
        for values in itertools.product(*value_lists):
            params = dict(zip(keys, values))
            config = {**self.base_config, **params}
            
            try:
                score = test_func(config)
                results.append((params, score))
                logger.info(f"Params {params}: Score={score:.4f}")
            except Exception as e:
                logger.error(f"Failed for params {params}: {e}")
        
        # Sort by score descending
        results.sort(key=lambda x: x[1], reverse=True)
        return results
    
    def print_sweep_results(self, results: List[Tuple[Dict, float]], top_n: int = 5):
        """Print top results"""
        print(f"\n{'='*60}")
        print(f"PARAMETER SWEEP RESULTS (Top {top_n})")
        print(f"{'='*60}")
        
        for i, (params, score) in enumerate(results[:top_n], 1):
            print(f"\n{i}. Score: {score:.4f}")
            for param, value in params.items():
                print(f"   {param}: {value}")


def create_sample_backtest():
    """Demo backtest"""
    engine = BacktestEngine(start_capital=50000)
    
    # Simulate 50 trades
    np.random.seed(42)
    for i in range(50):
        entry = 50000 + np.random.randn() * 1000
        direction = "LONG" if np.random.random() > 0.5 else "SHORT"
        confidence = 0.6 + np.random.random() * 0.3
        exit_price = entry + np.random.randn() * 500
        spread = 5
        asc_cost = 0.001
        
        engine.simulate_trade(
            entry_price=entry,
            direction=direction,
            confidence=confidence,
            exit_price=exit_price,
            spread=spread,
            adverse_selection_cost=asc_cost,
            leverage=1.0 + confidence,
        )
    
    engine.print_results("BTC-BACKTEST")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    create_sample_backtest()
