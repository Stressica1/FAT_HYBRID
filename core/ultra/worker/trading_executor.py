#!/usr/bin/env python3
"""
Trading Executor Module
=======================

Handles order execution, position management, and trade execution for trading workers.
Enhanced with advanced grid trading integration.
"""

import asyncio
import time
import os
from typing import Dict, List, Optional, Any, Tuple
from decimal import Decimal

from src.ultra.utils.lightweight_debug_suite import DebugSuite
from src.ultra.strategies.grid_trading_manager import (
    GridTradingManager,
    initialize_grid_manager,
)
from src.ultra.utils.safe_async_decorators import (
    safe_async,
    safe_async_trade,
    safe_async_market_data,
    safe_async_risk_management,
)

# Initialize debug suite for trading executor
debug = DebugSuite(
    log_file="trading_executor_debug.log",
    log_level="INFO",
    enable_console=False,
    enable_file=True,
)
debug.start_logging()
from src.ultra.worker.trade_executor.executor import BitgetTradeExecutor


class TradingExecutor:
    """Handles order execution and position management with grid trading integration"""

    def __init__(self, trade_executor: BitgetTradeExecutor):
        self.trade_executor = trade_executor
        self.active_positions: Dict[str, Dict[str, Any]] = {}
        self.pending_orders: Dict[str, Dict[str, Any]] = {}
        self.order_maps: Dict[str, Dict[str, Any]] = {}
        self.position_locks: Dict[str, asyncio.Lock] = {}

        # Initialize grid trading manager
        self.grid_manager: Optional[GridTradingManager] = None
        self.grid_enabled = os.getenv("GRID_TRADING_ENABLED", "true").lower() == "true"

        if self.grid_enabled:
            self.grid_manager = initialize_grid_manager(
                api_client=self.trade_executor.base_client, config_manager=self
            )
            print("🚀 Grid Trading Manager initialized in TradingExecutor")

    def get_position_lock(self, symbol: str) -> asyncio.Lock:
        """Get or create position lock for thread safety"""
        if symbol not in self.position_locks:
            self.position_locks[symbol] = asyncio.Lock()
        return self.position_locks[symbol]

    async def start_grid_trading(self, symbols: List[str]) -> bool:
        """Start grid trading for specified symbols"""
        if not self.grid_manager or not self.grid_enabled:
            print("⚠️ Grid trading not available or disabled")
            return False

        try:
            success = await self.grid_manager.start_grid_trading(symbols)
            if success:
                print(f"🚀 Grid trading started for {len(symbols)} symbols")
            else:
                print("❌ Failed to start grid trading")
            return success
        except Exception as e:
            print(f"❌ Error starting grid trading: {e}")
            return False

    async def stop_grid_trading(self):
        """Stop all grid trading"""
        if self.grid_manager:
            try:
                await self.grid_manager.stop_grid_trading()
                print("🛑 Grid trading stopped")
            except Exception as e:
                print(f"❌ Error stopping grid trading: {e}")

    async def get_grid_status(self) -> Dict[str, Any]:
        """Get grid trading status"""
        if self.grid_manager:
            return self.grid_manager.get_grid_status()
        return {"is_running": False, "message": "Grid trading not available"}

    async def add_grid_symbol(self, symbol: str) -> bool:
        """Add symbol to grid trading"""
        if self.grid_manager:
            return await self.grid_manager.add_symbol(symbol)
        return False

    async def remove_grid_symbol(self, symbol: str) -> bool:
        """Remove symbol from grid trading"""
        if self.grid_manager:
            return await self.grid_manager.remove_symbol(symbol)
        return False

    async def execute_market_order(
        self, symbol: str, side: str, size: float, leverage: int = 25
    ) -> Optional[Dict]:
        """Execute a market order"""
        try:
            async with self.get_position_lock(symbol):
                debug.info(
                    f"📈 Executing {side.upper()} market order for {symbol}: {size} @ {leverage}x"
                )

                order_result = await self.trade_executor.execute_market_order(
                    symbol=symbol, side=side, size=size, leverage=leverage
                )

                if order_result:
                    # Update position tracking
                    await self._update_position_after_order(symbol, order_result)
                    debug.info(
                        f"✅ Market order executed: {order_result.get('orderId')}"
                    )

                return order_result

        except Exception as e:
            debug.error(f"❌ Market order failed for {symbol}: {e}")
            return None

    async def execute_limit_order(
        self, symbol: str, side: str, size: float, price: float, leverage: int = 25
    ) -> Optional[Dict]:
        """Execute a limit order"""
        try:
            async with self.get_position_lock(symbol):
                debug.info(
                    f"📊 Executing {side.upper()} limit order for {symbol}: {size} @ {price} ({leverage}x)"
                )

                order_result = await self.trade_executor.execute_limit_order(
                    symbol=symbol, side=side, size=size, price=price, leverage=leverage
                )

                if order_result:
                    order_id = order_result.get("orderId")
                    if order_id:
                        self.pending_orders[order_id] = order_result
                        await self._update_order_maps(order_id, order_result, "pending")

                    debug.info(f"✅ Limit order placed: {order_id}")

                return order_result

        except Exception as e:
            debug.error(f"❌ Limit order failed for {symbol}: {e}")
            return None

    @safe_async_trade(default_return={"error": "Cancel failed"})
    async def cancel_order(self, symbol: str, order_id: str) -> bool:
        """Cancel an order"""
        try:
            async with self.get_position_lock(symbol):
                debug.info(f"🚫 Cancelling order {order_id} for {symbol}")

                cancel_result = await self.trade_executor.cancel_order(symbol, order_id)

                if cancel_result:
                    # Remove from pending orders
                    if order_id in self.pending_orders:
                        del self.pending_orders[order_id]
                    await self._update_order_maps(order_id, {}, "cancelled")

                    debug.info(f"✅ Order cancelled: {order_id}")
                    return True
                else:
                    debug.warning(f"⚠️ Order cancellation failed: {order_id}")
                    return False

        except Exception as e:
            debug.error(f"❌ Order cancellation error for {order_id}: {e}")
            return False

    @safe_async_trade(default_return={"error": "Close failed"})
    async def close_position(
        self, symbol: str, size: Optional[float] = None
    ) -> Optional[Dict]:
        """Close a position"""
        try:
            async with self.get_position_lock(symbol):
                position = self.active_positions.get(symbol)
                if not position:
                    debug.warning(f"⚠️ No active position found for {symbol}")
                    return None

                close_size = size or position.get("size", 0)
                if close_size <= 0:
                    debug.warning(f"⚠️ Invalid close size for {symbol}: {close_size}")
                    return None

                debug.info(f"🔒 Closing position for {symbol}: {close_size}")

                close_result = await self.trade_executor.close_position(
                    symbol, close_size
                )

                if close_result:
                    # Update position tracking
                    await self._update_position_after_close(symbol, close_result)
                    debug.info(f"✅ Position closed for {symbol}")

                return close_result

        except Exception as e:
            debug.error(f"❌ Position close failed for {symbol}: {e}")
            return None

    async def set_stop_loss(self, symbol: str, stop_price: float) -> Optional[Dict]:
        """Set stop loss for a position"""
        try:
            async with self.get_position_lock(symbol):
                debug.info(f"🛑 Setting stop loss for {symbol} @ {stop_price}")

                sl_result = await self.trade_executor.set_stop_loss(symbol, stop_price)

                if sl_result:
                    # Update position with SL
                    if symbol in self.active_positions:
                        self.active_positions[symbol]["stop_loss"] = stop_price
                    debug.info(f"✅ Stop loss set for {symbol}")

                return sl_result

        except Exception as e:
            debug.error(f"❌ Stop loss setup failed for {symbol}: {e}")
            return None

    async def set_take_profit(self, symbol: str, tp_price: float) -> Optional[Dict]:
        """Set take profit for a position"""
        try:
            async with self.get_position_lock(symbol):
                debug.info(f"🎯 Setting take profit for {symbol} @ {tp_price}")

                tp_result = await self.trade_executor.set_take_profit(symbol, tp_price)

                if tp_result:
                    # Update position with TP
                    if symbol in self.active_positions:
                        self.active_positions[symbol]["take_profit"] = tp_price
                    debug.info(f"✅ Take profit set for {symbol}")

                return tp_result

        except Exception as e:
            debug.error(f"❌ Take profit setup failed for {symbol}: {e}")
            return None

    @safe_async_market_data(default_return={})
    async def get_account_balance(self) -> Optional[Dict]:
        """Get account balance"""
        try:
            return await self.trade_executor.get_account_balance()
        except Exception as e:
            debug.error(f"❌ Balance fetch failed: {e}")
            return None

    @safe_async_market_data(default_return=[])
    async def get_positions(self) -> Optional[List[Dict]]:
        """Get all positions"""
        try:
            return await self.trade_executor.get_positions()
        except Exception as e:
            debug.error(f"❌ Positions fetch failed: {e}")
            return None

    async def get_open_orders(
        self, symbol: Optional[str] = None
    ) -> Optional[List[Dict]]:
        """Get open orders"""
        try:
            return await self.trade_executor.get_open_orders(symbol)
        except Exception as e:
            debug.error(f"❌ Open orders fetch failed: {e}")
            return None

    async def _update_position_after_order(self, symbol: str, order_result: Dict):
        """Update position tracking after order execution"""
        try:
            # This would be called after successful order execution
            # Implementation depends on the specific exchange response format
            pass
        except Exception as e:
            debug.error(f"Error updating position after order: {e}")

    async def _update_position_after_close(self, symbol: str, close_result: Dict):
        """Update position tracking after position close"""
        try:
            # Remove or update position after close
            if symbol in self.active_positions:
                # Update position size or remove if fully closed
                pass
        except Exception as e:
            debug.error(f"Error updating position after close: {e}")

    async def _update_order_maps(self, order_id: str, order_data: Dict, status: str):
        """Update order tracking maps"""
        try:
            if order_id not in self.order_maps:
                self.order_maps[order_id] = {}

            self.order_maps[order_id].update(order_data)
            self.order_maps[order_id]["status"] = status
            self.order_maps[order_id]["updated_at"] = time.time()

        except Exception as e:
            debug.error(f"Error updating order maps: {e}")

    def get_active_positions(self) -> Dict[str, Dict[str, Any]]:
        """Get all active positions"""
        return self.active_positions.copy()

    def get_pending_orders(self) -> Dict[str, Dict[str, Any]]:
        """Get all pending orders"""
        return self.pending_orders.copy()

    def get_position_info(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Get position info for a symbol"""
        return self.active_positions.get(symbol)

    def get_order_info(self, order_id: str) -> Optional[Dict[str, Any]]:
        """Get order info by order ID"""
        return self.order_maps.get(order_id)

    async def calculate_position_pnl(self, symbol: str) -> Optional[float]:
        """Calculate unrealized PnL for a position"""
        try:
            position = self.active_positions.get(symbol)
            if not position:
                return None

            # Get current market price
            current_price = position.get("current_price")
            entry_price = position.get("entry_price")
            size = position.get("size", 0)

            if not all([current_price, entry_price, size]):
                return None

            # Calculate PnL based on position side
            side = position.get("side", "long")
            if side.lower() == "long":
                pnl = (current_price - entry_price) * size
            else:  # short
                pnl = (entry_price - current_price) * size

            return pnl

        except Exception as e:
            debug.error(f"Error calculating position PnL for {symbol}: {e}")
            return None
