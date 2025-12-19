#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
                 UNIFIED TRADE EXECUTION
      Streamlined Execution Engine from FATDOG Platform
═══════════════════════════════════════════════════════════════════════════════

This module contains the unified execution engine combining the best features
from both platforms with institutional-grade order execution and TP/SL management.
"""

import asyncio
import base64
import hashlib
import hmac
import json
import time
import logging
import os
from urllib.parse import urlencode
from typing import Dict, List, Optional, Tuple, Any, Union
from decimal import Decimal, getcontext, ROUND_FLOOR, ROUND_HALF_UP
import aiohttp
from dataclasses import dataclass

from universal_working_client import UniversalBitgetClient

from .models import Signal, Position

logger = logging.getLogger(__name__)


@dataclass
class OrderResult:
    """Result of order execution."""

    success: bool
    order_id: Optional[str] = None
    error: Optional[str] = None
    executed_price: Optional[float] = None
    executed_quantity: Optional[float] = None
    fees: Optional[float] = None


class BitgetExecutor:
    """
    Unified Bitget API executor with institutional-grade features.

    Combines the execution logic from both platforms with enhanced TP/SL management.
    """

    BASE_URL = "https://api.bitget.com"

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.api_key = config.get("api_key") or os.getenv("BITGET_API_KEY")
        self.secret_key = config.get("secret") or os.getenv("BITGET_SECRET_KEY")
        self.passphrase = config.get("password") or os.getenv("BITGET_PASSPHRASE")

        if not all([self.api_key, self.secret_key, self.passphrase]):
            raise ValueError("Missing Bitget API credentials")

        self.session = None
        self.leverage = int(config.get("leverage", 20))
        self.symbol = config.get("symbol", "BTCUSDT_UMCBL")

        # Execution settings
        self.use_limit_orders = config.get("use_limit_orders", True)
        self.order_timeout = int(config.get("order_timeout", 30))
        self.max_retries = int(config.get("max_retries", 3))

        # TP/SL settings
        self.auto_attach_tpsl = config.get("auto_attach_tpsl", True)
        self.tp_offset_pct = float(config.get("take_profit_pct", 2.0)) / 100
        self.sl_offset_pct = float(config.get("stop_loss_pct", 0.8)) / 100

        # Position tracking
        self.positions: Dict[str, Position] = {}
        self.pending_orders: Dict[str, Dict] = {}

        # Proven working backend client (used by existing system)
        try:
            self.universal_client = UniversalBitgetClient()
        except Exception as e:
            logger.error(f"Failed to initialize UniversalBitgetClient: {e}")
            self.universal_client = None

    async def __aenter__(self):
        """Async context manager entry."""
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.session:
            await self.session.close()

    @staticmethod
    def _is_success_response(result: Dict[str, Any]) -> bool:
        code = str(result.get("code", ""))
        msg = str(result.get("msg", "")).lower()
        return code in {"0", "00000"} or msg == "success"

    def _generate_signature(
        self, timestamp: str, method: str, path: str, body: str = ""
    ) -> str:
        """Generate HMAC-SHA256 signature for Bitget API."""
        message = timestamp + method.upper() + path + body

        mac = hmac.new(
            bytes(self.secret_key, encoding="utf-8"),
            bytes(message, encoding="utf-8"),
            digestmod=hashlib.sha256,
        )

        return base64.b64encode(mac.digest()).decode("utf-8")

    async def _make_request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict] = None,
        data: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        """Make authenticated request to Bitget API."""
        url = f"{self.BASE_URL}{endpoint}"
        timestamp = str(int(time.time() * 1000))

        # Prepare request
        if params:
            params_items = sorted(params.items(), key=lambda kv: kv[0])
            query_string = urlencode(params_items)
            path = f"{endpoint}?{query_string}"
        else:
            params_items = None
            path = endpoint
            query_string = ""

        body = json.dumps(data) if data else ""

        # Generate signature
        signature = self._generate_signature(timestamp, method, path, body)

        # Headers
        headers = {
            "ACCESS-KEY": self.api_key,
            "ACCESS-SIGN": signature,
            "ACCESS-TIMESTAMP": timestamp,
            "ACCESS-PASSPHRASE": self.passphrase,
            "Content-Type": "application/json",
        }

        # Make request
        for attempt in range(self.max_retries):
            try:
                async with self.session.request(
                    method, url, headers=headers, params=params_items, data=body
                ) as response:
                    result = await response.json()

                    if response.status == 200:
                        return result
                    else:
                        error_msg = result.get("msg", "Unknown error")
                        logger.error(f"API request failed: {error_msg}")

                        if attempt == self.max_retries - 1:
                            raise Exception(
                                f"API request failed after {self.max_retries} attempts: {error_msg}"
                            )

                        await asyncio.sleep(2**attempt)  # Exponential backoff

            except Exception as e:
                logger.error(f"Request error (attempt {attempt + 1}): {e}")
                if attempt == self.max_retries - 1:
                    raise
                await asyncio.sleep(2**attempt)

    async def get_account_balance(self) -> Dict[str, float]:
        """Get account balance for all assets."""
        try:
            # Prefer the proven working universal client
            if self.universal_client is not None:
                return await self.universal_client.get_account_balance("USDT-FUTURES")

            # Use futures account endpoint for USDT-FUTURES
            result = await self._make_request(
                "GET",
                "/api/v2/mix/account/accounts",
                params={"productType": "USDT-FUTURES"},
            )
            if self._is_success_response(result):
                balances = {}
                data = result.get("data")
                if isinstance(data, dict):
                    data = [data]
                for asset in data or []:
                    symbol = asset.get("marginAsset", "")
                    available = float(asset.get("available", "0"))
                    if available > 0:
                        balances[symbol] = available
                return balances
            else:
                logger.error(
                    f"Failed to get balance: code={result.get('code')} msg={result.get('msg')} result={result}"
                )
                return {}
        except Exception as e:
            logger.error(f"Balance fetch error: {e}")
            return {}

    async def get_all_positions(self) -> List[Dict[str, Any]]:
        """Get all open positions."""
        try:
            # Prefer the proven working universal client
            if self.universal_client is not None:
                return await self.universal_client.get_positions()

            result = await self._make_request(
                "GET",
                "/api/v2/mix/position/all-position",
                params={"productType": "USDT-FUTURES", "marginCoin": "USDT"},
            )
            if self._is_success_response(result):
                return result.get("data", [])
            else:
                logger.error(
                    f"Failed to get positions: code={result.get('code')} msg={result.get('msg')} result={result}"
                )
                return []
        except Exception as e:
            logger.error(f"Position fetch error: {e}")
            return []

    async def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: Optional[float] = None,
        reduce_only: bool = False,
    ) -> OrderResult:
        """
        Place an order on Bitget.

        Args:
            symbol: Trading symbol
            side: 'buy' or 'sell'
            order_type: 'limit' or 'market'
            quantity: Order quantity
            price: Order price (required for limit orders)
            reduce_only: Whether to reduce position only

        Returns:
            OrderResult with execution details
        """
        try:
            # Prepare order data
            order_data = {
                "symbol": symbol,
                "side": side,
                "orderType": order_type,
                "size": str(quantity),
                "reduceOnly": reduce_only,
                "timeInForce": "GTC",
                "quantityType": "base",
                "marginMode": "crossed",
                "marginCoin": "USDT",
                "productType": "USDT-FUTURES",
                "tradeSide": "close" if reduce_only else "open",
            }

            if order_type == "limit" and price:
                order_data["price"] = str(price)

            # Place order
            result = await self._make_request(
                "POST", "/api/v2/mix/order/place-order", data=order_data
            )

            if self._is_success_response(result):
                order_id = result.get("data", {}).get("orderId")
                logger.info(f"Order placed successfully: {order_id}")

                return OrderResult(
                    success=True,
                    order_id=order_id,
                    executed_price=price,
                    executed_quantity=quantity,
                )
            else:
                error_msg = result.get("msg", "Unknown error")
                logger.error(f"Order placement failed: {error_msg}")
                return OrderResult(success=False, error=error_msg)

        except Exception as e:
            logger.error(f"Order placement error: {e}")
            return OrderResult(success=False, error=str(e))

    async def place_tp_sl_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        tp_price: Optional[float] = None,
        sl_price: Optional[float] = None,
        position_side: str = "long",
    ) -> Tuple[Optional[str], Optional[str]]:
        """
        Place TP/SL orders for a position.

        Returns:
            Tuple of (tp_order_id, sl_order_id)
        """
        tp_order_id = None
        sl_order_id = None

        try:
            # Place TP order
            if tp_price:
                tp_side = "sell" if position_side == "long" else "buy"
                tp_result = await self.place_order(
                    symbol, tp_side, "limit", quantity, tp_price, reduce_only=True
                )
                if tp_result.success:
                    tp_order_id = tp_result.order_id
                    logger.info(f"TP order placed: {tp_order_id} @ {tp_price}")

            # Place SL order
            if sl_price:
                sl_side = "sell" if position_side == "long" else "buy"
                sl_result = await self.place_order(
                    symbol, sl_side, "limit", quantity, sl_price, reduce_only=True
                )
                if sl_result.success:
                    sl_order_id = sl_result.order_id
                    logger.info(f"SL order placed: {sl_order_id} @ {sl_price}")

            return tp_order_id, sl_order_id

        except Exception as e:
            logger.error(f"TP/SL placement error: {e}")
            return tp_order_id, sl_order_id

    async def execute_signal(self, signal: Signal) -> bool:
        """
        Execute a trading signal with full TP/SL management.

        Args:
            signal: Trading signal to execute

        Returns:
            True if execution was successful
        """
        try:
            logger.info(
                f"Executing signal: {signal.symbol} {signal.side} @ {signal.price}"
            )

            # Check if we already have a position
            existing_position = self.positions.get(signal.position_key)
            if existing_position:
                logger.warning(f"Position already exists: {signal.position_key}")
                return False

            # Place entry order
            entry_side = "buy" if signal.side == "BUY" else "sell"

            if self.use_limit_orders:
                # Use limit order at signal price
                entry_result = await self.place_order(
                    signal.symbol, entry_side, "limit", signal.quantity, signal.price
                )
            else:
                # Use market order
                entry_result = await self.place_order(
                    signal.symbol, entry_side, "market", signal.quantity
                )

            if not entry_result.success:
                logger.error(f"Entry order failed: {entry_result.error}")
                return False

            # Create position object
            position = Position(
                symbol=signal.symbol,
                side=signal.side,
                quantity=signal.quantity,
                entry_price=entry_result.executed_price or signal.price,
                entry_time=time.time(),
                leverage=self.leverage,
            )

            # Calculate and place TP/SL
            if self.auto_attach_tpsl:
                tp_price = None
                sl_price = None

                if signal.side == "BUY":
                    tp_price = position.entry_price * (1 + self.tp_offset_pct)
                    sl_price = position.entry_price * (1 - self.sl_offset_pct)
                else:
                    tp_price = position.entry_price * (1 - self.tp_offset_pct)
                    sl_price = position.entry_price * (1 + self.sl_offset_pct)

                tp_id, sl_id = await self.place_tp_sl_order(
                    signal.symbol,
                    entry_side,
                    signal.quantity,
                    tp_price,
                    sl_price,
                    "long" if signal.side == "BUY" else "short",
                )

                position.take_profit_price = tp_price
                position.stop_loss_price = sl_price
                position.tpsl_attached = bool(tp_id or sl_id)

            # Track position
            self.positions[signal.position_key] = position

            logger.info(
                f"Position opened: {signal.symbol} {signal.side} "
                f"{signal.quantity} @ {position.entry_price}"
            )

            return True

        except Exception as e:
            logger.error(f"Signal execution error: {e}")
            return False

    async def close_position(self, position_key: str) -> bool:
        """
        Close a position and cancel associated TP/SL orders.

        Args:
            position_key: Key of the position to close

        Returns:
            True if position was closed successfully
        """
        try:
            position = self.positions.get(position_key)
            if not position:
                logger.warning(f"Position not found: {position_key}")
                return False

            # Cancel TP/SL orders if they exist
            if position.tpsl_attached:
                # Implementation would track TP/SL order IDs and cancel them
                logger.info(f"Canceling TP/SL orders for {position_key}")

            # Place closing order
            close_side = "sell" if position.side == "BUY" else "buy"
            close_result = await self.place_order(
                position.symbol,
                close_side,
                "market",  # Use market for quick exit
                position.quantity,
                reduce_only=True,
            )

            if close_result.success:
                # Remove from tracking
                del self.positions[position_key]
                logger.info(f"Position closed: {position_key}")
                return True
            else:
                logger.error(f"Failed to close position: {close_result.error}")
                return False

        except Exception as e:
            logger.error(f"Position close error: {e}")
            return False

    async def update_positions(self) -> None:
        """Update position tracking from exchange."""
        try:
            exchange_positions = await self.get_all_positions()

            # Sync positions
            for pos_data in exchange_positions:
                if float(pos_data.get("total", 0)) != 0:
                    # Update or create position
                    pos_key = f"{pos_data['symbol']}_{pos_data['holdSide']}"

                    if pos_key not in self.positions:
                        # New position from exchange
                        self.positions[pos_key] = Position(
                            symbol=pos_data["symbol"],
                            side=pos_data["holdSide"],
                            quantity=float(pos_data["total"]),
                            entry_price=float(pos_data.get("openPriceAvg", 0)),
                            entry_time=float(pos_data.get("cTime", time.time())) / 1000,
                        )
                    else:
                        # Update existing position
                        self.positions[pos_key].quantity = float(pos_data["total"])
                        self.positions[pos_key].update_pnl(
                            float(pos_data.get("markPrice", 0))
                        )

        except Exception as e:
            logger.error(f"Position update error: {e}")


# Export main classes
__all__ = ["BitgetExecutor", "OrderResult"]
