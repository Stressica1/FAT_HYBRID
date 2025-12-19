#!/usr/bin/env python3
"""
Trading Worker Configuration Module
===================================

Contains all configuration classes and dataclasses used by the trading worker system.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Any, Optional


@dataclass
class WorkerConfig:
    """Configuration for the trading worker - FIXED FOR SAFETY"""

    paper_trading: bool = False
    execute_trades: bool = True
    websocket_url: str = "wss://ws.bitget.com/spot/v1/stream"
    max_symbols: int = 2000  # Scan ALL available altcoins (excluding banned major caps)
    confidence_threshold: float = (
        15.0  # LOW: Enable actual trading (was 60.0 - blocked all trades)
    )
    leverage_range: Tuple[int, int] = (
        3,
        5,
    )  # SAFE: Max 5x leverage (was 25, 50 - catastrophic)
    max_capital_usage_pct: float = (
        10.0  # SAFE: Max 10% capital usage (was 60.0 - dangerous)
    )
    capital_buffer_pct: float = 90.0  # SAFE: 90% buffer (was 40.0 - insufficient)
    update_interval: float = 1.0

    # NEW: Hard safety limits to prevent catastrophic losses
    max_position_size_pct: float = 2.0  # HARD CAP: 2% max per trade
    max_daily_loss_pct: float = 5.0  # HARD CAP: 5% daily loss limit
    max_stop_loss_pct: float = 10.0  # HARD CAP: 10% max loss per trade


@dataclass
class InstitutionalMetrics:
    """Institutional trading metrics for a symbol"""

    symbol: str
    liquidity_score: float = 0.0
    execution_score: float = 0.0
    microstructure_score: float = 0.0
    volatility_score: float = 0.0
    momentum_score: float = 0.0
    risk_score: float = 0.0
    composite_score: float = 0.0
    confidence_level: float = 0.0
    timestamp: float = 0.0

    # Additional metrics
    order_flow_imbalance: float = 0.0
    liquidation_cascade: float = 0.0
    mean_reversion: float = 0.0

    # Market regime detection
    market_regime: str = "unknown"
    regime_confidence: float = 0.0

    # Tick size analysis
    tick_size_pct: float = 0.0
    tick_size_score: float = 0.7

    # L2 Orderbook metrics
    bid_ask_spread: float = 0.0
    orderbook_depth: int = 0
    orderbook_imbalance: float = 0.0

    # Trading signals
    signals: List[Dict[str, Any]] = field(default_factory=list)
    recommended_action: str = "hold"
    confidence: float = 0.0

    # Position management
    position_size_pct: float = 0.0
    leverage_suggestion: int = 25
    stop_loss_pct: float = 0.0
    take_profit_pct: float = 0.0

    # Risk metrics
    max_drawdown_risk: float = 0.0
    liquidation_risk: float = 0.0
    correlation_risk: float = 0.0

    def calculate_composite_score(self, weights: Dict[str, float]) -> float:
        """Calculate composite score using provided weights"""
        base_score = (
            self.liquidity_score * weights.get("liquidity", 0.30)
            + self.execution_score * weights.get("execution", 0.25)
            + self.microstructure_score * weights.get("microstructure", 0.20)
            + self.volatility_score * weights.get("volatility", 0.15)
            + self.momentum_score * weights.get("momentum", 0.08)
            + self.risk_score * weights.get("risk", 0.02)
        )

        # Add advanced metrics if available
        advanced_bonus = (
            self.order_flow_imbalance * weights.get("order_flow_imbalance", 0.0)
            + self.liquidation_cascade * weights.get("liquidation_cascade", 0.0)
            + self.mean_reversion * weights.get("mean_reversion", 0.0)
        )

        self.composite_score = base_score + advanced_bonus
        return self.composite_score
