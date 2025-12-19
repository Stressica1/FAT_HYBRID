#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
            PAPER TRADING EXECUTOR WRAPPER
        Intercepts real trading calls and routes to simulator
═══════════════════════════════════════════════════════════════════════════════

This module provides a wrapper around the real trading executor that
intercepts all trading calls and routes them through the paper trading
simulator when in DRY RUN mode.
"""

import logging
from decimal import Decimal
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone

from .paper_trading_integration import get_paper_trading_integration, is_paper_trading_enabled

logger = logging.getLogger(__name__)

class PaperTradingExecutorWrapper:
    """
    Wrapper that intercepts trading executor calls and routes them
    through the paper trading simulator when in DRY RUN mode.
    """

    def __init__(self, real_executor):
        """
        Initialize the wrapper with the real executor

        Args:
            real_executor: The actual trading executor (e.g., BitgetTradeExecutor)
        """
        self.real_executor = real_executor
        self.paper_trading = not getattr(real_executor, 'execute_trades', True)

        if self.paper_trading:
            logger.info("[DRY RUN] 📊 Paper Trading Executor Wrapper initialized")
        else:
            logger.info("Live Trading Executor - No paper trading wrapper needed")

    async def place_order(self, symbol: str, side: str, size: Decimal, price: Decimal,
                         tp_price: Optional[Decimal] = None, sl_price: Optional[Decimal] = None,
                         tsl_offset: Optional[Decimal] = None, **kwargs) -> Dict[str, Any]:
        """
        Place an order - routes to paper trading if in DRY RUN mode

        Args:
            symbol: Trading pair
            side: 'buy' or 'sell'
            size: Position size
            price: Entry price
            tp_price: Take profit price
            sl_price: Stop loss price
            tsl_offset: Trailing stop offset
            **kwargs: Additional parameters

        Returns:
            Order execution result
        """
        if self.paper_trading and is_paper_trading_enabled():
            # Route to paper trading
            paper_integration = get_paper_trading_integration()
            if paper_integration:
                logger.info(f"[DRY RUN] 📈 Intercepted order: {side.upper()} {size} {symbol} at ${price}")
                return await paper_integration.place_order(
                    symbol=symbol,
                    side=side,
                    size=size,
                    price=price,
                    tp_price=tp_price,
                    sl_price=sl_price,
                    tsl_offset=tsl_offset
                )

        # Route to real executor
        return await self.real_executor.place_order(
            symbol=symbol,
            side=side,
            size=size,
            price=price,
            tp_price=tp_price,
            sl_price=sl_price,
            tsl_offset=tsl_offset,
            **kwargs
        )

    async def close_position(self, position_id: str, exit_price: Decimal,
                           reason: str = 'manual', **kwargs) -> Dict[str, Any]:
        """
        Close a position - routes to paper trading if in DRY RUN mode

        Args:
            position_id: Position identifier
            exit_price: Exit price
            reason: Close reason
            **kwargs: Additional parameters

        Returns:
            Position closure result
        """
        if self.paper_trading and is_paper_trading_enabled():
            # Route to paper trading
            paper_integration = get_paper_trading_integration()
            if paper_integration:
                logger.info(f"[DRY RUN] 📉 Intercepted close: {position_id} at ${exit_price}")
                return await paper_integration.close_position(
                    position_id=position_id,
                    exit_price=exit_price,
                    reason=reason
                )

        # Route to real executor
        return await self.real_executor.close_position(
            position_id=position_id,
            exit_price=exit_price,
            reason=reason,
            **kwargs
        )

    async def get_positions(self, **kwargs) -> List[Dict[str, Any]]:
        """
        Get current positions

        Returns:
            List of current positions
        """
        if self.paper_trading and is_paper_trading_enabled():
            # Get from paper trading
            paper_integration = get_paper_trading_integration()
            if paper_integration:
                stats = paper_integration.get_stats()
                return stats['open_positions']

        # Get from real executor
        return await self.real_executor.get_positions(**kwargs)

    async def get_balance(self, **kwargs) -> Dict[str, Any]:
        """
        Get account balance

        Returns:
            Account balance information
        """
        if self.paper_trading and is_paper_trading_enabled():
            # Get from paper trading
            paper_integration = get_paper_trading_integration()
            if paper_integration:
                stats = paper_integration.get_stats()
                return {
                    'total_balance': stats['balance']['current'],
                    'available_balance': stats['balance']['available'],
                    'unrealized_pnl': stats['positions']['unrealized_pnl'],
                    'margin_used': 0.0,
                    'margin_free': stats['balance']['available'],
                    'paper_trading': True,
                    'mode': 'DRY RUN'
                }

        # Get from real executor
        return await self.real_executor.get_balance(**kwargs)

    async def update_prices(self, price_updates: Dict[str, Decimal]):
        """
        Update prices for positions

        Args:
            price_updates: Dictionary of symbol -> price
        """
        if self.paper_trading and is_paper_trading_enabled():
            # Update paper trading prices
            paper_integration = get_paper_trading_integration()
            if paper_integration:
                await paper_integration.update_prices(price_updates)

        # Also update real executor if needed
        if hasattr(self.real_executor, 'update_prices'):
            await self.real_executor.update_prices(price_updates)

    def __getattr__(self, name):
        """
        Delegate any other attributes to the real executor
        """
        return getattr(self.real_executor, name)


def wrap_executor(executor) -> Any:
    """
    Wrap an executor with paper trading functionality if needed

    Args:
        executor: The real trading executor

    Returns:
        Wrapped executor or original executor
    """
    # Check if we're in paper trading mode
    if hasattr(executor, 'paper_trading') and executor.paper_trading:
        return PaperTradingExecutorWrapper(executor)

    # Check if execute_trades is False (indicating DRY RUN)
    if hasattr(executor, 'execute_trades') and not executor.execute_trades:
        return PaperTradingExecutorWrapper(executor)

    # Return original executor for live trading
    return executor
