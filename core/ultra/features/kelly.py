"""
Kelly Criterion Position Sizing Feature

Optimal bet sizing based on historical win rate and payoff ratio.
Institutional method for long-term growth optimization.
"""

from typing import List, Dict, Optional
import time
import logging

logger = logging.getLogger(__name__)


class KellySizing:
    """
    Kelly Criterion position sizing calculator.

    Uses trade history to calculate optimal position sizes based on edge.
    """

    def __init__(self, config: Dict):
        """Initialize Kelly sizing with configuration parameters."""
        self.use_kelly_sizing = bool(config.get("use_kelly_sizing", False))
        self.kelly_lookback = int(config.get("kelly_lookback", 500))
        self.kelly_fraction = float(config.get("kelly_fraction", 0.25))
        self.max_kelly_multiplier = float(config.get("max_kelly_multiplier", 3.0))
        self.trade_history: List[Dict] = []

    def calculate_kelly_size(
        self, price: float, available_margin: float, leverage: int
    ) -> Optional[float]:
        """
        Calculate position size using Kelly Criterion.

        Kelly Formula: f* = (bp - q) / b
        where:
        - f* = fraction of capital to wager
        - b = odds (win/loss ratio)
        - p = probability of winning
        - q = probability of losing (1 - p)

        Args:
            price: Current price of the asset
            available_margin: Available margin for trading
            leverage: Current leverage setting

        Returns:
            Quantity in base currency or None if insufficient data
        """
        try:
            # Need at least 50 trades for reliable Kelly calculation
            if len(self.trade_history) < 50:
                return None

            # Analyze recent trades
            recent_trades = self.trade_history[-self.kelly_lookback :]

            wins = [t for t in recent_trades if t["pnl"] > 0]
            losses = [t for t in recent_trades if t["pnl"] <= 0]

            if not wins or not losses:
                return None

            # Calculate win rate
            win_rate = len(wins) / len(recent_trades)

            # Calculate average win and loss amounts (as percentage of risk)
            avg_win_pct = sum(t["pnl_pct"] for t in wins) / len(wins)
            avg_loss_pct = abs(sum(t["pnl_pct"] for t in losses) / len(losses))

            # Calculate odds (b)
            odds = avg_win_pct / avg_loss_pct if avg_loss_pct > 0 else 1.0

            # Kelly fraction
            kelly_f = (odds * win_rate - (1 - win_rate)) / odds

            # Apply fractional Kelly (more conservative)
            kelly_f *= self.kelly_fraction

            # Cap at maximum Kelly multiplier
            kelly_f = min(kelly_f, self.max_kelly_multiplier)

            # Don't trade if Kelly is negative or too small
            if kelly_f <= 0.01:  # Less than 1% edge
                return None

            # Calculate position size based on Kelly
            kelly_margin = available_margin * kelly_f
            kelly_notional = kelly_margin * leverage
            kelly_quantity = kelly_notional / price

            logger.debug(
                f"Kelly: win_rate={win_rate:.2%}, odds={odds:.2f}, "
                f"kelly_f={kelly_f:.2%}, quantity={kelly_quantity:.4f}"
            )

            return kelly_quantity

        except Exception as e:
            logger.error(f"Kelly calculation error: {e}")
            return None

    def record_trade(self, pnl: float, pnl_pct: float):
        """Record trade outcome for Kelly Criterion calculations."""
        if self.use_kelly_sizing:
            self.trade_history.append(
                {"timestamp": time.time(), "pnl": pnl, "pnl_pct": pnl_pct}
            )

            # Keep only recent trades
            if len(self.trade_history) > self.kelly_lookback * 2:
                self.trade_history = self.trade_history[-self.kelly_lookback :]
