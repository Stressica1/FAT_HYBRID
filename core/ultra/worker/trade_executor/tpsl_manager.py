#!/usr/bin/env python3
"""
TPSL Management Module v2
==========================
Handles take profit and stop loss order management.
Uses composition with shared base client.
"""

print("DEBUG: tpsl_manager.py - File start")
import sys

sys.stdout.flush()

import asyncio
import logging
from typing import Dict, Any, List, Optional, Union
from decimal import Decimal
from datetime import datetime

logger = logging.getLogger(__name__)


class TPSLManager:
    """Manages take profit and stop loss orders."""

    def __init__(self, base_client):
        """Initialize with shared base client."""
        self.client = base_client
        self.API_VERSION = "v2"

    async def place_tpsl_order(
        self,
        symbol: str,
        product_type: str = "USDT-FUTURES",
        margin_coin: str = "USDT",
        margin_mode: str = "crossed",
        plan_type: str = None,  # "profit_plan" or "loss_plan"
        trigger_price: Union[str, Decimal] = None,
        hold_side: str = None,  # "long" or "short"
        size: Union[str, Decimal] = None,
        trigger_type: str = "mark_price",
        execute_price: Union[str, Decimal] = Decimal("0"),
        order_type: str = "limit",
        time_in_force: str = "GTC",
    ) -> Dict[str, Any]:
        """Place a TP/SL plan order using V2 API."""
        # V2 API uses symbol WITHOUT suffix
        if symbol.endswith("_UMCBL"):
            symbol = symbol.replace("_UMCBL", "")

        # Validate required parameters
        if plan_type is None:
            raise ValueError("plan_type is required")
        if trigger_price is None:
            raise ValueError("trigger_price is required")
        if hold_side is None:
            raise ValueError("hold_side is required")
        if size is None:
            raise ValueError("size is required")

        # V2 API endpoint for plan orders
        endpoint = f"/api/{self.API_VERSION}/mix/order/place-plan-order"

        # V2 API requires: side (buy/sell for closing position)
        # For TP/SL on existing position: close long = sell, close short = buy
        if plan_type in ("profit_plan", "loss_plan"):
            side = "sell" if hold_side == "long" else "buy"
        else:
            side = "sell" if hold_side == "long" else "buy"

        # V2 planType values: normal_plan, profit_plan, loss_plan, pos_profit, pos_loss, moving_plan, track_plan
        body = {
            "symbol": symbol,
            "productType": product_type,
            "marginMode": margin_mode,
            "marginCoin": margin_coin,
            "planType": plan_type,
            "triggerPrice": str(trigger_price),
            "side": side,
            "tradeSide": "close",  # Closing the position
            "size": str(size),
            "triggerType": trigger_type,
            "orderType": order_type,
        }

        # Only add executePrice for limit orders
        if order_type == "limit" and execute_price:
            body["executePrice"] = str(execute_price)

        response = await self.client._make_request("POST", endpoint, json_data=body)
        data = response.get("data", {})

        if data and data.get("orderId"):
            logger.info(
                f"✅ Plan order placed for {symbol}: {plan_type} @ {trigger_price}, orderId={data.get('orderId')}"
            )
        else:
            logger.error(
                f"❌ Plan order failed for {symbol}: {response.get('msg', 'Unknown error')}"
            )

        return data

    async def place_position_tpsl(
        self,
        symbol: str,
        product_type: str = "USDT-FUTURES",
        margin_coin: str = "USDT",
        hold_side: str = None,  # "long" or "short"
        size: Union[str, Decimal] = None,
        stop_loss_trigger_price: Optional[Union[str, Decimal]] = None,
        take_profit_trigger_price: Optional[Union[str, Decimal]] = None,
        trigger_type: str = "mark_price",
    ) -> Dict[str, Any]:
        """Place TP/SL for a position using V2 API dedicated endpoint."""
        # V2 API uses symbol WITHOUT suffix
        if symbol.endswith("_UMCBL"):
            symbol = symbol.replace("_UMCBL", "")

        # Validate required parameters
        if hold_side is None:
            raise ValueError("hold_side is required")
        if size is None:
            raise ValueError("size is required")
        if not stop_loss_trigger_price and not take_profit_trigger_price:
            raise ValueError(
                "At least one of stop_loss_trigger_price or take_profit_trigger_price is required"
            )

        results = {}

        # Use the dedicated position TP/SL endpoint
        endpoint = f"/api/{self.API_VERSION}/mix/order/place-tpsl-order"

        # Build request body - no planType needed for this endpoint
        body = {
            "symbol": symbol,
            "productType": product_type,
            "marginCoin": margin_coin,
            "holdSide": hold_side,
            "size": str(size),
            "triggerType": trigger_type,
        }

        # Add TP if provided
        if take_profit_trigger_price:
            body["takeProfitPrice"] = str(take_profit_trigger_price)

        # Add SL if provided
        if stop_loss_trigger_price:
            body["stopLossPrice"] = str(stop_loss_trigger_price)

        try:
            response = await self.client._make_request("POST", endpoint, json_data=body)
            data = response.get("data", {})

            # Parse response - this endpoint returns TP/SL orders together
            if data:
                if take_profit_trigger_price and data.get("tpOrderId"):
                    results["tp"] = {"orderId": data.get("tpOrderId")}
                    logger.info(
                        f"✅ TP VERIFIED for {symbol}: price={take_profit_trigger_price}, orderId={data.get('tpOrderId')}"
                    )

                if stop_loss_trigger_price and data.get("slOrderId"):
                    results["sl"] = {"orderId": data.get("slOrderId")}
                    logger.info(
                        f"✅ SL VERIFIED for {symbol}: price={stop_loss_trigger_price}, orderId={data.get('slOrderId')}"
                    )

                # If no order IDs returned, check for error
                if not data.get("tpOrderId") and not data.get("slOrderId"):
                    error_msg = response.get("msg", "No order IDs returned")
                    logger.error(f"❌ TP/SL FAILED for {symbol}: {error_msg}")
                    results["error"] = error_msg
            else:
                error_msg = response.get("msg", "No data returned")
                logger.error(f"❌ TP/SL FAILED for {symbol}: {error_msg}")
                results["error"] = error_msg

        except Exception as e:
            logger.error(f"Failed to place TP/SL for {symbol}: {e}")
            results["error"] = str(e)

        return results

    async def modify_tpsl_order(
        self,
        order_id: str,
        symbol: str,
        trigger_price: Union[str, Decimal],
        execute_price: Union[str, Decimal] = Decimal("0"),
        size: Optional[Union[str, Decimal]] = None,
    ) -> Dict[str, Any]:
        """Modify an existing TP/SL plan order."""
        endpoint = f"/api/{self.API_VERSION}/mix/plan/modifyPlan"

        body = {
            "orderId": order_id,
            "symbol": symbol,
            "triggerPrice": str(trigger_price),
            "executePrice": str(execute_price),
        }

        if size:
            body["size"] = str(size)

        response = await self.client._make_request("POST", endpoint, json_data=body)
        return response.get("data", {})

    async def cancel_tpsl_order(self, order_id: str, symbol: str) -> Dict[str, Any]:
        """Cancel a TP/SL plan order."""
        endpoint = f"/api/{self.API_VERSION}/mix/plan/cancelPlan"

        body = {"orderId": order_id, "symbol": symbol}

        response = await self.client._make_request("POST", endpoint, json_data=body)
        return response.get("data", {})

    async def cancel_position_tpsl(
        self,
        symbol: str,
        product_type: str = "USDT-FUTURES",
        margin_coin: str = "USDT",
        hold_side: str = None,  # "long" or "short"
    ) -> Dict[str, Any]:
        """Cancel TP/SL for a position."""
        # Validate required parameter
        if hold_side is None:
            raise ValueError("hold_side is required")

        endpoint = f"/api/{self.API_VERSION}/mix/position/cancelPositionTpSl"

        body = {
            "symbol": symbol,
            "productType": product_type,
            "marginCoin": margin_coin,
            "holdSide": hold_side,
        }

        response = await self.client._make_request("POST", endpoint, json_data=body)
        return response.get("data", {})

    async def get_tpsl_orders(
        self,
        symbol: Optional[str] = None,
        product_type: str = "USDT-FUTURES",
        margin_coin: str = "USDT",
        plan_type: Optional[str] = None,  # "profit_plan", "loss_plan", or None for both
        status: Optional[str] = None,  # "live", "partially_filled", "filled", etc.
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Get TP/SL plan orders."""
        endpoint = f"/api/{self.API_VERSION}/mix/plan/currentPlan"

        params = {
            "productType": product_type,
            "marginCoin": margin_coin,
            "limit": limit,
        }

        if symbol:
            params["symbol"] = symbol
        if plan_type:
            params["planType"] = plan_type
        if status:
            params["status"] = status

        response = await self.client._make_request("GET", endpoint, params=params)
        return response.get("data", [])

    async def get_position_tpsl(
        self,
        symbol: str,
        product_type: str = "USDT-FUTURES",
        margin_coin: str = "USDT",
        hold_side: str = None,  # "long" or "short"
    ) -> Dict[str, Any]:
        """Get TP/SL for a specific position."""
        # Validate required parameter
        if hold_side is None:
            raise ValueError("hold_side is required")

        endpoint = f"/api/{self.API_VERSION}/mix/position/getPositionTpSl"

        params = {
            "symbol": symbol,
            "productType": product_type,
            "marginCoin": margin_coin,
            "holdSide": hold_side,
        }

        response = await self.client._make_request("GET", endpoint, params=params)
        return response.get("data", {})

    async def place_trailing_stop(
        self,
        symbol: str,
        product_type: str = "USDT-FUTURES",
        margin_coin: str = "USDT",
        margin_mode: str = "crossed",
        hold_side: str = None,
        size: Union[str, Decimal] = None,
        callback_rate: Union[str, Decimal] = None,  # Callback rate in percentage
        activate_price: Optional[Union[str, Decimal]] = None,
        trigger_type: str = "mark_price",
    ) -> Dict[str, Any]:
        """Place a trailing stop order using V2 API."""
        # V2 API uses symbol WITHOUT suffix
        if symbol.endswith("_UMCBL"):
            symbol = symbol.replace("_UMCBL", "")

        # Validate required parameters
        if hold_side is None:
            raise ValueError("hold_side is required")
        if size is None:
            raise ValueError("size is required")
        if callback_rate is None:
            raise ValueError("callback_rate is required")

        # V2 API endpoint for trailing stop (track_plan type, timeout=30)
        endpoint = f"/api/{self.API_VERSION}/mix/order/place-plan-order"

        # Side for closing position
        side = "sell" if hold_side == "long" else "buy"

        body = {
            "symbol": symbol,
            "productType": product_type,
            "marginMode": margin_mode,
            "marginCoin": margin_coin,
            "planType": "track_plan",  # V2 trailing stop type
            "side": side,
            "tradeSide": "close",
            "size": str(size),
            "callbackRatio": str(callback_rate),  # V2 uses callbackRatio
            "triggerType": trigger_type,
            "orderType": "limit",
            "executePrice": "0",  # Required for limit orders - 0 means use trigger price
        }

        if activate_price:
            body["triggerPrice"] = str(activate_price)

        response = await self.client._make_request("POST", endpoint, json_data=body)
        data = response.get("data", {})

        if data and data.get("orderId"):
            logger.info(
                f"✅ Trailing stop placed for {symbol}: callback={callback_rate}%, orderId={data.get('orderId')}"
            )
        else:
            logger.warning(
                f"⚠️ Trailing stop may have failed for {symbol}: {response.get('msg', 'Check response')}"
            )

        return data

    def get_metrics(self) -> Dict[str, Any]:
        """Get TP/SL manager metrics."""
        return {"type": "tpsl_manager", "metrics": self.client.get_metrics()}
