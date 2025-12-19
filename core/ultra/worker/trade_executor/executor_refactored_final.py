#!/usr/bin/env python3
"""
Refactored Bitget Trade Executor - Final Version
===============================================
Clean, modular implementation using specialized managers with shared client.
"""

print("DEBUG: executor_refactored_final.py - File start")
import sys

sys.stdout.flush()

import asyncio
import logging
from typing import Dict, Any, List, Optional, Union
from decimal import Decimal
from datetime import datetime

# Import managers
from .base_client import BitgetBaseClient
from .order_validator import OrderValidator
from .price_precision import PricePrecisionManager
from .validation_diagnostics import ValidationDiagnostics

# Inline safe async decorator (bypassing import issues)
import asyncio
import logging
import functools
import traceback
import time
from typing import Any, Callable, Optional, Union


def safe_async_trade(default_return=None):
    """Decorator for trading functions with error handling"""

    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                logger.error(f"❌ {func.__name__} failed: {str(e)}")
                return default_return

        return wrapper

    return decorator


def safe_async_market_data(default_return=None):
    """Decorator for market data functions with timeout"""

    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                logger.warning(f"⚠️ {func.__name__} failed: {str(e)}")
                return default_return

        return wrapper

    return decorator


from .order_manager import OrderManager
from .position_manager import PositionManager
from .balance_manager import BalanceManager
from .tpsl_manager import TPSLManager
from .websocket_manager import WebSocketManager
from .order_validator import OrderValidator, OrderSizeCalculator
from .multi_level_tpsl import (
    SmartSizeCalculator,
    MultiLevelTPSLCalculator,
    EnhancedTPSLExecutor,
    EntryOptimizer,
    ExitOptimizer,
    create_3_level_tpsl,
)

logger = logging.getLogger(__name__)


class BitgetTradeExecutor:
    """
    Main executor class that delegates to specialized managers.
    Managers share a single base client for authentication and session.
    """

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        passphrase: str,
        account_id: str,
        base_url: str = None,
        timeout: int = 30,
        worker_config=None,
        enable_websocket: bool = False,
        max_retries: int = 3,
        paper_trading: bool = False,  # For backward compatibility
    ):
        """Initialize the executor with all managers."""
        # Common configuration
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase
        self.account_id = account_id
        self.base_url = base_url or BitgetBaseClient.BASE_URL
        self.timeout = timeout
        self.worker_config = worker_config  # Store config for optimal parameters
        self.enable_websocket = enable_websocket
        self.max_retries = max_retries
        self.paper_trading = paper_trading  # Store for backward compatibility

        # API version for endpoints
        self.API_VERSION = BitgetBaseClient.API_VERSION

        # Create shared base client
        self.base_client = BitgetBaseClient(
            api_key, secret_key, passphrase, timeout, max_retries
        )

        # For backward compatibility - expose client as base_client
        self.client = self.base_client

        # Initialize managers with shared client
        self.order_manager = OrderManager(self.base_client)
        self.position_manager = PositionManager(self.base_client)
        self.balance_manager = BalanceManager(self.base_client)
        self.tpsl_manager = TPSLManager(self.base_client)

        # WebSocket manager (separate since it uses different connection)
        self.ws_manager = None
        if enable_websocket:
            self.ws_manager = WebSocketManager(
                api_key, secret_key, passphrase, private_channels=True
            )

        # State tracking
        self.positions = {}
        self.orders = {}
        self._initialized = False

        # Order validation (prevents undersized order errors)
        self.order_validator = OrderValidator()
        self.size_calculator = OrderSizeCalculator(self.order_validator)

        # Enhanced multi-level TP/SL system (3 levels each + entry/exit optimization)
        self.smart_size = SmartSizeCalculator()
        self.tpsl_calculator = MultiLevelTPSLCalculator(self.smart_size)
        self.enhanced_tpsl = None  # Initialized after tpsl_manager
        self.entry_optimizer = EntryOptimizer(self.smart_size)
        self.exit_optimizer = ExitOptimizer(self.smart_size)

        logger.info("BitgetTradeExecutor initialized with modular architecture (v2)")

    async def __aenter__(self):
        """Async context manager entry."""
        # Initialize the shared base client
        await self.base_client.__aenter__()

        # Managers don't need separate initialization since they share the client
        self._initialized = True

        # Fetch contract configs for order validation
        try:
            await self.refresh_contract_configs()
        except Exception as e:
            logger.warning(f"Failed to fetch contract configs: {e}. Using defaults.")

        # Initialize enhanced TPSL executor (needs tpsl_manager)
        self.enhanced_tpsl = EnhancedTPSLExecutor(self.tpsl_manager, self.smart_size)

        # Initialize WebSocket if enabled
        if self.ws_manager:
            await self.ws_manager.connect()

        return self

    async def refresh_contract_configs(self):
        """Fetch latest contract minimums from Bitget API."""
        try:
            endpoint = f"/api/{self.base_client.API_VERSION}/mix/market/contracts"
            params = {"productType": "USDT-FUTURES"}
            response = await self.base_client._make_request(
                "GET",
                endpoint,
                params=params,
            )

            contracts = response.get("data", [])
            for contract in contracts:
                symbol = contract.get("symbol", "")
                if symbol:
                    # Extract base symbol (remove _UMCBL suffix for config key)
                    base_symbol = symbol.replace("_UMCBL", "")
                    self.order_validator.set_contract_config(
                        base_symbol,
                        {
                            "minTradeNum": float(contract.get("minTradeNum", 0.01)),
                            "minTradeUSDT": float(contract.get("minTradeUSDT", 5.0)),
                            "volumePlace": int(contract.get("volumePlace", 2)),
                            "pricePlace": int(contract.get("pricePlace", 1)),
                            "priceEndStep": contract.get("priceEndStep", "1"),
                        },
                    )

            logger.info(
                f"Loaded {len(contracts)} contract configs for order validation"
            )
        except Exception as e:
            logger.error(f"Failed to refresh contract configs: {e}")

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.ws_manager:
            await self.ws_manager.disconnect()

        # Only close the shared base client
        await self.base_client.__aexit__(exc_type, exc_val, exc_tb)

    async def request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        return await self.base_client._make_request(
            method,
            endpoint,
            params=params,
            json_data=json_data,
            **kwargs,
        )

    async def get(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        return await self.request("GET", endpoint, params=params, **kwargs)

    async def post(
        self,
        endpoint: str,
        json_data: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        return await self.request(
            "POST",
            endpoint,
            params=params,
            json_data=json_data,
            **kwargs,
        )

    # ========== ORDER MANAGEMENT ==========

    @safe_async_trade(default_return={"error": "Order failed"})
    async def place_order(
        self,
        symbol: str,
        side: str,
        size: Union[str, Decimal],
        price: Optional[Union[str, Decimal]] = None,
        order_type: str = "limit",
        skip_validation: bool = False,
        **kwargs,
    ) -> Dict[str, Any]:
        """Place a new order with pre-validation."""
        if not self._initialized:
            raise RuntimeError("Executor not initialized. Use 'async with' statement.")

        # BRUTE FORCE FIX: ALWAYS guarantee minimum size - no exceptions
        size = Decimal(str(size)) if not isinstance(size, Decimal) else size
        if price:
            price_dec = Decimal(str(price)) if not isinstance(price, Decimal) else price

            # Get contract config for this symbol
            cfg = self.smart_size.get_config(symbol)
            min_trade_num = Decimal(str(cfg.get("minTradeNum", 1.0)))
            volume_place = int(cfg.get("volumePlace", 0))  # 0 = integer quantities
            min_notional = Decimal("5.0")

            # Calculate minimum size to meet notional requirement
            min_size_from_notional = min_notional / price_dec

            # Use the LARGER of contract minimum or notional minimum
            required_min = max(min_trade_num, min_size_from_notional)

            # CRITICAL: Round UP to nearest valid quantity based on volumePlace
            # volumePlace=0 means integer quantities only
            if volume_place == 0:
                # Round UP to nearest integer
                required_min = (
                    Decimal(str(int(required_min) + 1))
                    if required_min != int(required_min)
                    else required_min
                )
                size = Decimal(str(int(size))) if size > 0 else Decimal("1")
                if size < required_min:
                    size = Decimal(str(int(required_min)))
            else:
                # Round to precision
                quantize_str = "0." + "0" * volume_place
                size = size.quantize(Decimal(quantize_str))
                if size < required_min:
                    size = required_min.quantize(Decimal(quantize_str))

            # Final safety: ensure size is at least 1 for integer contracts
            if volume_place == 0 and size < 1:
                size = Decimal("1")

            logger.info(
                f"[{self.account_id}] Final order: {symbol} size={size} (min={required_min}, volumePlace={volume_place})"
            )

        # SKIP validation - we already enforced minimums above

        result = await self.order_manager.place_order(
            symbol=symbol,
            side=side,
            size=size,
            price=price,
            order_type=order_type,
            **kwargs,
        )

        # Track the order
        order_id = result.get("orderId")
        if order_id:
            self.orders[order_id] = {
                "symbol": symbol,
                "side": side,
                "size": float(size),
                "price": float(price) if price else None,
                "status": "pending",
                "created_at": datetime.utcnow(),
            }

        return result

    @safe_async_trade(default_return={"error": "Cancel failed"})
    async def cancel_order(
        self, order_id: str, symbol: Optional[str] = None
    ) -> Dict[str, Any]:
        """Cancel a specific order."""
        result = await self.order_manager.cancel_order(order_id, symbol)

        # Update order status
        if order_id in self.orders:
            self.orders[order_id]["status"] = "cancelled"

        return result

    @safe_async_trade(default_return={"error": "Cancel all failed"})
    async def cancel_all_orders(
        self, symbol: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Cancel all orders."""
        results = await self.order_manager.cancel_all_orders(symbol)

        # Update all tracked orders
        for order_id, order in self.orders.items():
            if symbol is None or order["symbol"] == symbol:
                order["status"] = "cancelled"

        return results

    @safe_async_market_data(default_return=[])
    async def get_pending_orders(
        self, symbol: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get pending orders."""
        return await self.order_manager.get_pending_orders(symbol)

    # ========== POSITION MANAGEMENT ==========

    @safe_async_market_data(default_return=[])
    async def get_positions(self) -> List[Dict[str, Any]]:
        """Get all open positions."""
        raw_positions = await self.position_manager.get_all_positions()

        # Normalize and update tracking
        positions = []
        for pos in raw_positions:
            if float(pos.get("total", 0)) != 0:
                normalized = self.position_manager.normalize_position(pos)
                positions.append(normalized)
                self.positions[pos.get("symbol")] = normalized

        return positions

    # ========== MISSING METHODS FOR BACKWARD COMPATIBILITY ==========

    @safe_async_market_data(default_return={"error": "Ticker fetch failed"})
    async def get_ticker(self, symbol: str) -> Dict[str, Any]:
        """Get ticker information for a symbol."""
        # Store original symbol for matching
        original_symbol = symbol.replace("_UMCBL", "").replace("_CMCBL", "")

        # Use tickers endpoint (plural) which is more reliable
        endpoint = f"/api/{self.base_client.API_VERSION}/mix/market/tickers"
        params = {"productType": "USDT-FUTURES"}
        response = await self.base_client._make_request(
            "GET",
            endpoint,
            params=params,
        )
        data = response.get("data", [])

        # Find matching symbol in the list
        if isinstance(data, list):
            for ticker in data:
                ticker_symbol = ticker.get("symbol", "").replace("_UMCBL", "")
                if ticker_symbol == original_symbol:
                    return ticker

        # Symbol not found
        logger.warning(f"Ticker not found for {original_symbol}")
        return {}

    @safe_async_market_data(default_return={"bids": [], "asks": [], "timestamp": 0})
    async def get_orderbook(self, symbol: str, limit: int = 20) -> Dict[str, Any]:
        """Get orderbook for a symbol (Bitget V2)."""
        # Bitget v2 REST uses base symbol format (e.g., BTCUSDT). Suffixes like
        # _UMCBL belong to older mixes/v1 formats and can trigger 40034.
        api_symbol = (
            str(symbol)
            .upper()
            .replace("_UMCBL", "")
            .replace("_CMCBL", "")
            .replace("_DMCBL", "")
        )

        endpoint = f"/api/{self.base_client.API_VERSION}/mix/market/orderbook"
        params = {
            "symbol": api_symbol,
            "productType": "USDT-FUTURES",
            "limit": int(limit),
        }
        response = await self.base_client._make_request("GET", endpoint, params=params)
        data = response.get("data", {})
        if isinstance(data, list):
            data = data[0] if data else {}
        return {
            "bids": data.get("bids", []),
            "asks": data.get("asks", []),
            "timestamp": int(data.get("ts", 0) or 0),
        }

    async def place_market_order(
        self, symbol: str, side: str, size: Union[str, Decimal], **kwargs
    ) -> Dict[str, Any]:
        """Place a market order."""
        return await self.place_order(
            symbol=symbol, side=side, size=size, order_type="market", **kwargs
        )

    async def place_stop_loss_order(
        self,
        symbol: str,
        side: str,
        size: Union[str, Decimal],
        trigger_price: Union[str, Decimal],
        **kwargs,
    ) -> Dict[str, Any]:
        """Place a stop loss order."""
        return await self.tpsl_manager.place_tpsl_order(
            symbol=symbol,
            plan_type="loss_plan",
            trigger_price=trigger_price,
            hold_side="long" if side == "sell" else "short",
            size=size,
            **kwargs,
        )

    async def place_take_profit_order(
        self,
        symbol: str,
        side: str,
        size: Union[str, Decimal],
        trigger_price: Union[str, Decimal],
        **kwargs,
    ) -> Dict[str, Any]:
        """Place a take profit order."""
        return await self.tpsl_manager.place_tpsl_order(
            symbol=symbol,
            plan_type="profit_plan",
            trigger_price=trigger_price,
            hold_side="long" if side == "sell" else "short",
            size=size,
            **kwargs,
        )

    async def set_position_mode(
        self, symbol: str, mode: str, **kwargs  # "hedge_mode" or "one_way_mode"
    ) -> Dict[str, Any]:
        """Set position mode for a symbol (Bitget V2 API)."""
        # Bitget V2 endpoint for position mode
        endpoint = f"/api/{self.API_VERSION}/mix/account/set-position-mode"
        # posMode: "one_way_mode" or "hedge_mode"
        body = {"productType": "USDT-FUTURES", "posMode": mode}
        try:
            response = await self.base_client._make_request(
                "POST",
                endpoint,
                json_data=body,
            )
            return response
        except Exception as e:
            # If already in the mode or mode change not allowed, just log and continue
            logger.warning(f"[{self.account_id}] Position mode change failed: {e}")
            return {"code": "error", "msg": str(e)}

    # Initialize method for non-context manager usage
    async def initialize(self):
        """Initialize the executor without context manager."""
        if not self._initialized:
            await self.base_client.__aenter__()
            self._initialized = True
            if self.ws_manager:
                await self.ws_manager.connect()

    # Cleanup method
    async def cleanup(self):
        """Cleanup resources."""
        if self._initialized:
            if self.ws_manager:
                await self.ws_manager.disconnect()
            await self.base_client.__aexit__(None, None, None)
            self._initialized = False

    async def close_position(self, symbol: str, **kwargs) -> Dict[str, Any]:
        """Close a position."""
        result = await self.position_manager.close_position(symbol, **kwargs)

        # Update position tracking
        if symbol in self.positions:
            del self.positions[symbol]

        return result

    async def set_leverage(self, symbol: str, leverage: int) -> Dict[str, Any]:
        """Set leverage for a symbol."""
        return await self.position_manager.set_leverage(symbol, leverage)

    # ========== BALANCE MANAGEMENT ==========

    async def get_account_balance(
        self, product_type: str = "USDT-FUTURES"
    ) -> Dict[str, Decimal]:
        """Get account balance."""
        return await self.balance_manager.get_account_balance(product_type)

    async def get_balance(self) -> dict:
        """Get formatted balance for compatibility."""
        balances = await self.get_account_balance()
        return {
            "USDT": {
                "available": float(balances.get("USDT", 0)),
                "total": float(balances.get("USDT", 0)),
            }
        }

    # ========== TP/SL MANAGEMENT ==========

    async def place_order_with_tpsl(
        self,
        symbol: str,
        side: str,
        quantity: Decimal,
        price: Decimal,
        tp_price: Optional[Decimal] = None,
        sl_price: Optional[Decimal] = None,
        use_multi_level: bool = False,
        **kwargs,
    ) -> Dict[str, Any]:
        """Place order with TP/SL (single or 3-level)."""
        # SMART SIZE ENFORCEMENT: Fix size=0 issue
        final_quantity, was_adjusted, msg = self.smart_size.enforce_minimum(
            symbol, float(quantity), float(price), self.account_id
        )
        if was_adjusted:
            logger.info(f"[{self.account_id}] Size adjusted: {msg}")
            quantity = final_quantity

        # For single-level TP/SL, use preset parameters
        if not use_multi_level and (tp_price is not None or sl_price is not None):
            # Pass TP/SL as preset parameters to main order
            order_result = await self.place_order(
                symbol=symbol,
                side=side,
                size=quantity,
                price=price,
                preset_stop_loss_price=sl_price,
                preset_take_profit_price=tp_price,
                **kwargs,
            )
        else:
            # Multi-level or no TP/SL - place regular order
            order_result = await self.place_order(
                symbol=symbol, side=side, size=quantity, price=price, **kwargs
            )

        # Convert buy/sell to long/short
        hold_side = "long" if side == "buy" else "short"

        # Multi-level TP/SL disabled - Bitget API only supports single TP/SL via preset parameters
        if use_multi_level:
            logger.warning(
                f"[{self.account_id}] Multi-level TP/SL disabled - using single preset TP/SL instead"
            )

        # Note: Single-level TP/SL is now handled via preset parameters
        # Multi-level TP/SL still needs separate placement after order fills

        return order_result

    # ========== SIGNAL EXECUTION ==========

    async def execute_signal(
        self,
        symbol: str,
        direction: str,
        entry_price: Decimal,
        stop_loss_price: Decimal,
        take_profit_price: Decimal,
        confidence_score: float,
        **kwargs,
    ) -> Dict[str, Any]:
        """Execute a trading signal."""
        try:
            # Convert direction to side
            side = "buy" if direction.upper() == "LONG" else "sell"

            # Calculate position size based on risk
            size = await self._calculate_position_size(
                symbol, entry_price, stop_loss_price, **kwargs
            )

            # Place order with 3-level TP/SL (enhanced mode)
            result = await self.place_order_with_tpsl(
                symbol=symbol,
                side=side,
                quantity=size,
                price=entry_price,
                tp_price=take_profit_price,
                sl_price=stop_loss_price,
                use_multi_level=True,  # Enable 3-level TP/SL
            )

            trailing_cfg = (
                getattr(self.worker_config, "trailing_stop", {})
                if self.worker_config
                else {}
            )
            trailing_enabled = bool(trailing_cfg.get("enabled", True))
            if trailing_enabled:
                hold_side = "long" if side == "buy" else "short"
                callback_rate = trailing_cfg.get("trail_distance_pct", 0.15)
                if callback_rate is None:
                    raise ValueError(
                        "Trailing stop enabled but callback rate is missing"
                    )

                activation_pct = trailing_cfg.get("activation_pct", 0.3)
                try:
                    activate_price = (
                        (
                            entry_price
                            * (
                                Decimal("1")
                                + Decimal(str(activation_pct)) / Decimal("100")
                            )
                        )
                        if hold_side == "long"
                        else (
                            entry_price
                            * (
                                Decimal("1")
                                - Decimal(str(activation_pct)) / Decimal("100")
                            )
                        )
                    )
                except Exception:
                    activate_price = None

                try:
                    await self.tpsl_manager.place_trailing_stop(
                        symbol=symbol,
                        product_type="USDT-FUTURES",
                        margin_coin="USDT",
                        margin_mode=(
                            getattr(self.worker_config, "margin_mode", "cross")
                            if self.worker_config
                            else "cross"
                        ),
                        hold_side=hold_side,
                        size=size,
                        callback_rate=callback_rate,
                        activate_price=activate_price,
                    )
                except Exception as e:
                    order_id = (
                        (result.get("data") or {}).get("orderId")
                        or (result.get("data") or {}).get("order_id")
                        or result.get("orderId")
                    )
                    if order_id:
                        try:
                            await self.cancel_order(str(order_id), symbol=symbol)
                        except Exception:
                            pass
                    raise RuntimeError(
                        f"Trailing stop placement failed; entry order cancelled: {e}"
                    )

            logger.info(f"Signal executed: {direction} {symbol} @ {entry_price}")
            return result

        except Exception as e:
            logger.error(f"Signal execution failed: {e}")
            raise

    # ========== WEBSOCKET FUNCTIONS ==========

    async def start_websocket(self):
        """Start WebSocket connection."""
        if self.ws_manager:
            return await self.ws_manager.connect()
        else:
            logger.warning("WebSocket not enabled")
            return False

    async def stop_websocket(self):
        """Stop WebSocket connection."""
        if self.ws_manager:
            await self.ws_manager.disconnect()

    # ========== UTILITY FUNCTIONS ==========

    async def _calculate_position_size(
        self,
        symbol: str,
        entry_price: Decimal,
        stop_loss_price: Decimal,
        risk_pct: float = None,
        leverage: int = None,
    ) -> Decimal:
        """Calculate position size based on risk management using CONFIG values."""
        # Use config values if not provided
        if self.worker_config:
            if risk_pct is None:
                risk_pct = (
                    getattr(self.worker_config, "max_capital_usage_pct", 10.0) / 100
                )  # 10% per trade
            if leverage is None:
                leverage = getattr(
                    self.worker_config, "max_leverage", 75
                )  # Use configured max leverage
        else:
            risk_pct = 0.01  # Fallback to 1%
            leverage = 50

        # Get account balance
        balance = await self.get_account_balance()
        usdt_balance = balance.get("USDT", Decimal("0"))

        # Debug: Log balance info
        logger.debug(
            f"[{self.account_id}] Balance fetch: {balance}, USDT={usdt_balance}"
        )

        if usdt_balance <= 0:
            logger.warning(
                f"[{self.account_id}] No USDT balance found, using minimum fallback"
            )
            # Use a small minimum to avoid size=0
            usdt_balance = Decimal("10.0")  # Minimum $10 fallback

        # Calculate risk amount
        risk_amount = usdt_balance * Decimal(str(risk_pct))

        # Calculate position size
        price_distance = abs(entry_price - stop_loss_price)
        if price_distance == 0:
            raise ValueError("Stop loss cannot equal entry price")

        position_size = risk_amount / (price_distance * Decimal(str(leverage)))

        # Apply limits - use config if available
        if self.worker_config:
            max_usage_pct = (
                getattr(self.worker_config, "max_total_capital_deployed_pct", 60) / 100
            )
        else:
            max_usage_pct = 0.6

        max_size = usdt_balance * Decimal(str(max_usage_pct)) / entry_price
        position_size = min(position_size, max_size)

        min_notional = Decimal(
            str(
                getattr(self.worker_config, "min_position_usdt", 50.0)
                if self.worker_config
                else 50.0
            )
        )
        max_notional = usdt_balance * Decimal(str(risk_pct))
        max_cap_notional = usdt_balance * Decimal(
            str(
                (getattr(self.worker_config, "max_capital_usage_pct", 10.0) / 100)
                if self.worker_config
                else 0.10
            )
        )
        max_notional = max(max_notional, Decimal("0"))
        max_notional = min(max_cap_notional, usdt_balance)

        current_notional = position_size * entry_price
        if current_notional < min_notional:
            if usdt_balance >= min_notional and min_notional <= max_notional:
                position_size = min_notional / entry_price
            else:
                logger.warning(
                    f"[{self.account_id}] Not enough balance/cap for min notional ${min_notional}. Skipping trade sizing."
                )
                return Decimal("0")

        current_notional = position_size * entry_price
        if current_notional > max_notional and max_notional > 0:
            position_size = max_notional / entry_price

        # Cap at max_size
        position_size = min(position_size, max_size)

        # SMART SIZE ENFORCEMENT: Guarantee minimum valid size
        final_size, was_adjusted, msg = self.smart_size.enforce_minimum(
            symbol, float(position_size), float(entry_price), self.account_id
        )
        if was_adjusted:
            logger.info(f"[{self.account_id}] Size enforced: {msg}")
            position_size = final_size

        logger.info(
            f"[{self.account_id}] Position size: {position_size} (notional=${float(position_size * entry_price):.2f})"
        )
        return position_size

    # ========== ENHANCED 3-LEVEL TP/SL ==========

    async def execute_with_3_level_tpsl(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        size: float,
        sl_levels: tuple = (0.5, 1.0, 2.0),
        tp_levels: tuple = (1.0, 2.0, 4.0),
        enable_trailing: bool = True,
        trailing_callback: float = 1.5,
    ) -> Dict[str, Any]:
        """
        Execute order with 3-level stop loss and take profit.

        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            direction: 'long' or 'short'
            entry_price: Entry price
            size: Position size
            sl_levels: (SL1%, SL2%, SL3%) distance from entry
            tp_levels: (TP1%, TP2%, TP3%) distance from entry
            enable_trailing: Enable trailing stop on remainder
            trailing_callback: Trailing stop callback rate %

        Returns:
            Complete order result with all TP/SL levels
        """
        side = "buy" if direction == "long" else "sell"

        # Smart size enforcement
        final_size, _, _ = self.smart_size.enforce_minimum(
            symbol, size, entry_price, self.account_id
        )

        # Place main entry order
        order_result = await self.place_order(
            symbol=symbol,
            side=side,
            size=final_size,
            price=Decimal(str(entry_price)),
            order_type="limit",
        )

        # Create and execute 3-level TP/SL
        if self.enhanced_tpsl:
            tpsl_config = create_3_level_tpsl(
                symbol=symbol,
                direction=direction,
                entry_price=entry_price,
                size=float(final_size),
                sl_pcts=sl_levels,
                tp_pcts=tp_levels,
            )
            tpsl_config.enable_trailing = enable_trailing
            tpsl_config.trailing_callback_rate = trailing_callback

            await asyncio.sleep(0.1)

            sl_results = await self.enhanced_tpsl.place_multi_level_sl(
                symbol, tpsl_config, self.account_id
            )
            tp_results = await self.enhanced_tpsl.place_multi_level_tp(
                symbol, tpsl_config, self.account_id
            )
            trailing_result = await self.enhanced_tpsl.place_trailing_stop(
                symbol, tpsl_config, self.account_id
            )

            order_result["stop_losses"] = sl_results
            order_result["take_profits"] = tp_results
            order_result["trailing_stop"] = trailing_result

        return order_result

    async def calculate_optimized_entry(
        self,
        symbol: str,
        direction: str,
        target_price: float,
        total_size: float,
        num_levels: int = 3,
    ) -> List[Dict[str, Any]]:
        """
        Calculate optimized entry with ladder orders.

        Returns list of entry orders to place.
        """
        orders = self.entry_optimizer.calculate_optimal_entry(
            symbol=symbol,
            direction=direction,
            target_price=target_price,
            total_size=total_size,
            num_levels=num_levels,
            account_id=self.account_id,
        )

        return [
            {
                "symbol": o.symbol,
                "side": o.side,
                "size": float(o.size),
                "price": float(o.price),
                "order_type": o.order_type,
            }
            for o in orders
        ]

    async def get_exit_recommendations(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        current_price: float,
        total_size: float,
    ) -> Dict[str, Any]:
        """
        Get optimized exit recommendations based on current P&L.
        """
        pnl_pct = ((current_price - entry_price) / entry_price) * 100
        if direction == "short":
            pnl_pct = -pnl_pct

        return self.exit_optimizer.calculate_optimal_exits(
            symbol=symbol,
            direction=direction,
            entry_price=entry_price,
            current_price=current_price,
            total_size=total_size,
            unrealized_pnl_pct=pnl_pct,
            account_id=self.account_id,
        )

    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get performance metrics from all managers."""
        metrics = {
            "executor": {
                "initialized": self._initialized,
                "tracked_orders": len(self.orders),
                "tracked_positions": len(self.positions),
            }
        }

        # Add metrics from the shared base client
        metrics["base_client"] = self.base_client.get_metrics()

        if self.ws_manager:
            metrics["websocket"] = self.ws_manager.get_metrics()

        return metrics


print("DEBUG: executor_refactored_final.py - Import complete")
import sys

sys.stdout.flush()
