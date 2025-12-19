#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
                         CENTRALIZED POSITION SIZER
                      Unified Position Sizing for FATDOG V2
═══════════════════════════════════════════════════════════════════════════════

This module centralizes all position sizing logic to ensure consistent
risk management across the entire FATDOG V2 trading system.

FEATURES:
- Balance-based position sizing with validation
- Risk-based sizing using stop loss distance
- Kelly Criterion integration
- Dynamic leverage from config
- Minimum/maximum position limits
- Multi-coin position allocation
- Volatility-adjusted sizing
- Streak-based position scaling

USAGE:
    sizer = PositionSizer(config)
    quantity = sizer.calculate_position_size(
        balance=1000.0,
        price=50000.0,
        stop_loss_pct=0.02,
        leverage=20.0,
        confidence=0.75
    )
"""

import logging
from typing import Dict, Optional, Any, Tuple
from decimal import Decimal, InvalidOperation
import time

logger = logging.getLogger(__name__)


class PositionSizer:
    """
    Centralized position sizing with risk management and validation.

    This class ensures consistent position sizing across all trading modules
    with proper risk controls and balance validation.
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize position sizer with configuration.

        Args:
            config: Trading configuration dictionary
        """
        # Base configuration
        self.base_position_pct = Decimal(
            str(config.get("base_position_pct", 5.0))
        ) / Decimal("100")
        self.max_position_pct = Decimal(
            str(config.get("max_position_pct", 15.0))
        ) / Decimal("100")
        self.position_size_pct = Decimal(
            str(config.get("position_size_pct", 25.0))
        ) / Decimal("100")
        self.max_capital_pct = Decimal(
            str(config.get("max_capital_pct", 50.0))
        ) / Decimal("100")

        # Risk management
        self.max_leverage = Decimal(str(config.get("max_leverage", 50.0)))
        self.risk_per_trade = Decimal(
            str(config.get("risk_per_trade", 0.02))
        )  # 2% risk per trade
        self.min_notional = Decimal(str(config.get("min_notional", 15.0)))
        self.max_notional = Decimal(str(config.get("max_notional", 10000.0)))

        # Dynamic sizing
        self.dynamic_sizing = config.get("dynamic_sizing", True)
        self.volatility_multiplier = Decimal(
            str(config.get("volatility_multiplier", 2.0))
        )
        self.volatility_size_adjustment = config.get("volatility_size_adjustment", True)

        # Kelly Criterion
        self.use_kelly_sizing = config.get("use_kelly_sizing", False)
        self.kelly_fraction = Decimal(str(config.get("kelly_fraction", 0.25)))
        self.max_kelly_multiplier = Decimal(
            str(config.get("max_kelly_multiplier", 3.0))
        )

        # Streak-based sizing
        self.streak_sizing_enabled = config.get("streak_sizing", True)
        self.streak_size_multiplier = Decimal("1.0")
        self.consecutive_wins = 0
        self.consecutive_losses = 0

        # Multi-coin allocation
        self.multi_coin_allocation = config.get("multi_coin_allocation", True)
        self.max_positions = config.get("max_positions", 8)

        # Safety limits
        self.min_position_usd = Decimal(str(config.get("min_position_usd", 10.0)))
        self.max_position_usd = Decimal(str(config.get("max_position_usd", 1000.0)))

    def calculate_position_size(
        self,
        balance: float,
        price: float,
        leverage: float,
        stop_loss_pct: float = 0.02,
        confidence: float = 1.0,
        volatility: float = None,
        is_multi_coin: bool = False,
        remaining_coins: int = 1,
        kelly_edge: float = None,
    ) -> float:
        """
        Calculate optimal position size based on multiple factors.

        Args:
            balance: Available balance in USDT
            price: Current price of the asset
            leverage: Available leverage
            stop_loss_pct: Stop loss percentage (0.02 = 2%)
            confidence: Signal confidence (0.0-1.0)
            volatility: Volatility metric for adjustment
            is_multi_coin: Whether this is part of multi-coin trading
            remaining_coins: Number of coins remaining to trade
            kelly_edge: Kelly edge if using Kelly criterion

        Returns:
            Calculated position size in base currency
        """
        try:
            # Convert to Decimal for precision
            balance_dec = Decimal(str(balance))
            price_dec = Decimal(str(price))
            leverage_dec = Decimal(str(leverage))
            stop_loss_dec = Decimal(str(stop_loss_pct))
            confidence_dec = Decimal(str(confidence))

            # Validate inputs
            if balance_dec <= 0 or price_dec <= 0 or leverage_dec <= 0:
                logger.warning(
                    f"Invalid inputs: balance={balance}, price={price}, leverage={leverage}"
                )
                return 0.0

            # Start with base position size
            position_value = balance_dec * self.base_position_pct

            # Apply confidence scaling
            position_value *= confidence_dec

            # Apply risk-based sizing if stop loss provided
            if stop_loss_dec > 0:
                risk_amount = balance_dec * self.risk_per_trade
                max_risk_position = risk_amount / stop_loss_dec
                position_value = min(position_value, max_risk_position)

            # Apply Kelly Criterion if enabled and edge provided
            if self.use_kelly_sizing and kelly_edge is not None:
                kelly_position = self._calculate_kelly_position(
                    balance_dec, kelly_edge, stop_loss_dec
                )
                position_value = min(position_value, kelly_position)

            # Apply volatility adjustment
            if volatility is not None and self.volatility_size_adjustment:
                volatility_adj = self._calculate_volatility_adjustment(volatility)
                position_value *= volatility_adj

            # Apply streak-based adjustment
            if self.streak_sizing_enabled:
                position_value *= self.streak_size_multiplier

            # Apply leverage
            position_value_leveraged = position_value * leverage_dec

            # Apply multi-coin allocation
            if is_multi_coin and remaining_coins > 1:
                position_value_leveraged /= Decimal(str(remaining_coins))

            # Convert to quantity
            quantity = position_value_leveraged / price_dec

            # Apply safety limits
            quantity = self._apply_safety_limits(
                quantity, position_value_leveraged, price_dec
            )

            # Update streak tracking
            self._update_streak_tracking(None)  # Will be updated with actual P&L

            return float(quantity)

        except (InvalidOperation, ZeroDivisionError) as e:
            logger.error(f"Position sizing calculation error: {e}")
            return 0.0
        except Exception as e:
            logger.error(f"Unexpected error in position sizing: {e}")
            return 0.0

    def _calculate_kelly_position(
        self, balance: Decimal, edge: float, stop_loss: Decimal
    ) -> Decimal:
        """
        Calculate position size using Kelly Criterion.

        Args:
            balance: Available balance
            edge: Expected edge (e.g., 0.05 for 5% edge)
            stop_loss: Stop loss percentage

        Returns:
            Kelly-based position value
        """
        try:
            edge_dec = Decimal(str(edge))

            # Kelly formula: f = (bp - q) / b
            # where b = odds, p = win probability, q = lose probability
            # Simplified for trading: f = edge / odds
            # Assuming odds = stop_loss * 2 (risk:reward of 1:2)
            odds = stop_loss * Decimal("2")

            if odds <= 0:
                return Decimal("0")

            kelly_fraction = edge_dec / odds
            kelly_fraction = min(kelly_fraction, self.max_kelly_multiplier)
            kelly_fraction *= self.kelly_fraction

            # Calculate position value
            kelly_position = balance * kelly_fraction

            logger.debug(
                f"Kelly: edge={edge}, odds={odds}, fraction={kelly_fraction}, position={kelly_position}"
            )

            return kelly_position

        except Exception as e:
            logger.error(f"Kelly calculation error: {e}")
            return Decimal("0")

    def _calculate_volatility_adjustment(self, volatility: float) -> Decimal:
        """
        Calculate position size adjustment based on volatility.

        Args:
            volatility: Volatility metric (standardized)

        Returns:
            Volatility adjustment multiplier
        """
        try:
            vol_dec = Decimal(str(volatility))

            # Higher volatility = smaller position
            if vol_dec > Decimal("1.5"):
                return Decimal("0.5")  # Very volatile - 50% size
            elif vol_dec > Decimal("1.0"):
                return Decimal("0.7")  # Volatile - 70% size
            elif vol_dec > Decimal("0.5"):
                return Decimal("0.85")  # Moderate - 85% size
            else:
                return Decimal("1.0")  # Normal - 100% size

        except Exception as e:
            logger.error(f"Volatility adjustment error: {e}")
            return Decimal("1.0")

    def _apply_safety_limits(
        self, quantity: Decimal, position_value: Decimal, price: Decimal
    ) -> Decimal:
        """
        Apply safety limits to position size.

        Args:
            quantity: Calculated quantity
            position_value: Position value in USDT
            price: Price of the asset

        Returns:
            Quantity after applying safety limits
        """
        # Minimum notional check
        if position_value < self.min_notional:
            logger.debug(
                f"Position below minimum notional: {position_value} < {self.min_notional}"
            )
            return Decimal("0")

        # Maximum notional check
        if position_value > self.max_notional:
            logger.debug(
                f"Position above maximum notional: {position_value} > {self.max_notional}"
            )
            max_quantity = self.max_notional / price
            quantity = min(quantity, max_quantity)

        # Minimum position USD check
        if position_value < self.min_position_usd:
            logger.debug(
                f"Position below minimum USD: {position_value} < {self.min_position_usd}"
            )
            return Decimal("0")

        # Maximum position USD check
        if position_value > self.max_position_usd:
            logger.debug(
                f"Position above maximum USD: {position_value} > {self.max_position_usd}"
            )
            max_quantity = self.max_position_usd / price
            quantity = min(quantity, max_quantity)

        # Ensure quantity is positive
        if quantity <= 0:
            return Decimal("0")

        return quantity

    def update_streak_result(self, pnl: float) -> None:
        """
        Update streak tracking based on trade result.

        Args:
            pnl: Profit/Loss of the trade (positive = win, negative = loss)
        """
        if pnl > 0:
            self.consecutive_wins += 1
            self.consecutive_losses = 0
            # Increase position size after wins (max 2x)
            if self.consecutive_wins >= 3:
                self.streak_size_multiplier = min(
                    Decimal("2.0"),
                    Decimal("1.0")
                    + Decimal(str(self.consecutive_wins)) * Decimal("0.1"),
                )
        elif pnl < 0:
            self.consecutive_losses += 1
            self.consecutive_wins = 0
            # Decrease position size after losses (min 0.5x)
            if self.consecutive_losses >= 2:
                self.streak_size_multiplier = max(
                    Decimal("0.5"),
                    Decimal("1.0")
                    - Decimal(str(self.consecutive_losses)) * Decimal("0.15"),
                )
        else:
            # Reset on break-even
            self.consecutive_wins = 0
            self.consecutive_losses = 0
            self.streak_size_multiplier = Decimal("1.0")

        logger.debug(
            f"Streak updated: wins={self.consecutive_wins}, losses={self.consecutive_losses}, "
            f"multiplier={self.streak_size_multiplier}"
        )

    def get_position_stats(self) -> Dict[str, Any]:
        """
        Get current position sizing statistics.

        Returns:
            Dictionary with position sizing stats
        """
        return {
            "base_position_pct": float(self.base_position_pct * 100),
            "max_position_pct": float(self.max_position_pct * 100),
            "risk_per_trade": float(self.risk_per_trade * 100),
            "streak_multiplier": float(self.streak_size_multiplier),
            "consecutive_wins": self.consecutive_wins,
            "consecutive_losses": self.consecutive_losses,
            "use_kelly_sizing": self.use_kelly_sizing,
            "dynamic_sizing": self.dynamic_sizing,
        }

    def validate_position_size(
        self, quantity: float, price: float, balance: float
    ) -> Tuple[bool, str]:
        """
        Validate if a position size is acceptable.

        Args:
            quantity: Position size in base currency
            price: Price of the asset
            balance: Available balance

        Returns:
            Tuple of (is_valid, reason)
        """
        try:
            qty_dec = Decimal(str(quantity))
            price_dec = Decimal(str(price))
            balance_dec = Decimal(str(balance))

            position_value = qty_dec * price_dec

            # Check minimum notional
            if position_value < self.min_notional:
                return (
                    False,
                    f"Position below minimum notional: ${position_value} < ${self.min_notional}",
                )

            # Check if position exceeds balance
            if position_value > balance_dec * self.max_capital_pct:
                return (
                    False,
                    f"Position exceeds maximum capital: {position_value/balance_dec:.1%} > {self.max_capital_pct}",
                )

            # Check leverage constraints
            if position_value > balance_dec * self.max_leverage:
                return (
                    False,
                    f"Position exceeds maximum leverage: {position_value/balance_dec:.1%}x > {self.max_leverage}x",
                )

            return True, "Position size valid"

        except Exception as e:
            return False, f"Validation error: {str(e)}"
