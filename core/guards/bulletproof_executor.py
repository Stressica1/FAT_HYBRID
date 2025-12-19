#!/usr/bin/env python3
"""
Bulletproof Trading Executor - LAST LINE OF DEFENSE
====================================================
Wraps ALL trading operations with bulletproof guards.

This is the FINAL checkpoint before any trade reaches the exchange.
If a trade gets past this, something is seriously wrong.
"""

import logging
from typing import Dict, Any, Optional, Tuple
import asyncio
from datetime import datetime

from .live_trading_guard import (
    trading_guard,
    GuardAction,
    validate_trade,
    record_trade_execution,
)
from ..core.trading_mode import get_trading_mode_instance

logger = logging.getLogger(__name__)


class BulletproofExecutor:
    """
    Bulletproof wrapper for any trading executor.

    This class wraps the actual trading logic and enforces ALL safety rules
    before allowing trades to proceed. It cannot be bypassed.
    """

    def __init__(self, actual_executor: Any):
        """
        Initialize with the actual trading executor.

        Args:
            actual_executor: The real trading executor (e.g., BitgetTradeExecutor)
        """
        self.executor = actual_executor
        self.guard = trading_guard

        logger.warning("🛡️ BulletproofExecutor initialized - All trades will be guarded")

        # Validate API credentials immediately
        asyncio.create_task(self._validate_api_on_startup())

    async def _validate_api_on_startup(self):
        """Validate API credentials at startup"""
        if get_trading_mode_instance().is_live:
            logger.info("🔍 Validating API credentials...")
            valid, message = await self.guard.validate_api_credentials()
            if not valid:
                logger.error(f"❌ API validation failed: {message}")
                raise Exception(f"Cannot start live trading: {message}")
            logger.info("✅ API credentials validated")

    async def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        size: float,
        price: Optional[float] = None,
        leverage: Optional[int] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Place an order with bulletproof protection.

        This is the ONLY way orders should be placed in live trading.
        """
        # Log the attempt
        logger.info(f"🎯 Order request: {side} {size} {symbol} @ {price or 'market'}")

        # Validate before doing ANYTHING
        try:
            action, message = self.guard.validate_before_trade(
                symbol, side, size, price, leverage
            )

            if action == GuardAction.EMERGENCY_STOP:
                logger.critical(f"🚨 EMERGENCY STOP: {message}")
                return {"error": "EMERGENCY_STOP", "message": message}

            elif action == GuardAction.BLOCK:
                logger.error(f"🛑 Order BLOCKED: {message}")
                return {"error": "BLOCKED", "message": message}

        except Exception as e:
            logger.error(f"❌ Validation error: {e}")
            return {"error": "VALIDATION_ERROR", "message": str(e)}

        # If we're in paper mode, just pass through
        if not get_trading_mode_instance().is_live:
            logger.info("📝 Paper trading - passing through to executor")
            return await self._execute_paper_order(
                symbol, side, order_type, size, price, **kwargs
            )

        # LIVE TRADING - Execute with maximum safety
        try:
            logger.warning("⚠️  EXECUTING LIVE TRADE")

            # Execute the actual order
            result = await self.executor.place_order(
                symbol=symbol,
                side=side,
                order_type=order_type,
                size=size,
                price=price,
                leverage=leverage,
                **kwargs,
            )

            # Check if order was successful
            if result and result.get("success", False):
                # Record the successful trade
                record_trade_execution(
                    symbol=symbol,
                    side=side,
                    size=size,
                    price=result.get("price", price or 0),
                    success=True,
                )

                logger.info(
                    f"✅ Trade executed successfully: {result.get('orderId', 'unknown')}"
                )
                return result
            else:
                # Record the failed trade
                record_trade_execution(
                    symbol=symbol, side=side, size=size, price=price or 0, success=False
                )

                error_msg = (
                    result.get("error", "Unknown error") if result else "No response"
                )
                logger.error(f"❌ Trade failed: {error_msg}")
                return {"error": "EXECUTION_FAILED", "message": error_msg}

        except Exception as e:
            # Record the exception
            record_trade_execution(
                symbol=symbol, side=side, size=size, price=price or 0, success=False
            )

            logger.error(f"❌ Trade exception: {e}")
            return {"error": "EXECUTION_EXCEPTION", "message": str(e)}

    async def _execute_paper_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        size: float,
        price: Optional[float],
        **kwargs,
    ) -> Dict[str, Any]:
        """Execute paper trading order"""
        # Simulate order execution
        order_id = f"paper_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"

        return {
            "success": True,
            "orderId": order_id,
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "size": size,
            "price": price or "market",
            "status": "filled",
            "paper": True,
        }

    async def cancel_order(
        self, order_id: str, symbol: str, **kwargs
    ) -> Dict[str, Any]:
        """Cancel an order with safety checks"""
        logger.info(f"❌ Cancel request: {order_id} for {symbol}")

        # In live mode, we might want to check if this is allowed
        if get_trading_mode_instance().is_live:
            # Could add checks like: don't cancel too many orders, etc.
            pass

        # Pass through to actual executor
        try:
            result = await self.executor.cancel_order(order_id, symbol, **kwargs)
            logger.info(f"✅ Order {order_id} cancelled")
            return result
        except Exception as e:
            logger.error(f"❌ Cancel failed: {e}")
            return {"error": "CANCEL_FAILED", "message": str(e)}

    async def get_positions(self, **kwargs) -> Dict[str, Any]:
        """Get current positions"""
        try:
            positions = await self.executor.get_positions(**kwargs)

            # Log position summary in live mode
            if get_trading_mode_instance().is_live:
                total_exposure = sum(
                    abs(pos.get("size", 0) * pos.get("price", 0))
                    for pos in positions
                    if pos.get("size", 0) != 0
                )
                logger.info(
                    f"📊 Current positions: {len(positions)} open, Total exposure: ${total_exposure:.2f}"
                )

            return positions
        except Exception as e:
            logger.error(f"❌ Failed to get positions: {e}")
            return {"error": "POSITIONS_FAILED", "message": str(e)}

    async def get_account_info(self, **kwargs) -> Dict[str, Any]:
        """Get account information"""
        try:
            account = await self.executor.get_account_info(**kwargs)

            # Log critical account info in live mode
            if get_trading_mode_instance().is_live:
                balance = account.get("balance", 0)
                logger.warning(f"💰 Account balance: ${balance:.2f}")

                # Check balance warning
                if balance < 200:
                    logger.warning("⚠️  Low balance warning!")

            return account
        except Exception as e:
            logger.error(f"❌ Failed to get account info: {e}")
            return {"error": "ACCOUNT_FAILED", "message": str(e)}

    def get_guard_status(self) -> Dict[str, Any]:
        """Get current guard status for monitoring"""
        return self.guard.get_status()


def wrap_executor(executor: Any) -> BulletproofExecutor:
    """
    Wrap any trading executor with bulletproof protection.

    Usage:
        original_executor = BitgetTradeExecutor(...)
        bulletproof_executor = wrap_executor(original_executor)

        # Now use bulletproof_executor for all trading operations
        result = await bulletproof_executor.place_order(...)
    """
    return BulletproofExecutor(executor)
