#!/usr/bin/env python3
"""
FUTURES TRADING INTEGRATION - FATDOG V2
=======================================
Complete futures trading integration with leverage management,
margin calculations, position sizing, and liquidation protection.
"""

import asyncio
import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from datetime import datetime, timedelta
from enum import Enum

# Import futures data structures
from ..data.futures_data_structures import (
    FuturesPositionData,
    FuturesOrderData,
    FuturesTickerData,
    PositionSide,
    OrderType,
    validate_futures_symbol,
)

# Import trading errors
from ..core.trading_errors import TradingError, ErrorSeverity

logger = logging.getLogger(__name__)


class MarginMode(Enum):
    """Margin mode for futures trading"""

    ISOLATED = "isolated"
    CROSSED = "crossed"


class PositionSide(Enum):
    """Position side for futures"""

    LONG = "long"
    SHORT = "short"
    NET = "net"


@dataclass
class LeverageSettings:
    """Leverage configuration"""

    symbol: str
    leverage: Decimal
    max_leverage: Decimal
    min_leverage: Decimal
    margin_mode: MarginMode
    position_side: PositionSide

    def validate_leverage(self, leverage: Decimal) -> bool:
        """Validate leverage is within allowed range"""
        return self.min_leverage <= leverage <= self.max_leverage


@dataclass
class MarginRequirements:
    """Margin calculation requirements"""

    symbol: str
    initial_margin_rate: Decimal
    maintenance_margin_rate: Decimal
    maker_fee_rate: Decimal
    taker_fee_rate: Decimal

    def calculate_initial_margin(self, notional_value: Decimal) -> Decimal:
        """Calculate initial margin requirement"""
        return notional_value * self.initial_margin_rate

    def calculate_maintenance_margin(self, notional_value: Decimal) -> Decimal:
        """Calculate maintenance margin requirement"""
        return notional_value * self.maintenance_margin_rate


@dataclass
class PositionSizingResult:
    """Position sizing calculation result"""

    symbol: str
    side: str
    entry_price: Decimal
    stop_loss_price: Optional[Decimal]
    take_profit_price: Optional[Decimal]
    position_size: Decimal
    notional_value: Decimal
    required_margin: Decimal
    max_loss: Decimal
    risk_reward_ratio: Optional[Decimal]
    leverage: Decimal
    liquidation_price: Decimal


class FuturesTradingEngine:
    """Complete futures trading engine with leverage and margin management"""

    def __init__(self, api_client, risk_manager=None):
        self.api_client = api_client
        self.risk_manager = risk_manager

        # Trading configuration
        self.leverage_settings: Dict[str, LeverageSettings] = {}
        self.margin_requirements: Dict[str, MarginRequirements] = {}
        self.active_positions: Dict[str, FuturesPositionData] = {}
        self.open_orders: Dict[str, FuturesOrderData] = {}

        # Default leverage settings
        self._setup_default_leverage()

        # Margin requirements (will be updated from exchange)
        self._setup_default_margin_requirements()

    def _setup_default_leverage(self):
        """Setup default leverage settings"""
        # Conservative leverage for major caps
        conservative_symbols = ["BTCUSDT_UMCBL", "ETHUSDT_UMCBL", "BNBUSDT_UMCBL"]

        # Moderate leverage for mid caps
        moderate_symbols = [
            "SOLUSDT_UMCBL",
            "ADAUSDT_UMCBL",
            "AVAXUSDT_UMCBL",
            "DOTUSDT_UMCBL",
            "MATICUSDT_UMCBL",
            "LINKUSDT_UMCBL",
        ]

        for symbol in conservative_symbols:
            self.leverage_settings[symbol] = LeverageSettings(
                symbol=symbol,
                leverage=Decimal("10"),
                max_leverage=Decimal("25"),
                min_leverage=Decimal("1"),
                margin_mode=MarginMode.CROSSED,
                position_side=PositionSide.NET,
            )

        for symbol in moderate_symbols:
            self.leverage_settings[symbol] = LeverageSettings(
                symbol=symbol,
                leverage=Decimal("15"),
                max_leverage=Decimal("50"),
                min_leverage=Decimal("1"),
                margin_mode=MarginMode.CROSSED,
                position_side=PositionSide.NET,
            )

        # Default for other symbols
        self.default_leverage = LeverageSettings(
            symbol="DEFAULT",
            leverage=Decimal("20"),
            max_leverage=Decimal("75"),
            min_leverage=Decimal("1"),
            margin_mode=MarginMode.CROSSED,
            position_side=PositionSide.NET,
        )

    def _setup_default_margin_requirements(self):
        """Setup default margin requirements"""
        # These will be updated from exchange data
        default_margin = MarginRequirements(
            symbol="DEFAULT",
            initial_margin_rate=Decimal("0.1"),  # 10%
            maintenance_margin_rate=Decimal("0.05"),  # 5%
            maker_fee_rate=Decimal("0.0002"),  # 0.02%
            taker_fee_rate=Decimal("0.0004"),  # 0.04%
        )

        self.margin_requirements["DEFAULT"] = default_margin

    async def set_leverage(self, symbol: str, leverage: Decimal) -> bool:
        """Set leverage for a symbol"""
        try:
            # Validate symbol
            if not validate_futures_symbol(symbol):
                raise TradingError(
                    f"Invalid futures symbol: {symbol}", ErrorSeverity.HIGH
                )

            # Get leverage settings
            leverage_config = self.leverage_settings.get(symbol, self.default_leverage)

            # Validate leverage
            if not leverage_config.validate_leverage(leverage):
                raise TradingError(
                    f"Leverage {leverage} out of range for {symbol} "
                    f"({leverage_config.min_leverage}-{leverage_config.max_leverage})",
                    ErrorSeverity.HIGH,
                )

            # Set leverage via API
            result = await self.api_client.set_leverage(
                symbol=symbol,
                leverage=str(leverage),
                margin_mode=leverage_config.margin_mode.value,
            )

            if result:
                # Update local settings
                if symbol not in self.leverage_settings:
                    self.leverage_settings[symbol] = LeverageSettings(
                        symbol=symbol,
                        leverage=leverage,
                        max_leverage=leverage_config.max_leverage,
                        min_leverage=leverage_config.min_leverage,
                        margin_mode=leverage_config.margin_mode,
                        position_side=leverage_config.position_side,
                    )
                else:
                    self.leverage_settings[symbol].leverage = leverage

                logger.info(f"Leverage set to {leverage}x for {symbol}")
                return True
            else:
                raise TradingError(
                    f"Failed to set leverage for {symbol}", ErrorSeverity.HIGH
                )

        except Exception as e:
            logger.error(f"Error setting leverage for {symbol}: {e}")
            raise

    async def calculate_position_size(
        self,
        symbol: str,
        side: str,
        entry_price: Decimal,
        stop_loss_price: Optional[Decimal] = None,
        risk_amount: Optional[Decimal] = None,
        risk_percentage: Decimal = Decimal("0.02"),  # 2% default risk
        account_balance: Optional[Decimal] = None,
    ) -> PositionSizingResult:
        """Calculate optimal position size with risk management"""
        try:
            # Validate inputs
            if not validate_futures_symbol(symbol):
                raise TradingError(
                    f"Invalid futures symbol: {symbol}", ErrorSeverity.HIGH
                )

            if side not in ["buy", "sell"]:
                raise TradingError(f"Invalid side: {side}", ErrorSeverity.HIGH)

            # Get account balance if not provided
            if account_balance is None:
                balance_info = await self.api_client.get_account_balance()
                account_balance = Decimal(
                    str(balance_info.get("available_balance", "0"))
                )

            if account_balance <= 0:
                raise TradingError(
                    "Insufficient account balance", ErrorSeverity.CRITICAL
                )

            # Get leverage settings
            leverage_config = self.leverage_settings.get(symbol, self.default_leverage)
            leverage = leverage_config.leverage

            # Get margin requirements
            margin_config = self.margin_requirements.get(
                symbol, self.margin_requirements["DEFAULT"]
            )

            # Calculate risk amount
            if risk_amount is None:
                risk_amount = account_balance * risk_percentage

            # Calculate position size based on stop loss
            if stop_loss_price:
                if side == "buy":
                    risk_per_unit = entry_price - stop_loss_price
                else:
                    risk_per_unit = stop_loss_price - entry_price

                if risk_per_unit <= 0:
                    raise TradingError("Invalid stop loss price", ErrorSeverity.HIGH)

                # Position size = risk amount / risk per unit
                position_size = risk_amount / risk_per_unit
            else:
                # No stop loss - use maximum allowed by leverage and margin
                max_notional = account_balance * leverage
                position_size = max_notional / entry_price

            # Calculate notional value
            notional_value = position_size * entry_price

            # Calculate required margin
            required_margin = margin_config.calculate_initial_margin(notional_value)

            # Check if sufficient margin
            if required_margin > account_balance:
                # Reduce position size to fit available margin
                position_size = (account_balance * Decimal("0.95")) / (
                    entry_price * margin_config.initial_margin_rate
                )
                notional_value = position_size * entry_price
                required_margin = margin_config.calculate_initial_margin(notional_value)

            # Calculate liquidation price
            liquidation_price = self._calculate_liquidation_price(
                symbol=symbol,
                side=side,
                entry_price=entry_price,
                position_size=position_size,
                leverage=leverage,
            )

            # Calculate risk-reward ratio if take profit provided
            risk_reward_ratio = None
            max_loss = risk_amount

            if stop_loss_price:
                if side == "buy":
                    max_loss = (entry_price - stop_loss_price) * position_size
                else:
                    max_loss = (stop_loss_price - entry_price) * position_size

            return PositionSizingResult(
                symbol=symbol,
                side=side,
                entry_price=entry_price,
                stop_loss_price=stop_loss_price,
                take_profit_price=None,
                position_size=position_size.quantize(Decimal("0.001")),
                notional_value=notional_value,
                required_margin=required_margin,
                max_loss=max_loss,
                risk_reward_ratio=risk_reward_ratio,
                leverage=leverage,
                liquidation_price=liquidation_price,
            )

        except Exception as e:
            logger.error(f"Error calculating position size for {symbol}: {e}")
            raise

    def _calculate_liquidation_price(
        self,
        symbol: str,
        side: str,
        entry_price: Decimal,
        position_size: Decimal,
        leverage: Decimal,
    ) -> Decimal:
        """Calculate liquidation price for position"""
        try:
            # Get margin requirements
            margin_config = self.margin_requirements.get(
                symbol, self.margin_requirements["DEFAULT"]
            )
            maintenance_margin_rate = margin_config.maintenance_margin_rate

            # Simplified liquidation price calculation
            # For long: liquidation_price = entry_price * (1 - 1/leverage + maintenance_margin_rate)
            # For short: liquidation_price = entry_price * (1 + 1/leverage - maintenance_margin_rate)

            leverage_factor = Decimal("1") / leverage

            if side == "buy":
                liquidation_price = entry_price * (
                    Decimal("1") - leverage_factor + maintenance_margin_rate
                )
            else:
                liquidation_price = entry_price * (
                    Decimal("1") + leverage_factor - maintenance_margin_rate
                )

            return liquidation_price.quantize(Decimal("0.01"))

        except Exception as e:
            logger.error(f"Error calculating liquidation price: {e}")
            # Return conservative estimate
            if side == "buy":
                return entry_price * Decimal("0.9")  # 10% below entry
            else:
                return entry_price * Decimal("1.1")  # 10% above entry

    async def place_futures_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        size: Decimal,
        price: Optional[Decimal] = None,
        time_in_force: str = "GTC",
        reduce_only: bool = False,
        close_position: bool = False,
        stop_loss_price: Optional[Decimal] = None,
        take_profit_price: Optional[Decimal] = None,
    ) -> FuturesOrderData:
        """Place a futures order with full parameter validation"""
        try:
            # Validate inputs
            if not validate_futures_symbol(symbol):
                raise TradingError(
                    f"Invalid futures symbol: {symbol}", ErrorSeverity.HIGH
                )

            if side not in ["buy", "sell"]:
                raise TradingError(f"Invalid side: {side}", ErrorSeverity.HIGH)

            if order_type not in ["market", "limit", "stop", "stop_market"]:
                raise TradingError(
                    f"Invalid order type: {order_type}", ErrorSeverity.HIGH
                )

            if size <= 0:
                raise TradingError(f"Invalid size: {size}", ErrorSeverity.HIGH)

            if order_type in ["limit", "stop"] and price is None:
                raise TradingError(
                    f"Price required for {order_type} orders", ErrorSeverity.HIGH
                )

            # Check position limits
            if self.risk_manager:
                await self.risk_manager.validate_order(symbol, side, size)

            # Prepare order parameters
            order_params = {
                "symbol": symbol,
                "side": side,
                "order_type": order_type,
                "size": str(size),
                "time_in_force": time_in_force,
                "reduce_only": reduce_only,
                "close_position": close_position,
            }

            if price:
                order_params["price"] = str(price)

            # Place order via API
            order_result = await self.api_client.place_order(**order_params)

            if not order_result:
                raise TradingError(
                    f"Failed to place order for {symbol}", ErrorSeverity.HIGH
                )

            # Create order data object
            order_data = FuturesOrderData.from_bitget_order(order_result)

            # Store in open orders
            if order_data.status in ["open", "partially_filled"]:
                self.open_orders[order_data.order_id] = order_data

            logger.info(
                f"Order placed: {order_data.symbol} {order_data.side} {order_data.size} @ {order_data.price}"
            )

            # Place stop loss and take profit if specified
            if stop_loss_price:
                await self._place_stop_loss_order(symbol, side, size, stop_loss_price)

            if take_profit_price:
                await self._place_take_profit_order(
                    symbol, side, size, take_profit_price
                )

            return order_data

        except Exception as e:
            logger.error(f"Error placing futures order for {symbol}: {e}")
            raise

    async def _place_stop_loss_order(
        self, symbol: str, side: str, size: Decimal, stop_loss_price: Decimal
    ) -> Optional[FuturesOrderData]:
        """Place stop loss order"""
        try:
            # Stop loss side is opposite to position side
            stop_side = "sell" if side == "buy" else "buy"

            stop_order = await self.place_futures_order(
                symbol=symbol,
                side=stop_side,
                order_type="stop_market",
                size=size,
                price=stop_loss_price,
                reduce_only=True,
            )

            logger.info(
                f"Stop loss placed: {symbol} {stop_side} {size} @ {stop_loss_price}"
            )
            return stop_order

        except Exception as e:
            logger.error(f"Error placing stop loss order: {e}")
            return None

    async def _place_take_profit_order(
        self, symbol: str, side: str, size: Decimal, take_profit_price: Decimal
    ) -> Optional[FuturesOrderData]:
        """Place take profit order"""
        try:
            # Take profit side is opposite to position side
            tp_side = "sell" if side == "buy" else "buy"

            tp_order = await self.place_futures_order(
                symbol=symbol,
                side=tp_side,
                order_type="limit",
                size=size,
                price=take_profit_price,
                reduce_only=True,
            )

            logger.info(
                f"Take profit placed: {symbol} {tp_side} {size} @ {take_profit_price}"
            )
            return tp_order

        except Exception as e:
            logger.error(f"Error placing take profit order: {e}")
            return None

    async def close_position(
        self,
        symbol: str,
        position_side: Optional[str] = None,
        size: Optional[Decimal] = None,
    ) -> bool:
        """Close position for a symbol"""
        try:
            # Get current position
            positions = await self.api_client.get_positions(symbol=symbol)

            if not positions:
                logger.warning(f"No position found for {symbol}")
                return False

            position = positions[0]  # Use first position
            current_size = Decimal(str(position.get("pos", "0")))

            if current_size == 0:
                logger.warning(f"No open position for {symbol}")
                return False

            # Determine close side
            if current_size > 0:
                close_side = "sell"
            else:
                close_side = "buy"

            # Use provided size or full position
            close_size = abs(size) if size else abs(current_size)

            # Place closing order
            close_order = await self.place_futures_order(
                symbol=symbol,
                side=close_side,
                order_type="market",
                size=close_size,
                reduce_only=True,
            )

            logger.info(f"Position closed: {symbol} {close_side} {close_size}")
            return True

        except Exception as e:
            logger.error(f"Error closing position for {symbol}: {e}")
            raise

    async def update_positions(self):
        """Update active positions from exchange"""
        try:
            positions_data = await self.api_client.get_positions()

            # Clear current positions
            self.active_positions.clear()

            # Update with new data
            for pos_data in positions_data:
                if float(pos_data.get("pos", "0")) != 0:  # Only non-zero positions
                    position = FuturesPositionData.from_bitget_position(pos_data)
                    self.active_positions[position.symbol] = position

            logger.info(f"Updated {len(self.active_positions)} active positions")

        except Exception as e:
            logger.error(f"Error updating positions: {e}")

    async def update_orders(self):
        """Update open orders from exchange"""
        try:
            orders_data = await self.api_client.get_orders()

            # Clear current orders
            self.open_orders.clear()

            # Update with new data
            for order_data in orders_data:
                if order_data.get("state") in ["open", "partially_filled"]:
                    order = FuturesOrderData.from_bitget_order(order_data)
                    self.open_orders[order.order_id] = order

            logger.info(f"Updated {len(self.open_orders)} open orders")

        except Exception as e:
            logger.error(f"Error updating orders: {e}")

    def get_position_summary(self) -> Dict[str, Any]:
        """Get summary of all active positions"""
        total_pnl = Decimal("0")
        total_margin = Decimal("0")
        total_notional = Decimal("0")

        for position in self.active_positions.values():
            total_pnl += position.unrealized_pnl
            total_margin += position.margin
            total_notional += position.notional_value

        return {
            "total_positions": len(self.active_positions),
            "total_pnl": float(total_pnl),
            "total_margin": float(total_margin),
            "total_notional": float(total_notional),
            "positions": {
                symbol: asdict(pos) for symbol, pos in self.active_positions.items()
            },
        }

    def get_risk_metrics(self) -> Dict[str, Any]:
        """Calculate risk metrics for all positions"""
        risk_metrics = {
            "total_exposure": 0,
            "leverage_usage": 0,
            "margin_usage_ratio": 0,
            "liquidation_risk": [],
            "concentration_risk": {},
        }

        total_notional = Decimal("0")
        total_margin = Decimal("0")

        for position in self.active_positions.values():
            total_notional += position.notional_value
            total_margin += position.margin

            # Check liquidation risk
            price_distance = (
                abs(position.mark_price - position.liquidation_price)
                / position.mark_price
            )
            if price_distance < Decimal("0.1"):  # Within 10% of liquidation
                risk_metrics["liquidation_risk"].append(
                    {
                        "symbol": position.symbol,
                        "distance_to_liquidation": float(price_distance),
                        "liquidation_price": float(position.liquidation_price),
                        "mark_price": float(position.mark_price),
                    }
                )

            # Track concentration by symbol
            symbol_exposure = float(position.notional_value)
            risk_metrics["concentration_risk"][position.symbol] = symbol_exposure

        risk_metrics["total_exposure"] = float(total_notional)
        risk_metrics["total_margin"] = float(total_margin)

        # Calculate average leverage usage
        if total_margin > 0:
            risk_metrics["leverage_usage"] = float(total_notional / total_margin)

        return risk_metrics


# Export main classes
__all__ = [
    "FuturesTradingEngine",
    "LeverageSettings",
    "MarginRequirements",
    "PositionSizingResult",
    "MarginMode",
    "PositionSide",
]
