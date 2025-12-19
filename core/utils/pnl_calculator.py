#!/usr/bin/env python3
"""
Unified P&L Calculation Utility
Ensures consistent and accurate P&L calculations across all trading systems
"""

from decimal import Decimal, getcontext
from typing import Union, Tuple

# Set precision for Decimal calculations
getcontext().prec = 10

class PnLCalculator:
    """
    Unified profit and loss calculator
    """

    @staticmethod
    def calculate_long_pnl(entry_price: Union[float, Decimal],
                          exit_price: Union[float, Decimal],
                          quantity: Union[float, Decimal]) -> Decimal:
        """
        Calculate P&L for a long position

        Args:
            entry_price: Entry price per unit
            exit_price: Exit price per unit
            quantity: Position size in units

        Returns:
            P&L in base currency
        """
        entry = Decimal(str(entry_price))
        exit = Decimal(str(exit_price))
        qty = Decimal(str(quantity))

        return (exit - entry) * qty

    @staticmethod
    def calculate_short_pnl(entry_price: Union[float, Decimal],
                           exit_price: Union[float, Decimal],
                           quantity: Union[float, Decimal]) -> Decimal:
        """
        Calculate P&L for a short position

        Args:
            entry_price: Entry price per unit
            exit_price: Exit price per unit
            quantity: Position size in units

        Returns:
            P&L in base currency
        """
        entry = Decimal(str(entry_price))
        exit = Decimal(str(exit_price))
        qty = Decimal(str(quantity))

        return (entry - exit) * qty

    @staticmethod
    def calculate_pnl_percentage(pnl: Union[float, Decimal],
                               position_value: Union[float, Decimal]) -> float:
        """
        Calculate P&L as percentage of position value

        Args:
            pnl: Profit or loss amount
            position_value: Total position value

        Returns:
            P&L percentage
        """
        pnl_dec = Decimal(str(pnl))
        value_dec = Decimal(str(position_value))

        if value_dec == 0:
            return 0.0

        return float((pnl_dec / value_dec) * 100)

    @staticmethod
    def calculate_quantity_from_position_size(position_size: Union[float, Decimal],
                                            price: Union[float, Decimal]) -> Decimal:
        """
        Calculate quantity from position size and price

        Args:
            position_size: Total position value in base currency
            price: Price per unit

        Returns:
            Quantity in units
        """
        size_dec = Decimal(str(position_size))
        price_dec = Decimal(str(price))

        if price_dec == 0:
            return Decimal('0')

        return size_dec / price_dec

    @staticmethod
    def simulate_trade(signal: str,
                      entry_price: Union[float, Decimal],
                      exit_price: Union[float, Decimal],
                      position_size: Union[float, Decimal] = 1000.0) -> Tuple[Decimal, float]:
        """
        Simulate a trade with proper P&L calculation

        Args:
            signal: Trading signal (BUY/SELL/LONG/SHORT)
            entry_price: Entry price per unit
            exit_price: Exit price per unit
            position_size: Total position value in base currency

        Returns:
            Tuple of (P&L amount, P&L percentage)
        """
        # Calculate quantity based on position size
        quantity = PnLCalculator.calculate_quantity_from_position_size(
            position_size, entry_price
        )

        # Calculate P&L based on signal
        if signal.upper() in ["LONG", "BUY"]:
            pnl = PnLCalculator.calculate_long_pnl(entry_price, exit_price, quantity)
        elif signal.upper() in ["SHORT", "SELL"]:
            pnl = PnLCalculator.calculate_short_pnl(entry_price, exit_price, quantity)
        else:
            pnl = Decimal('0')

        # Calculate percentage
        pnl_pct = PnLCalculator.calculate_pnl_percentage(pnl, position_size)

        return pnl, pnl_pct

    @staticmethod
    def calculate_unrealized_pnl(side: str,
                                entry_price: Union[float, Decimal],
                                current_price: Union[float, Decimal],
                                quantity: Union[float, Decimal]) -> Decimal:
        """
        Calculate unrealized P&L for an open position

        Args:
            side: Position side (LONG/SHORT)
            entry_price: Entry price per unit
            current_price: Current market price per unit
            quantity: Position size in units

        Returns:
            Unrealized P&L
        """
        if side.upper() in ["LONG", "BUY"]:
            return PnLCalculator.calculate_long_pnl(entry_price, current_price, quantity)
        elif side.upper() in ["SHORT", "SELL"]:
            return PnLCalculator.calculate_short_pnl(entry_price, current_price, quantity)
        else:
            return Decimal('0')

    @staticmethod
    def calculate_roe(pnl: Union[float, Decimal],
                     margin: Union[float, Decimal]) -> float:
        """
        Calculate Return on Equity (ROE)

        Args:
            pnl: Profit or loss amount
            margin: Margin used for the position

        Returns:
            ROE as percentage
        """
        pnl_dec = Decimal(str(pnl))
        margin_dec = Decimal(str(margin))

        if margin_dec == 0:
            return 0.0

        return float((pnl_dec / margin_dec) * 100)

    @staticmethod
    def calculate_liquidation_price_long(entry_price: Union[float, Decimal],
                                        leverage: Union[float, Decimal],
                                        maintenance_margin: Union[float, Decimal] = 0.05) -> Decimal:
        """
        Calculate liquidation price for long position

        Args:
            entry_price: Entry price per unit
            leverage: Leverage multiplier
            maintenance_margin: Maintenance margin requirement (default 5%)

        Returns:
            Liquidation price
        """
        entry = Decimal(str(entry_price))
        lev = Decimal(str(leverage))
        maint = Decimal(str(maintenance_margin))

        return entry * (1 - (1 / lev) + maint)

    @staticmethod
    def calculate_liquidation_price_short(entry_price: Union[float, Decimal],
                                         leverage: Union[float, Decimal],
                                         maintenance_margin: Union[float, Decimal] = 0.05) -> Decimal:
        """
        Calculate liquidation price for short position

        Args:
            entry_price: Entry price per unit
            leverage: Leverage multiplier
            maintenance_margin: Maintenance margin requirement (default 5%)

        Returns:
            Liquidation price
        """
        entry = Decimal(str(entry_price))
        lev = Decimal(str(leverage))
        maint = Decimal(str(maintenance_margin))

        return entry * (1 + (1 / lev) - maint)


# Convenience functions for backward compatibility
def calculate_long_pnl(entry_price: float, exit_price: float, quantity: float) -> float:
    """Calculate long position P&L (float version)"""
    return float(PnLCalculator.calculate_long_pnl(entry_price, exit_price, quantity))

def calculate_short_pnl(entry_price: float, exit_price: float, quantity: float) -> float:
    """Calculate short position P&L (float version)"""
    return float(PnLCalculator.calculate_short_pnl(entry_price, exit_price, quantity))

def simulate_trade(signal: str, entry_price: float, exit_price: float,
                  position_size: float = 1000.0) -> Tuple[float, float]:
    """Simulate trade with P&L calculation (float version)"""
    pnl, pnl_pct = PnLCalculator.simulate_trade(signal, entry_price, exit_price, position_size)
    return float(pnl), pnl_pct
