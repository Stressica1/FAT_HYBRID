#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
                FATDOG PAPER TRADING INTEGRATION
            BRIDGE BETWEEN PAPER TRADER AND MAIN SYSTEM
═══════════════════════════════════════════════════════════════════════════════

This module provides integration between the main FATDOG trading system
and the paper trading simulation engine.
"""

import asyncio
import logging
from decimal import Decimal
from typing import Dict, Any, Optional
from datetime import datetime, timezone

from .paper_trader import PaperTrader

logger = logging.getLogger(__name__)

class PaperTradingIntegration:
    """
    Integration layer that intercepts trading calls and routes them
    through the paper trading simulator when in DRY RUN mode.
    """

    def __init__(self, initial_balance: Decimal = Decimal('10000')):
        self.paper_trader = PaperTrader(initial_balance=initial_balance)
        self.dashboard_task = None
        self.is_running = False

    async def initialize(self):
        """Initialize paper trading system"""
        logger.info("[DRY RUN] 📊 Initializing Paper Trading Integration...")
        self.is_running = True

        # Start real-time dashboard
        self.dashboard_task = asyncio.create_task(
            self.paper_trader.start_dashboard(update_interval=2.0)
        )

        logger.info("[DRY RUN] ✅ Paper Trading Integration initialized")

    async def place_order(self, symbol: str, side: str, size: Decimal, price: Decimal,
                         tp_price: Optional[Decimal] = None, sl_price: Optional[Decimal] = None,
                         tsl_offset: Optional[Decimal] = None) -> Dict[str, Any]:
        """
        Place an order through the paper trading simulator

        Returns:
            Order execution result with paper trading indicators
        """
        result = await self.paper_trader.place_order(
            symbol=symbol,
            side=side,
            size=size,
            price=price,
            tp_price=tp_price,
            sl_price=sl_price,
            tsl_offset=tsl_offset
        )

        # Add paper trading indicators
        if result.get('success'):
            result['paper_trading'] = True
            result['mode'] = 'DRY RUN'
            logger.info(f"[DRY RUN] 📈 Order simulated: {side.upper()} {size} {symbol} at ${price}")

        return result

    async def close_position(self, position_id: str, exit_price: Decimal, reason: str = 'manual') -> Dict[str, Any]:
        """
        Close a position through the paper trading simulator
        """
        result = await self.paper_trader.close_position(
            position_id=position_id,
            exit_price=exit_price,
            reason=reason
        )

        if result.get('success'):
            result['paper_trading'] = True
            result['mode'] = 'DRY RUN'
            logger.info(f"[DRY RUN] 📉 Position closed: {position_id} at ${exit_price}")

        return result

    async def update_prices(self, price_updates: Dict[str, Decimal]):
        """
        Update prices for all open positions
        """
        await self.paper_trader.update_prices(price_updates)

    def get_stats(self) -> Dict[str, Any]:
        """Get current paper trading statistics"""
        stats = self.paper_trader.get_realtime_stats()
        stats['paper_trading'] = True
        stats['mode'] = 'DRY RUN'
        return stats

    async def shutdown(self):
        """Shutdown paper trading system"""
        logger.info("[DRY RUN] 🛑 Shutting down Paper Trading Integration...")
        self.is_running = False

        if self.dashboard_task:
            self.dashboard_task.cancel()
            try:
                await self.dashboard_task
            except asyncio.CancelledError:
                pass

        # Export trades
        export_file = self.paper_trader.export_trades()
        logger.info(f"[DRY RUN] 📁 Trades exported to {export_file}")

        # Final stats
        final_stats = self.get_stats()
        logger.info(f"[DRY RUN] 📊 Final Stats - Net P&L: ${final_stats['performance']['net_pnl']:.2f}, "
                   f"Win Rate: {final_stats['performance']['win_rate']:.1f}%")

        logger.info("[DRY RUN] ✅ Paper Trading Integration shutdown complete")


# Global instance for paper trading
_paper_trading_integration: Optional[PaperTradingIntegration] = None

def get_paper_trading_integration() -> Optional[PaperTradingIntegration]:
    """Get the global paper trading integration instance"""
    return _paper_trading_integration

def is_paper_trading_enabled() -> bool:
    """Check if paper trading is enabled"""
    return _paper_trading_integration is not None and _paper_trading_integration.is_running

async def initialize_paper_trading(initial_balance: Decimal = Decimal('10000')):
    """Initialize the global paper trading integration"""
    global _paper_trading_integration

    if _paper_trading_integration is None:
        _paper_trading_integration = PaperTradingIntegration(initial_balance=initial_balance)
        await _paper_trading_integration.initialize()

    return _paper_trading_integration

async def shutdown_paper_trading():
    """Shutdown the global paper trading integration"""
    global _paper_trading_integration

    if _paper_trading_integration:
        await _paper_trading_integration.shutdown()
        _paper_trading_integration = None
