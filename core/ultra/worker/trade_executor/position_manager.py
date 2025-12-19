#!/usr/bin/env python3
"""
Position Management Module v2
=============================
Handles position tracking, P&L calculation, and position management.
Uses composition with shared base client.
"""

print("DEBUG: position_manager.py - File start")
import sys

sys.stdout.flush()

import asyncio
import logging
from typing import Dict, Any, List, Optional, Union
from decimal import Decimal
from datetime import datetime

logger = logging.getLogger(__name__)


class PositionManager:
    """Manages position tracking, closing, and information."""

    def __init__(self, base_client):
        """Initialize with shared base client."""
        self.client = base_client
        self.API_VERSION = "v2"

    async def get_all_positions(
        self, product_type: str = "USDT-FUTURES", margin_coin: str = "USDT"
    ) -> List[Dict[str, Any]]:
        """Get all open positions."""
        endpoint = f"/api/{self.API_VERSION}/mix/position/all-position"

        params = {"productType": product_type, "marginCoin": margin_coin}

        response = await self.client._make_request(
            "GET",
            endpoint,
            params=params,
        )
        return response.get("data", [])

    async def get_single_position(
        self, symbol: str, margin_coin: str = "USDT"
    ) -> Dict[str, Any]:
        """Get position for a specific symbol."""
        endpoint = f"/api/{self.API_VERSION}/mix/position/single-position"

        params = {"symbol": symbol, "marginCoin": margin_coin}

        response = await self.client._make_request(
            "GET",
            endpoint,
            params=params,
        )
        return response.get("data", {})

    async def close_position(
        self,
        symbol: str,
        margin_coin: str = "USDT",
        position_side: Optional[str] = None,
        size: Optional[Union[str, Decimal]] = None,
        price: Optional[Union[str, Decimal]] = None,
        order_type: str = "market",
    ) -> Dict[str, Any]:
        """Close a position (reduce or fully close)."""
        endpoint = f"/api/{self.API_VERSION}/mix/position/close-position"

        body = {"symbol": symbol, "marginCoin": margin_coin, "orderType": order_type}

        if position_side:
            body["positionSide"] = position_side
        if size:
            body["size"] = str(size)
        if price and order_type == "limit":
            body["price"] = str(price)

        response = await self.client._make_request(
            "POST",
            endpoint,
            json_data=body,
        )
        return response.get("data", {})

    async def set_leverage(
        self,
        symbol: str,
        leverage: int,
        margin_coin: str = "USDT",
        position_side: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Set leverage for a symbol."""
        endpoint = f"/api/{self.API_VERSION}/mix/position/set-leverage"

        body = {"symbol": symbol, "leverage": str(leverage), "marginCoin": margin_coin}

        if position_side:
            body["positionSide"] = position_side

        response = await self.client._make_request(
            "POST",
            endpoint,
            json_data=body,
        )
        return response.get("data", {})

    async def set_margin_mode(
        self,
        symbol: str,
        margin_mode: str,  # "isolated" or "crossed"
        margin_coin: str = "USDT",
    ) -> Dict[str, Any]:
        """Set margin mode for a symbol."""
        endpoint = f"/api/{self.API_VERSION}/mix/position/set-margin-mode"

        body = {"symbol": symbol, "marginCoin": margin_coin, "marginMode": margin_mode}

        response = await self.client._make_request(
            "POST",
            endpoint,
            json_data=body,
        )
        return response.get("data", {})

    async def get_position_history(
        self,
        symbol: Optional[str] = None,
        product_type: str = "USDT-FUTURES",
        margin_coin: str = "USDT",
        start_time: Optional[int] = None,
        end_time: Optional[int] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Get position history."""
        endpoint = f"/api/{self.API_VERSION}/mix/position/history-position"

        params = {
            "productType": product_type,
            "marginCoin": margin_coin,
            "limit": limit,
        }

        if symbol:
            params["symbol"] = symbol
        if start_time:
            params["startTime"] = start_time
        if end_time:
            params["endTime"] = end_time

        response = await self.client._make_request(
            "GET",
            endpoint,
            params=params,
        )
        return response.get("data", [])

    async def close_all_positions(
        self, product_type: str = "USDT-FUTURES", margin_coin: str = "USDT"
    ) -> List[Dict[str, Any]]:
        """Close all open positions."""
        positions = await self.get_all_positions(product_type, margin_coin)
        results = []

        for position in positions:
            if float(position.get("total", 0)) != 0:
                try:
                    result = await self.close_position(
                        symbol=position.get("symbol"), margin_coin=margin_coin
                    )
                    results.append(result)
                    logger.info(f"Closed position for {position.get('symbol')}")
                except Exception as e:
                    logger.error(
                        f"Failed to close position {position.get('symbol')}: {e}"
                    )

        return results

    def normalize_position(self, position: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize position data to standard format."""
        return {
            "symbol": position.get("symbol"),
            "size": float(position.get("total", 0)),
            "side": "long" if float(position.get("total", 0)) > 0 else "short",
            "entry_price": float(position.get("avrgPrice", 0)),
            "mark_price": float(position.get("markPrice", 0)),
            "unrealized_pnl": float(position.get("unrealizedPL", 0)),
            "notional_usd": abs(
                float(position.get("total", 0)) * float(position.get("markPrice", 0))
            ),
            "leverage": float(position.get("leverage", 1)),
            "margin_mode": position.get("posMode", "hedge_mode"),
            "margin": float(position.get("imr", 0)),
            "roe": float(position.get("roe", 0)),
            "timestamp": datetime.utcnow().isoformat(),
        }

    def get_metrics(self) -> Dict[str, Any]:
        """Get position manager metrics."""
        return {"type": "position_manager", "metrics": self.client.get_metrics()}
