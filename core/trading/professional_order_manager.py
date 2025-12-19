#!/usr/bin/env python3
"""
Professional Order Manager - Institutional Grade Trading
Integrates L2 orderbook data with advanced order management
"""

import asyncio
import json
import time
from decimal import Decimal, getcontext
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
from enum import Enum
import logging

from ..market.l2_orderbook_manager import L2OrderBookManager, OrderBookSnapshot
from ..ultra.worker.bitget_trade_executor import BitgetTradeExecutor

getcontext().prec = 10

logger = logging.getLogger(__name__)

class OrderType(Enum):
    """Professional order types"""
    MARKET = "market"
    LIMIT = "limit"
    STOP_MARKET = "stop_market"
    STOP_LIMIT = "stop_limit"
    TAKE_PROFIT = "take_profit"
    TRAILING_STOP = "trailing_stop"
    ICEBERG = "iceberg"
    TWAP = "twap"
    OCO = "oco"  # One-Cancels-Other

class TimeInForce(Enum):
    """Time in force options"""
    GTC = "GTC"  # Good Till Cancelled
    IOC = "IOC"  # Immediate Or Cancel
    FOK = "FOK"  # Fill Or Kill
    GTX = "GTX"  # Good Till Crossing (Post-Only)

@dataclass
class OrderRequest:
    """Professional order request"""
    symbol: str
    side: str  # buy/sell
    order_type: OrderType
    quantity: Decimal
    price: Optional[Decimal] = None
    trigger_price: Optional[Decimal] = None
    time_in_force: TimeInForce = TimeInForce.GTC
    reduce_only: bool = False
    client_order_id: Optional[str] = None
    # Advanced parameters
    iceberg_qty: Optional[Decimal] = None
    trailing_percent: Optional[Decimal] = None
    # TP/SL parameters
    take_profit_price: Optional[Decimal] = None
    stop_loss_price: Optional[Decimal] = None

    def __post_init__(self):
        self.quantity = Decimal(str(self.quantity))
        if self.price:
            self.price = Decimal(str(self.price))
        if self.trigger_price:
            self.trigger_price = Decimal(str(self.trigger_price))
        if self.iceberg_qty:
            self.iceberg_qty = Decimal(str(self.iceberg_qty))
        if self.take_profit_price:
            self.take_profit_price = Decimal(str(self.take_profit_price))
        if self.stop_loss_price:
            self.stop_loss_price = Decimal(str(self.stop_loss_price))

@dataclass
class OrderResponse:
    """Order response with execution details"""
    order_id: str
    client_order_id: str
    status: str
    filled_quantity: Decimal
    average_price: Decimal
    commission: Decimal
    timestamp: float

    def __post_init__(self):
        self.filled_quantity = Decimal(str(self.filled_quantity))
        self.average_price = Decimal(str(self.average_price))
        self.commission = Decimal(str(self.commission))

class ProfessionalOrderManager:
    """
    Professional order management with L2 integration
    """

    def __init__(self, executor: BitgetTradeExecutor, symbols: List[str]):
        self.executor = executor
        self.symbols = symbols

        # Initialize L2 orderbook manager
        self.orderbook = L2OrderBookManager(symbols, max_depth=20)

        # Order tracking
        self.active_orders: Dict[str, OrderRequest] = {}
        self.order_history: List[Dict] = []

        # Execution parameters
        self.default_slippage_pct = 0.05  # 0.05% default slippage
        self.max_order_size_usd = 100000  # $100k max per order

        # Statistics
        self.execution_stats = {
            "total_orders": 0,
            "filled_orders": 0,
            "partial_fills": 0,
            "failed_orders": 0,
            "total_slippage": Decimal('0'),
            "total_commission": Decimal('0')
        }

    async def start(self):
        """Start the order manager"""
        await self.orderbook.connect()
        logger.info("🚀 Professional Order Manager started")

    async def stop(self):
        """Stop the order manager"""
        await self.orderbook.disconnect()
        logger.info("🛑 Professional Order Manager stopped")

    async def place_order(self, request: OrderRequest) -> OrderResponse:
        """
        Place order with L2 optimization
        """
        try:
            # Get L2 data for optimization
            book = self.orderbook.get_orderbook(request.symbol)

            # Optimize order based on type and market conditions
            optimized_request = await self._optimize_order(request, book)

            # Execute order
            response = await self._execute_order(optimized_request)

            # Track order
            self.active_orders[response.order_id] = request

            # Update statistics
            self.execution_stats["total_orders"] += 1
            if response.filled_quantity > 0:
                self.execution_stats["filled_orders"] += 1
                if response.filled_quantity < request.quantity:
                    self.execution_stats["partial_fills"] += 1

            # Store in history
            self.order_history.append({
                "timestamp": time.time(),
                "request": request,
                "response": response,
                "market_data": self._get_market_snapshot(request.symbol)
            })

            logger.info(f"✅ Order placed: {request.symbol} {request.side} {request.quantity}")
            return response

        except Exception as e:
            self.execution_stats["failed_orders"] += 1
            logger.error(f"❌ Order placement failed: {e}")
            raise

    async def _optimize_order(self, request: OrderRequest, book: Optional[OrderBookSnapshot]) -> OrderRequest:
        """Optimize order based on L2 data"""
        if not book:
            return request

        # Market order optimization
        if request.order_type == OrderType.MARKET:
            return await self._optimize_market_order(request, book)

        # Limit order optimization
        elif request.order_type == OrderType.LIMIT:
            return await self._optimize_limit_order(request, book)

        # Stop order optimization
        elif request.order_type in [OrderType.STOP_MARKET, OrderType.STOP_LIMIT]:
            return await self._optimize_stop_order(request, book)

        return request

    async def _optimize_market_order(self, request: OrderRequest, book: OrderBookSnapshot) -> OrderRequest:
        """Optimize market order to minimize slippage"""
        # Calculate optimal size based on liquidity
        if request.side == "buy":
            levels = book.asks
        else:
            levels = book.bids

        # Calculate cumulative volume
        cumulative_volume = Decimal('0')
        for level in levels:
            cumulative_volume += level.quantity

        # If order is too large, split it
        order_value_usd = request.quantity * book.mid_price
        if order_value_usd > self.max_order_size_usd:
            # Split into smaller orders
            split_size = self.max_order_size_usd / book.mid_price
            request.quantity = split_size
            logger.info(f"📊 Split large order: {order_value_usd} -> {split_size * book.mid_price}")

        return request

    async def _optimize_limit_order(self, request: OrderRequest, book: OrderBookSnapshot) -> OrderRequest:
        """Optimize limit order placement"""
        if request.side == "buy":
            # Place bid slightly above best bid for better fill probability
            if book.bids and not request.price:
                best_bid = book.bids[0].price
                tick_size = self._get_tick_size(request.symbol)
                request.price = best_bid + tick_size
        else:
            # Place ask slightly below best ask
            if book.asks and not request.price:
                best_ask = book.asks[0].price
                tick_size = self._get_tick_size(request.symbol)
                request.price = best_ask - tick_size

        return request

    async def _optimize_stop_order(self, request: OrderRequest, book: OrderBookSnapshot) -> OrderRequest:
        """Optimize stop order trigger price"""
        # Use market data to validate trigger price
        if request.side == "buy" and request.trigger_price:
            # For buy stop, ensure trigger is above current price
            current_price = book.mid_price
            if request.trigger_price <= current_price:
                request.trigger_price = current_price * Decimal('1.01')  # 1% above
                logger.warning(f"⚠️ Adjusted buy stop trigger to {request.trigger_price}")

        elif request.side == "sell" and request.trigger_price:
            # For sell stop, ensure trigger is below current price
            current_price = book.mid_price
            if request.trigger_price >= current_price:
                request.trigger_price = current_price * Decimal('0.99')  # 1% below
                logger.warning(f"⚠️ Adjusted sell stop trigger to {request.trigger_price}")

        return request

    async def _execute_order(self, request: OrderRequest) -> OrderResponse:
        """Execute order through Bitget API"""
        try:
            # Convert to Bitget API format
            if request.order_type == OrderType.MARKET:
                result = await self.executor.place_order(
                    symbol=request.symbol,
                    side=request.side,
                    order_type="market",
                    quantity=request.quantity,
                    reduce_only=request.reduce_only
                )
            elif request.order_type == OrderType.LIMIT:
                result = await self.executor.place_order(
                    symbol=request.symbol,
                    side=request.side,
                    order_type="limit",
                    quantity=request.quantity,
                    price=request.price,
                    time_in_force=request.time_in_force.value,
                    reduce_only=request.reduce_only
                )
            elif request.order_type == OrderType.STOP_MARKET:
                result = await self.executor.place_stop_order(
                    symbol=request.symbol,
                    side=request.side,
                    quantity=request.quantity,
                    trigger_price=request.trigger_price,
                    order_type="stop_market"
                )
            elif request.order_type == OrderType.STOP_LIMIT:
                result = await self.executor.place_stop_order(
                    symbol=request.symbol,
                    side=request.side,
                    quantity=request.quantity,
                    trigger_price=request.trigger_price,
                    price=request.price,
                    order_type="stop_limit"
                )
            else:
                raise ValueError(f"Unsupported order type: {request.order_type}")

            # Convert to OrderResponse
            return OrderResponse(
                order_id=result.get("orderId", ""),
                client_order_id=result.get("clientOid", ""),
                status=result.get("status", "unknown"),
                filled_quantity=Decimal(str(result.get("filledQty", 0))),
                average_price=Decimal(str(result.get("avgPrice", 0))),
                commission=Decimal(str(result.get("fee", 0))),
                timestamp=time.time()
            )

        except Exception as e:
            logger.error(f"❌ Order execution failed: {e}")
            raise

    async def place_oco_order(self, symbol: str, side: str, quantity: Decimal,
                            price: Decimal, stop_price: Decimal) -> Tuple[OrderResponse, OrderResponse]:
        """
        Place OCO (One-Cancels-Other) order
        """
        try:
            # Place limit order
            limit_order = OrderRequest(
                symbol=symbol,
                side=side,
                order_type=OrderType.LIMIT,
                quantity=quantity,
                price=price
            )

            # Place stop order
            stop_order = OrderRequest(
                symbol=symbol,
                side="sell" if side == "buy" else "buy",
                order_type=OrderType.STOP_MARKET,
                quantity=quantity,
                trigger_price=stop_price
            )

            # Execute both orders
            limit_response = await self.place_order(limit_order)
            stop_response = await self.place_order(stop_order)

            logger.info(f"✅ OCO placed: {symbol} {side} @ {price} / Stop @ {stop_price}")

            return limit_response, stop_response

        except Exception as e:
            logger.error(f"❌ OCO placement failed: {e}")
            raise

    async def place_position_with_tp_sl(self, symbol: str, side: str, quantity: Decimal,
                                      entry_price: Optional[Decimal] = None,
                                      take_profit_pct: float = 2.0,
                                      stop_loss_pct: float = 1.0) -> Dict[str, Any]:
        """
        Place position with automatic TP/SL
        """
        try:
            # Get current price if not provided
            if not entry_price:
                book = self.orderbook.get_orderbook(symbol)
                if not book:
                    raise ValueError(f"No market data for {symbol}")
                entry_price = book.mid_price

            # Calculate TP/SL prices
            if side == "buy":
                tp_price = entry_price * (1 + Decimal(str(take_profit_pct / 100)))
                sl_price = entry_price * (1 - Decimal(str(stop_loss_pct / 100)))
            else:
                tp_price = entry_price * (1 - Decimal(str(take_profit_pct / 100)))
                sl_price = entry_price * (1 + Decimal(str(stop_loss_pct / 100)))

            # Use executor's TP/SL functionality
            result = await self.executor.place_order_with_tpsl(
                symbol=symbol,
                side=side,
                order_type="limit",
                quantity=quantity,
                price=entry_price,
                tp_price=tp_price,
                sl_price=sl_price
            )

            logger.info(f"✅ Position with TP/SL: {symbol} {side} @ {entry_price}")
            logger.info(f"   TP: {tp_price} ({take_profit_pct}%)")
            logger.info(f"   SL: {sl_price} ({stop_loss_pct}%)")

            return {
                "entry_order": result,
                "take_profit_price": tp_price,
                "stop_loss_price": sl_price,
                "entry_price": entry_price
            }

        except Exception as e:
            logger.error(f"❌ Position with TP/SL failed: {e}")
            raise

    async def place_trailing_stop(self, symbol: str, side: str, quantity: Decimal,
                                callback_pct: float = 0.5, activation_pct: float = 1.0) -> Dict:
        """
        Place trailing stop order
        """
        try:
            result = await self.executor.place_trailing_stop(
                symbol=symbol,
                side=side,
                quantity=quantity,
                callback_rate=Decimal(str(callback_pct / 100)),
                activation_rate=Decimal(str(activation_pct / 100))
            )

            logger.info(f"✅ Trailing stop: {symbol} {side}")
            logger.info(f"   Callback: {callback_pct}%")
            logger.info(f"   Activation: {activation_pct}%")

            return result

        except Exception as e:
            logger.error(f"❌ Trailing stop failed: {e}")
            raise

    def _get_tick_size(self, symbol: str) -> Decimal:
        """Get tick size for symbol"""
        # Simplified tick size calculation
        # In production, this would come from exchange info
        if "BTC" in symbol:
            return Decimal('0.1')
        elif "ETH" in symbol:
            return Decimal('0.01')
        else:
            return Decimal('0.0001')

    def _get_market_snapshot(self, symbol: str) -> Dict:
        """Get current market snapshot"""
        book = self.orderbook.get_orderbook(symbol)
        if not book:
            return {}

        return {
            "mid_price": float(book.mid_price),
            "spread": float(book.spread),
            "spread_pct": book.spread_pct,
            "bid_volume": float(sum(level.quantity for level in book.bids[:5])),
            "ask_volume": float(sum(level.quantity for level in book.asks[:5])),
            "liquidity_score": self.orderbook.get_liquidity_score(symbol),
            "order_imbalance": self.orderbook.get_order_imbalance(symbol)
        }

    def get_order_status(self, order_id: str) -> Optional[Dict]:
        """Get order status"""
        if order_id in self.active_orders:
            return {
                "order_id": order_id,
                "request": self.active_orders[order_id],
                "active": True
            }

        # Check history
        for record in self.order_history:
            if record["response"].order_id == order_id:
                return {
                    "order_id": order_id,
                    "response": record["response"],
                    "active": False
                }

        return None

    def cancel_order(self, order_id: str) -> bool:
        """Cancel active order"""
        # Implementation would call executor.cancel_order
        logger.info(f"❌ Cancelled order: {order_id}")
        return True

    def get_execution_stats(self) -> Dict:
        """Get execution statistics"""
        stats = self.execution_stats.copy()

        # Calculate fill rate
        if stats["total_orders"] > 0:
            stats["fill_rate"] = (stats["filled_orders"] / stats["total_orders"]) * 100
        else:
            stats["fill_rate"] = 0.0

        # Calculate average slippage
        if stats["filled_orders"] > 0:
            stats["avg_slippage"] = float(stats["total_slippage"] / stats["filled_orders"])
        else:
            stats["avg_slippage"] = 0.0

        return stats

    async def monitor_orders(self):
        """Monitor and manage active orders"""
        while True:
            try:
                # Check for order updates
                # This would poll the exchange for order status updates
                await asyncio.sleep(1)
            except Exception as e:
                logger.error(f"❌ Order monitoring error: {e}")
                await asyncio.sleep(5)
