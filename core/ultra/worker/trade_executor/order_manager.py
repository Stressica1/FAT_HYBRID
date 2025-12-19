#!/usr/bin/env python3
"""
Order Manager using Universal Working Client
===========================================
Replaces broken API client with working universal client.
"""

import asyncio
import logging
from typing import Dict, List, Any
from universal_working_client import UniversalBitgetClient

logger = logging.getLogger(__name__)


class OrderManager:
    """Order manager using working universal client"""

    def __init__(self, base_client, config: Dict = None):
        """Initialize with base client and optional config"""
        self.client = base_client
        self.config = config or {}
        self.API_VERSION = "v2"

        # Use universal client if base_client is not the universal one
        if not hasattr(base_client, "universal_client"):
            from universal_working_client import UniversalBitgetClient

            self.universal_client = UniversalBitgetClient()
        else:
            self.universal_client = base_client.universal_client

        logger.info("✅ OrderManager initialized with universal working client")

    async def get_pending_orders(self, symbol: str = None) -> List[Dict[str, Any]]:
        """Get pending orders using working client"""
        try:
            orders = await self.client.get_pending_orders(symbol)
            logger.info(f"✅ Pending orders retrieved: {len(orders)} orders")
            return orders

        except Exception as e:
            logger.error(f"❌ Pending orders retrieval failed: {e}")
            raise

    async def place_order(
        self, symbol: str, side: str, size: str, price: str = None, order_type: str = "limit", **kwargs
    ):
        """Place order using working client"""
        endpoint = f"/api/{self.API_VERSION}/mix/order/place-order"

        body: Dict[str, Any] = {
            "symbol": symbol,
            "productType": "USDT-FUTURES",
            "marginMode": kwargs.get("marginMode", "crossed"),
            "marginCoin": kwargs.get("marginCoin", "USDT"),
            "side": side,
            "orderType": order_type,
            "size": str(size),
            "tradeSide": kwargs.get("tradeSide", "open"),
            "quantityType": kwargs.get("quantityType", "base"),
            "timeInForce": kwargs.get("timeInForce", "GTC"),
        }

        if price is not None and str(price) != "":
            body["price"] = str(price)

        optional_keys = [
            "clientOrderId",
            "reduceOnly",
            "presetStopLossPrice",
            "presetTakeProfitPrice",
            "tpTriggerPrice",
            "tpTriggerType",
            "tpPrice",
            "tpPriceType",
            "slTriggerPrice",
            "slTriggerType",
            "slPrice",
            "slPriceType",
            "priceProtect",
        ]
        for k in optional_keys:
            if k in kwargs and kwargs[k] is not None:
                body[k] = kwargs[k]

        logger.info(f"📝 Placing order: {symbol} {side} size={size} type={order_type} price={price}")
        response = await self.client._make_request("POST", endpoint, json_data=body)
        return response

    async def cancel_order(self, order_id: str, symbol: str = None, client_order_id: str = None) -> Dict[str, Any]:
        """Cancel a specific order via Bitget V2 API."""
        endpoint = f"/api/{self.API_VERSION}/mix/order/cancel-order"

        body: Dict[str, Any] = {
            "productType": "USDT-FUTURES",
        }
        if symbol:
            body["symbol"] = symbol

        if order_id:
            body["orderId"] = order_id
        elif client_order_id:
            body["clientOrderId"] = client_order_id
        else:
            raise ValueError("Either order_id or client_order_id must be provided")

        logger.info(f"🧹 Cancel order requested: orderId={order_id} symbol={symbol}")
        return await self.client._make_request("POST", endpoint, json_data=body)

    async def cancel_all_orders(self, symbol: str = None) -> List[Dict[str, Any]]:
        """Cancel all pending orders (optionally for a symbol) via Bitget V2 API."""
        endpoint = f"/api/{self.API_VERSION}/mix/order/cancel-all-orders"

        body: Dict[str, Any] = {
            "productType": "USDT-FUTURES",
        }
        if symbol:
            body["symbol"] = symbol

        logger.info(f"🧹 Cancel ALL orders requested: symbol={symbol or 'ALL'}")
        return await self.client._make_request("POST", endpoint, json_data=body)
