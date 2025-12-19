#!/usr/bin/env python3
"""AI TP/SL Manager - Intelligent trailing stops based on orderbook dynamics"""

import asyncio
import logging
from decimal import Decimal
from typing import Dict, Any, Optional, List
import time

logger = logging.getLogger("AI_TPSL")


class AITPSLManager:
    """AI-powered TP/SL that adapts to market conditions"""

    def __init__(self, executor):
        self.executor = executor
        self.active_tpsl = {}  # Track active AI TP/SL for each position
        self.orderbook_cache = {}

    async def place_ai_tpsl(
        self, symbol: str, side: str, quantity: Decimal, entry_price: Decimal
    ) -> Dict[str, Any]:
        """Place AI TP/SL using intelligent trailing logic"""

        try:
            # Initial TP/SL levels based on volatility
            volatility = await self._get_volatility_score(symbol)

            # Dynamic TP/SL based on market conditions
            if volatility > 0.8:  # High volatility - wider stops
                tp_pct = 0.04  # 4% TP
                sl_pct = 0.015  # 1.5% SL
                trail_pct = 0.008  # 0.8% trail
            elif volatility > 0.5:  # Medium volatility
                tp_pct = 0.03  # 3% TP
                sl_pct = 0.01  # 1% SL
                trail_pct = 0.005  # 0.5% trail
            else:  # Low volatility - tighter stops
                tp_pct = 0.02  # 2% TP
                sl_pct = 0.008  # 0.8% SL
                trail_pct = 0.003  # 0.3% trail

            # Calculate initial prices
            if side.lower() == "long":
                tp_price = entry_price * Decimal(str(1 + tp_pct))
                sl_price = entry_price * Decimal(str(1 - sl_pct))
                tp_side = "sell"
                sl_side = "sell"
            else:
                tp_price = entry_price * Decimal(str(1 - tp_pct))
                sl_price = entry_price * Decimal(str(1 + sl_pct))
                tp_side = "buy"
                sl_side = "buy"

            logger.info(
                f"🤖 AI TP/SL for {symbol} {side}: "
                f"Volatility={volatility:.2f}, TP={tp_pct*100:.1f}%, SL={sl_pct*100:.1f}%"
            )

            # Place initial TP/SL orders
            tp_order = await self.executor.place_limit_order(
                symbol=symbol,
                side=tp_side,
                price=tp_price,
                quantity=quantity,
                reduce_only=True,
            )

            sl_order = await self.executor.place_limit_order(
                symbol=symbol,
                side=sl_side,
                price=sl_price,
                quantity=quantity,
                reduce_only=True,
            )

            if tp_order and sl_order:
                # Start AI trailing task
                position_key = f"{symbol}_{side}"
                self.active_tpsl[position_key] = {
                    "tp_order_id": tp_order.get("data", {}).get("orderId"),
                    "sl_order_id": sl_order.get("data", {}).get("orderId"),
                    "entry_price": entry_price,
                    "quantity": quantity,
                    "side": side,
                    "trail_pct": trail_pct,
                    "highest_price": entry_price if side == "long" else entry_price,
                    "lowest_price": entry_price if side == "short" else entry_price,
                    "last_update": time.time(),
                }

                # Start trailing task
                asyncio.create_task(self._trail_stop_loss(position_key))

                return {
                    "success": True,
                    "tp_order_id": self.active_tpsl[position_key]["tp_order_id"],
                    "sl_order_id": self.active_tpsl[position_key]["sl_order_id"],
                }

            return {"success": False, "error": "Failed to place initial TP/SL"}

        except Exception as e:
            logger.error(f"❌ AI TP/SL error: {e}")
            return {"success": False, "error": str(e)}

    async def _get_volatility_score(self, symbol: str) -> float:
        """Calculate volatility score from orderbook"""
        try:
            orderbook = await self.executor.fetch_orderbook(symbol, limit=20)

            if not orderbook or not orderbook.get("bids") or not orderbook.get("asks"):
                return 0.5  # Default medium volatility

            # Calculate spread volatility
            best_bid = float(orderbook["bids"][0][0])
            best_ask = float(orderbook["asks"][0][0])
            spread = best_ask - best_bid
            spread_pct = spread / best_bid

            # Calculate depth imbalance
            bid_volume = sum(float(b[1]) for b in orderbook["bids"][:5])
            ask_volume = sum(float(a[1]) for a in orderbook["asks"][:5])
            imbalance = abs(bid_volume - ask_volume) / (bid_volume + ask_volume)

            # Calculate wall strength
            max_bid_wall = max(float(b[1]) for b in orderbook["bids"][:10])
            max_ask_wall = max(float(a[1]) for a in orderbook["asks"][:10])
            wall_strength = max(max_bid_wall, max_ask_wall) / 1000000  # Normalize

            # Combine factors
            volatility = min(
                1.0, (spread_pct * 50 + imbalance * 0.5 + wall_strength * 0.1)
            )

            return volatility

        except Exception as e:
            logger.warning(f"Failed to calculate volatility: {e}")
            return 0.5

    async def _trail_stop_loss(self, position_key: str):
        """AI trailing stop loss logic"""
        try:
            while position_key in self.active_tpsl:
                tpsl_info = self.active_tpsl[position_key]
                symbol = position_key.rsplit("_", 1)[0]
                side = tpsl_info["side"]

                # Get current price
                ticker = await self.executor.get_ticker(symbol)
                if not ticker:
                    await asyncio.sleep(5)
                    continue

                current_price = Decimal(str(ticker.get("last", 0)))

                # Update highest/lowest prices
                if side == "long":
                    tpsl_info["highest_price"] = max(
                        tpsl_info["highest_price"], current_price
                    )

                    # Calculate new SL if price moved up
                    price_move = (
                        tpsl_info["highest_price"] - tpsl_info["entry_price"]
                    ) / tpsl_info["entry_price"]

                    if price_move > tpsl_info["trail_pct"]:
                        # Move SL up to trail percentage below highest
                        new_sl_price = tpsl_info["highest_price"] * Decimal(
                            str(1 - tpsl_info["trail_pct"])
                        )

                        # Cancel old SL and place new one
                        await self._update_stop_loss(position_key, new_sl_price, "sell")

                else:  # short
                    tpsl_info["lowest_price"] = min(
                        tpsl_info["lowest_price"], current_price
                    )

                    # Calculate new SL if price moved down
                    price_move = (
                        tpsl_info["entry_price"] - tpsl_info["lowest_price"]
                    ) / tpsl_info["entry_price"]

                    if price_move > tpsl_info["trail_pct"]:
                        # Move SL down to trail percentage above lowest
                        new_sl_price = tpsl_info["lowest_price"] * Decimal(
                            str(1 + tpsl_info["trail_pct"])
                        )

                        # Cancel old SL and place new one
                        await self._update_stop_loss(position_key, new_sl_price, "buy")

                await asyncio.sleep(10)  # Check every 10 seconds

        except Exception as e:
            logger.error(f"❌ Trailing error for {position_key}: {e}")

    async def _update_stop_loss(
        self, position_key: str, new_sl_price: Decimal, side: str
    ):
        """Update stop loss order"""
        try:
            tpsl_info = self.active_tpsl[position_key]

            # Cancel old SL order
            if tpsl_info["sl_order_id"]:
                await self.executor.cancel_order(
                    symbol=position_key.rsplit("_", 1)[0],
                    order_id=tpsl_info["sl_order_id"],
                )

            # Place new SL order
            new_sl_order = await self.executor.place_limit_order(
                symbol=position_key.rsplit("_", 1)[0],
                side=side,
                price=new_sl_price,
                quantity=tpsl_info["quantity"],
                reduce_only=True,
            )

            if new_sl_order and new_sl_order.get("code") == "00000":
                tpsl_info["sl_order_id"] = new_sl_order.get("data", {}).get("orderId")
                logger.info(
                    f"🤖 AI trailing SL updated for {position_key}: ${new_sl_price}"
                )

        except Exception as e:
            logger.error(f"❌ Failed to update SL: {e}")

    def remove_tpsl(self, position_key: str):
        """Remove TP/SL tracking for closed position"""
        if position_key in self.active_tpsl:
            del self.active_tpsl[position_key]
            logger.info(f"🤖 AI TP/SL removed for {position_key}")
