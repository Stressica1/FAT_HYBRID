#!/usr/bin/env python3
"""
Risk Management System for L2 Trading Engine
- Real-time position monitoring
- Drawdown limits and circuit breakers
- Margin requirement tracking
- Liquidation protection
"""

import logging
from typing import Dict, List, Optional
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class RiskLevel(Enum):
    SAFE = "SAFE"
    CAUTION = "CAUTION"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


@dataclass
class RiskMetrics:
    current_drawdown: float
    margin_usage: float
    liquidation_risk: float
    portfolio_delta: float
    total_notional_exposure: float
    risk_level: RiskLevel
    warnings: List[str]


class RiskManager:
    """
    Comprehensive risk management with alerts and circuit breakers
    """
    
    def __init__(
        self,
        account_size: float,
        max_drawdown: float = 0.15,
        max_margin_usage: float = 0.90,
        max_notional_exposure: float = 1.0,
    ):
        self.account_size = account_size
        self.peak_capital = account_size
        self.current_capital = account_size
        
        self.max_drawdown = max_drawdown
        self.max_margin_usage = max_margin_usage
        self.max_notional_exposure = max_notional_exposure
        
        self.positions = {}
        self.trade_count = 0
        self.circuit_breaker_triggered = False
        
    def update_capital(self, new_capital: float):
        """Update current account capital"""
        self.current_capital = new_capital
        if new_capital > self.peak_capital:
            self.peak_capital = new_capital
    
    def add_position(
        self,
        position_id: str,
        direction: str,
        quantity: float,
        entry_price: float,
        leverage: float,
        liquidation_price: float,
    ):
        """Track open position"""
        self.positions[position_id] = {
            "direction": direction,
            "quantity": quantity,
            "entry_price": entry_price,
            "leverage": leverage,
            "liquidation_price": liquidation_price,
            "notional": quantity * entry_price,
            "margin_required": (quantity * entry_price) / leverage if leverage > 0 else 0,
        }
    
    def close_position(self, position_id: str):
        """Remove closed position"""
        if position_id in self.positions:
            del self.positions[position_id]
    
    def get_metrics(self, current_prices: Dict[str, float]) -> RiskMetrics:
        """
        Calculate comprehensive risk metrics
        """
        # Drawdown
        drawdown = max(0, (self.peak_capital - self.current_capital) / self.peak_capital)
        
        # Margin usage
        total_margin_required = sum(p["margin_required"] for p in self.positions.values())
        margin_usage = total_margin_required / self.current_capital if self.current_capital > 0 else 0
        
        # Liquidation risk - how close positions are to liquidation
        liquidation_risk = 0
        if self.positions:
            for pos in self.positions.values():
                if pos["direction"] == "LONG":
                    distance = max(0, pos["entry_price"] - pos["liquidation_price"]) / pos["entry_price"]
                else:
                    distance = max(0, pos["liquidation_price"] - pos["entry_price"]) / pos["entry_price"]
                
                liquidation_risk = max(liquidation_risk, 1.0 - distance) if distance > 0 else liquidation_risk
        
        # Portfolio delta (directional exposure)
        long_notional = sum(
            p["notional"] for p in self.positions.values() if p["direction"] == "LONG"
        )
        short_notional = sum(
            p["notional"] for p in self.positions.values() if p["direction"] == "SHORT"
        )
        portfolio_delta = (long_notional - short_notional) / self.current_capital if self.current_capital > 0 else 0
        
        # Total notional exposure
        total_notional = sum(p["notional"] for p in self.positions.values())
        notional_ratio = total_notional / self.current_capital if self.current_capital > 0 else 0
        
        # Risk level determination
        warnings = []
        if drawdown > self.max_drawdown:
            risk_level = RiskLevel.CRITICAL
            warnings.append(f"Drawdown {drawdown:.1%} exceeds limit {self.max_drawdown:.1%}")
        elif margin_usage > self.max_margin_usage:
            risk_level = RiskLevel.CRITICAL
            warnings.append(f"Margin usage {margin_usage:.1%} exceeds limit {self.max_margin_usage:.1%}")
        elif liquidation_risk > 0.8:
            risk_level = RiskLevel.CRITICAL
            warnings.append(f"Liquidation risk {liquidation_risk:.1%} critical")
        elif drawdown > self.max_drawdown * 0.8:
            risk_level = RiskLevel.WARNING
            warnings.append(f"Approaching drawdown limit: {drawdown:.1%}")
        elif margin_usage > self.max_margin_usage * 0.8:
            risk_level = RiskLevel.WARNING
            warnings.append(f"High margin usage: {margin_usage:.1%}")
        elif notional_ratio > self.max_notional_exposure * 0.8:
            risk_level = RiskLevel.CAUTION
            warnings.append(f"High leverage exposure: {notional_ratio:.1%}")
        else:
            risk_level = RiskLevel.SAFE
        
        return RiskMetrics(
            current_drawdown=drawdown,
            margin_usage=margin_usage,
            liquidation_risk=liquidation_risk,
            portfolio_delta=portfolio_delta,
            total_notional_exposure=notional_ratio,
            risk_level=risk_level,
            warnings=warnings,
        )
    
    def should_allow_trade(self, metrics: RiskMetrics) -> bool:
        """
        Check if new trade should be allowed
        """
        if metrics.risk_level == RiskLevel.CRITICAL:
            self.circuit_breaker_triggered = True
            logger.error("🛑 CIRCUIT BREAKER TRIGGERED")
            return False
        
        if metrics.risk_level == RiskLevel.WARNING:
            logger.warning(f"⚠️  Risk warning: {metrics.warnings}")
            return True
        
        return True
    
    def emergency_stop(self):
        """Trigger emergency position closure"""
        logger.critical("🛑 EMERGENCY STOP ACTIVATED - CLOSING ALL POSITIONS")
        self.circuit_breaker_triggered = True
        return list(self.positions.keys())
    
    def print_metrics(self, metrics: RiskMetrics):
        """Print formatted risk metrics"""
        print(f"\n{'='*50}")
        print(f"RISK METRICS [{metrics.risk_level.value}]")
        print(f"{'='*50}")
        print(f"Drawdown:           {metrics.current_drawdown:>8.2%}")
        print(f"Margin Usage:       {metrics.margin_usage:>8.2%}")
        print(f"Liquidation Risk:   {metrics.liquidation_risk:>8.2%}")
        print(f"Portfolio Delta:    {metrics.portfolio_delta:>8.2f}x")
        print(f"Notional Exposure:  {metrics.total_notional_exposure:>8.2%}")
        
        if metrics.warnings:
            print(f"\nWarnings:")
            for warning in metrics.warnings:
                print(f"  ⚠️  {warning}")


class PositionTracker:
    """Track all open positions and calculate P&L"""
    
    def __init__(self):
        self.positions = {}
        self.closed_trades = []
    
    def open(self, pos_id: str, direction: str, qty: float, price: float):
        self.positions[pos_id] = {
            "direction": direction,
            "quantity": qty,
            "entry_price": price,
            "entry_value": qty * price,
            "unrealized_pnl": 0,
        }
    
    def update_prices(self, current_prices: Dict[str, float]):
        for pos_id, pos in self.positions.items():
            if pos_id in current_prices:
                current_price = current_prices[pos_id]
                if pos["direction"] == "LONG":
                    pnl = (current_price - pos["entry_price"]) * pos["quantity"]
                else:
                    pnl = (pos["entry_price"] - current_price) * pos["quantity"]
                pos["unrealized_pnl"] = pnl
    
    def close(self, pos_id: str, exit_price: float):
        if pos_id in self.positions:
            pos = self.positions[pos_id]
            if pos["direction"] == "LONG":
                realized_pnl = (exit_price - pos["entry_price"]) * pos["quantity"]
            else:
                realized_pnl = (pos["entry_price"] - exit_price) * pos["quantity"]
            
            self.closed_trades.append({
                "position_id": pos_id,
                "direction": pos["direction"],
                "entry_price": pos["entry_price"],
                "exit_price": exit_price,
                "quantity": pos["quantity"],
                "realized_pnl": realized_pnl,
            })
            
            del self.positions[pos_id]
            return realized_pnl
        return 0
    
    def get_portfolio_pnl(self) -> Dict:
        unrealized = sum(p["unrealized_pnl"] for p in self.positions.values())
        realized = sum(t["realized_pnl"] for t in self.closed_trades)
        
        return {
            "unrealized_pnl": unrealized,
            "realized_pnl": realized,
            "total_pnl": unrealized + realized,
            "open_positions": len(self.positions),
            "closed_trades": len(self.closed_trades),
        }
