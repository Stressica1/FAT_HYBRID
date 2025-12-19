#!/usr/bin/env python3
"""
Multi-Level TP/SL System with Entry & Exit Optimization
========================================================
3-Level Stop Loss + 3-Level Take Profit + Smart Size Enforcement

Features:
- 3 tiered stop loss levels (tight, medium, wide)
- 3 tiered take profit levels (conservative, moderate, aggressive)
- Entry optimization with limit order laddering
- Exit optimization with trailing stops
- Smart minimum size enforcement (fixes size=0 errors)
- ATR-based dynamic level calculation
"""

import logging
from decimal import Decimal, ROUND_DOWN
from typing import Dict, Any, List, Optional, Tuple, Union
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


# =============================================================================
# CONTRACT MINIMUMS (Bitget USDT-FUTURES)
# =============================================================================

CONTRACT_MINIMUMS = {
    "BTCUSDT": {
        "minTradeNum": 0.0001,
        "minTradeUSDT": 5.0,
        "volumePlace": 4,
        "pricePlace": 1,
    },
    "ETHUSDT": {
        "minTradeNum": 0.001,
        "minTradeUSDT": 5.0,
        "volumePlace": 3,
        "pricePlace": 2,
    },
    "SOLUSDT": {
        "minTradeNum": 0.1,
        "minTradeUSDT": 5.0,
        "volumePlace": 1,
        "pricePlace": 3,
    },
    "XRPUSDT": {
        "minTradeNum": 1.0,
        "minTradeUSDT": 5.0,
        "volumePlace": 0,
        "pricePlace": 4,
    },
    "DOGEUSDT": {
        "minTradeNum": 10.0,
        "minTradeUSDT": 5.0,
        "volumePlace": 0,
        "pricePlace": 5,
    },
    "ADAUSDT": {
        "minTradeNum": 1.0,
        "minTradeUSDT": 5.0,
        "volumePlace": 0,
        "pricePlace": 4,
    },
    "BNBUSDT": {
        "minTradeNum": 0.01,
        "minTradeUSDT": 5.0,
        "volumePlace": 2,
        "pricePlace": 2,
    },
    "AVAXUSDT": {
        "minTradeNum": 0.1,
        "minTradeUSDT": 5.0,
        "volumePlace": 1,
        "pricePlace": 3,
    },
    "LINKUSDT": {
        "minTradeNum": 0.1,
        "minTradeUSDT": 5.0,
        "volumePlace": 1,
        "pricePlace": 3,
    },
    "MATICUSDT": {
        "minTradeNum": 1.0,
        "minTradeUSDT": 5.0,
        "volumePlace": 0,
        "pricePlace": 4,
    },
}


# =============================================================================
# DATA STRUCTURES
# =============================================================================


class TPSLLevel(Enum):
    """TP/SL level tiers"""

    LEVEL_1 = 1  # Closest to entry (tightest SL / conservative TP)
    LEVEL_2 = 2  # Medium distance
    LEVEL_3 = 3  # Furthest (widest SL / aggressive TP)


@dataclass
class StopLossLevel:
    """Single stop loss level configuration"""

    level: TPSLLevel
    price: Decimal
    size_pct: float  # % of position to close at this level (0-1)
    trigger_type: str = "mark_price"
    is_trailing: bool = False
    callback_rate: Optional[float] = None  # For trailing stop (%)


@dataclass
class TakeProfitLevel:
    """Single take profit level configuration"""

    level: TPSLLevel
    price: Decimal
    size_pct: float  # % of position to close at this level (0-1)
    trigger_type: str = "mark_price"


@dataclass
class EntryLevel:
    """Entry order level for laddered entries"""

    price: Decimal
    size_pct: float  # % of total size to place at this price
    order_type: str = "limit"


@dataclass
class MultiLevelTPSL:
    """Complete multi-level TP/SL configuration"""

    symbol: str
    direction: str  # "long" or "short"
    entry_price: Decimal
    total_size: Decimal

    # 3 Stop Loss Levels
    stop_losses: List[StopLossLevel] = field(default_factory=list)

    # 3 Take Profit Levels
    take_profits: List[TakeProfitLevel] = field(default_factory=list)

    # Entry ladder (optional)
    entry_levels: List[EntryLevel] = field(default_factory=list)

    # Trailing stop config
    enable_trailing: bool = False
    trailing_callback_rate: float = 1.0  # 1% callback
    trailing_activate_profit_pct: float = 2.0  # Activate after 2% profit


@dataclass
class OptimizedOrder:
    """Order ready for execution with validated size"""

    symbol: str
    side: str
    size: Decimal
    price: Optional[Decimal]
    order_type: str
    tp_price: Optional[Decimal] = None
    sl_price: Optional[Decimal] = None
    is_valid: bool = True
    validation_msg: str = ""


# =============================================================================
# SMART SIZE CALCULATOR (Fixes Size=0 Bug)
# =============================================================================


class SmartSizeCalculator:
    """
    Calculates position sizes with GUARANTEED minimum enforcement.
    Never returns sizes that would round to zero.
    """

    def __init__(self, contract_config: Dict[str, Dict] = None):
        self.config = contract_config or CONTRACT_MINIMUMS

    def get_config(self, symbol: str) -> Dict:
        """Get contract config for symbol"""
        base = symbol.replace("_UMCBL", "").replace("USDT", "") + "USDT"
        return self.config.get(
            base,
            self.config.get(
                symbol,
                {
                    "minTradeNum": 0.01,
                    "minTradeUSDT": 5.0,
                    "volumePlace": 2,
                    "pricePlace": 2,
                },
            ),
        )

    def calculate_minimum_size(self, symbol: str, price: float) -> Decimal:
        """
        Calculate the absolute minimum valid size for a symbol.
        This is the FLOOR - never go below this.
        """
        cfg = self.get_config(symbol)
        min_trade_num = Decimal(str(cfg["minTradeNum"]))
        min_trade_usdt = Decimal(str(cfg["minTradeUSDT"]))
        volume_place = cfg["volumePlace"]

        # Calculate minimum from notional requirement
        min_from_notional = min_trade_usdt / Decimal(str(price))

        # Round UP to volume precision to ensure we meet minimum
        quantize_str = "0." + "0" * volume_place if volume_place > 0 else "1"
        min_from_notional = min_from_notional.quantize(
            Decimal(quantize_str), rounding=ROUND_DOWN
        )

        # Add one tick to ensure we're above minimum after any rounding
        tick = Decimal(10) ** -volume_place
        min_from_notional += tick

        # Take the larger of contract min or notional min
        return max(min_trade_num, min_from_notional)

    def enforce_minimum(
        self,
        symbol: str,
        requested_size: float,
        price: float,
        account_id: str = "default",
    ) -> Tuple[Decimal, bool, str]:
        """
        Enforce minimum size with proper precision. Returns (final_size, was_adjusted, message).

        NEVER returns a size that rounds to zero or has invalid precision.
        """
        cfg = self.get_config(symbol)
        volume_place = cfg["volumePlace"]

        # Calculate minimum
        min_size = self.calculate_minimum_size(symbol, price)

        # Convert to Decimal first to avoid float precision issues
        requested_decimal = Decimal(str(requested_size))

        # Round requested size to precision using ROUND_DOWN (safer for API)
        quantize_str = "0." + "0" * volume_place if volume_place > 0 else "1"
        rounded_size = requested_decimal.quantize(
            Decimal(quantize_str), rounding=ROUND_DOWN
        )

        # Ensure we meet minimum after rounding
        if rounded_size < min_size:
            logger.info(
                f"[{account_id}] {symbol}: Size {rounded_size} below min {min_size}, "
                f"scaling up to minimum"
            )
            # Ensure minimum is also properly quantized
            final_size = min_size.quantize(Decimal(quantize_str), rounding=ROUND_DOWN)
            return final_size, True, f"Scaled from {rounded_size} to {final_size}"

        # Final check: ensure the size is valid for API
        # Some symbols require additional rounding due to tick size
        if volume_place == 0:
            # For whole number sizes, ensure no decimal
            final_size = rounded_size.quantize(Decimal("1"), rounding=ROUND_DOWN)
        else:
            final_size = rounded_size

        return final_size, False, "Valid"

    def calculate_position_size(
        self,
        symbol: str,
        capital: float,
        price: float,
        risk_pct: float = 0.02,  # 2% risk per trade
        stop_loss_pct: float = 0.02,  # 2% stop loss distance
        leverage: int = 10,
        account_id: str = "default",
    ) -> Tuple[Decimal, Dict[str, Any]]:
        """
        Calculate optimal position size with all constraints.

        Returns:
            (size, metadata_dict)
        """
        cfg = self.get_config(symbol)
        volume_place = cfg["volumePlace"]
        min_size = self.calculate_minimum_size(symbol, price)

        # Risk-based sizing: risk_amount = position_value * stop_loss_pct / leverage
        # position_value = size * price
        # risk_amount = capital * risk_pct
        # Therefore: size = (capital * risk_pct * leverage) / (price * stop_loss_pct)

        risk_amount = Decimal(str(capital)) * Decimal(str(risk_pct))
        size = (risk_amount * Decimal(str(leverage))) / (
            Decimal(str(price)) * Decimal(str(stop_loss_pct))
        )

        # Round to precision
        quantize_str = "0." + "0" * volume_place if volume_place > 0 else "1"
        size = size.quantize(Decimal(quantize_str), rounding=ROUND_DOWN)

        # Enforce minimum
        was_adjusted = False
        if size < min_size:
            size = min_size
            was_adjusted = True

        # Calculate notional and check capital limits
        notional = size * Decimal(str(price))
        margin_required = notional / Decimal(str(leverage))

        # Cap at available capital (80% max usage)
        max_margin = Decimal(str(capital)) * Decimal("0.8")
        if margin_required > max_margin:
            size = (max_margin * Decimal(str(leverage))) / Decimal(str(price))
            size = size.quantize(Decimal(quantize_str), rounding=ROUND_DOWN)
            # Re-enforce minimum after cap
            if size < min_size:
                size = min_size

        metadata = {
            "requested_size": float(size),
            "min_size": float(min_size),
            "was_adjusted": was_adjusted,
            "notional_value": float(size * Decimal(str(price))),
            "margin_required": float(
                size * Decimal(str(price)) / Decimal(str(leverage))
            ),
            "risk_amount": float(risk_amount),
            "leverage": leverage,
        }

        logger.info(
            f"[{account_id}] {symbol}: Size={size}, Notional=${metadata['notional_value']:.2f}, "
            f"Margin=${metadata['margin_required']:.2f}"
        )

        return size, metadata


# =============================================================================
# MULTI-LEVEL TP/SL CALCULATOR
# =============================================================================


class MultiLevelTPSLCalculator:
    """
    Calculates 3-level stop losses and take profits based on:
    - ATR (Average True Range) for volatility-adjusted levels
    - Risk/Reward ratios
    - Position sizing for partial exits
    """

    # Default level distances as multiples of ATR or % of price
    DEFAULT_SL_LEVELS = {
        TPSLLevel.LEVEL_1: {
            "distance_pct": 0.5,
            "size_pct": 0.33,
        },  # Tight: 0.5%, 33% of position
        TPSLLevel.LEVEL_2: {
            "distance_pct": 1.0,
            "size_pct": 0.33,
        },  # Medium: 1%, 33% of position
        TPSLLevel.LEVEL_3: {
            "distance_pct": 2.0,
            "size_pct": 0.34,
        },  # Wide: 2%, 34% of position
    }

    DEFAULT_TP_LEVELS = {
        TPSLLevel.LEVEL_1: {
            "distance_pct": 1.0,
            "size_pct": 0.40,
        },  # Conservative: 1%, 40%
        TPSLLevel.LEVEL_2: {"distance_pct": 2.0, "size_pct": 0.35},  # Moderate: 2%, 35%
        TPSLLevel.LEVEL_3: {
            "distance_pct": 4.0,
            "size_pct": 0.25,
        },  # Aggressive: 4%, 25%
    }

    # Entry ladder defaults
    DEFAULT_ENTRY_LEVELS = [
        {"offset_pct": 0.0, "size_pct": 0.50},  # 50% at current price
        {"offset_pct": -0.3, "size_pct": 0.30},  # 30% at 0.3% below
        {"offset_pct": -0.5, "size_pct": 0.20},  # 20% at 0.5% below
    ]

    def __init__(self, size_calculator: SmartSizeCalculator = None):
        self.size_calc = size_calculator or SmartSizeCalculator()

    def calculate_stop_losses(
        self,
        entry_price: Decimal,
        direction: str,
        atr: Optional[float] = None,
        custom_levels: Dict[TPSLLevel, Dict] = None,
    ) -> List[StopLossLevel]:
        """
        Calculate 3 stop loss levels.

        Args:
            entry_price: Entry price
            direction: "long" or "short"
            atr: Average True Range for volatility-based levels (optional)
            custom_levels: Override default levels
        """
        levels = custom_levels or self.DEFAULT_SL_LEVELS
        stop_losses = []

        for level_tier, config in levels.items():
            distance_pct = Decimal(str(config["distance_pct"])) / 100

            if atr:
                # ATR-based: use ATR multiplier instead of fixed %
                atr_multiplier = {
                    TPSLLevel.LEVEL_1: Decimal("0.5"),
                    TPSLLevel.LEVEL_2: Decimal("1.0"),
                    TPSLLevel.LEVEL_3: Decimal("1.5"),
                }.get(level_tier, Decimal("1.0"))
                distance = Decimal(str(atr)) * atr_multiplier
            else:
                distance = entry_price * distance_pct

            if direction == "long":
                sl_price = entry_price - distance
            else:
                sl_price = entry_price + distance

            stop_losses.append(
                StopLossLevel(
                    level=level_tier,
                    price=sl_price.quantize(Decimal("0.01")),
                    size_pct=config["size_pct"],
                    trigger_type="mark_price",
                )
            )

        return sorted(stop_losses, key=lambda x: x.level.value)

    def calculate_take_profits(
        self,
        entry_price: Decimal,
        direction: str,
        atr: Optional[float] = None,
        risk_reward_ratio: float = 2.0,
        custom_levels: Dict[TPSLLevel, Dict] = None,
    ) -> List[TakeProfitLevel]:
        """
        Calculate 3 take profit levels.

        Args:
            entry_price: Entry price
            direction: "long" or "short"
            atr: Average True Range for volatility-based levels
            risk_reward_ratio: Target R:R (used if ATR provided)
            custom_levels: Override default levels
        """
        levels = custom_levels or self.DEFAULT_TP_LEVELS
        take_profits = []

        for level_tier, config in levels.items():
            distance_pct = Decimal(str(config["distance_pct"])) / 100

            if atr:
                # ATR-based with R:R scaling
                atr_multiplier = {
                    TPSLLevel.LEVEL_1: Decimal(str(risk_reward_ratio * 0.5)),
                    TPSLLevel.LEVEL_2: Decimal(str(risk_reward_ratio * 1.0)),
                    TPSLLevel.LEVEL_3: Decimal(str(risk_reward_ratio * 1.5)),
                }.get(level_tier, Decimal(str(risk_reward_ratio)))
                distance = Decimal(str(atr)) * atr_multiplier
            else:
                distance = entry_price * distance_pct

            if direction == "long":
                tp_price = entry_price + distance
            else:
                tp_price = entry_price - distance

            take_profits.append(
                TakeProfitLevel(
                    level=level_tier,
                    price=tp_price.quantize(Decimal("0.01")),
                    size_pct=config["size_pct"],
                    trigger_type="mark_price",
                )
            )

        return sorted(take_profits, key=lambda x: x.level.value)

    def calculate_entry_ladder(
        self,
        target_price: Decimal,
        total_size: Decimal,
        direction: str,
        custom_levels: List[Dict] = None,
    ) -> List[EntryLevel]:
        """
        Calculate laddered entry levels for DCA entry.

        Spreads entry across multiple price points for better average.
        """
        levels = custom_levels or self.DEFAULT_ENTRY_LEVELS
        entries = []

        for level_config in levels:
            offset_pct = Decimal(str(level_config["offset_pct"])) / 100

            if direction == "long":
                # For longs, negative offset = lower price (better)
                entry_price = target_price * (1 + offset_pct)
            else:
                # For shorts, negative offset = higher price (better)
                entry_price = target_price * (1 - offset_pct)

            entries.append(
                EntryLevel(
                    price=entry_price.quantize(Decimal("0.01")),
                    size_pct=level_config["size_pct"],
                    order_type="limit",
                )
            )

        return entries

    def create_full_tpsl_config(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        total_size: float,
        atr: Optional[float] = None,
        risk_reward_ratio: float = 2.0,
        enable_entry_ladder: bool = False,
        enable_trailing: bool = True,
        trailing_callback_rate: float = 1.0,
        trailing_activate_pct: float = 2.0,
    ) -> MultiLevelTPSL:
        """
        Create complete multi-level TP/SL configuration.

        This is the main entry point - call this to get full config.
        """
        entry_decimal = Decimal(str(entry_price))
        size_decimal = Decimal(str(total_size))

        # Calculate 3-level stop losses
        stop_losses = self.calculate_stop_losses(entry_decimal, direction, atr)

        # Calculate 3-level take profits
        take_profits = self.calculate_take_profits(
            entry_decimal, direction, atr, risk_reward_ratio
        )

        # Calculate entry ladder if enabled
        entry_levels = []
        if enable_entry_ladder:
            entry_levels = self.calculate_entry_ladder(
                entry_decimal, size_decimal, direction
            )

        return MultiLevelTPSL(
            symbol=symbol,
            direction=direction,
            entry_price=entry_decimal,
            total_size=size_decimal,
            stop_losses=stop_losses,
            take_profits=take_profits,
            entry_levels=entry_levels,
            enable_trailing=enable_trailing,
            trailing_callback_rate=trailing_callback_rate,
            trailing_activate_profit_pct=trailing_activate_pct,
        )


# =============================================================================
# ENHANCED TPSL EXECUTOR
# =============================================================================


class EnhancedTPSLExecutor:
    """
    Executes multi-level TP/SL orders on Bitget.
    Handles order placement, validation, and tracking.
    """

    def __init__(self, tpsl_manager, size_calculator: SmartSizeCalculator = None):
        """
        Args:
            tpsl_manager: TPSLManager instance from trade_executor
            size_calculator: SmartSizeCalculator for size validation
        """
        self.tpsl_manager = tpsl_manager
        self.size_calc = size_calculator or SmartSizeCalculator()
        self.calculator = MultiLevelTPSLCalculator(self.size_calc)
        self.active_orders = {}  # Track placed orders

    async def place_multi_level_sl(
        self, symbol: str, config: MultiLevelTPSL, account_id: str = "default"
    ) -> List[Dict[str, Any]]:
        """
        Place 3-level stop loss orders.

        Returns list of order results.
        """
        results = []
        total_size = config.total_size

        for sl in config.stop_losses:
            # Calculate size for this level
            level_size = total_size * Decimal(str(sl.size_pct))

            # Enforce minimum
            price = float(sl.price)
            final_size, was_adjusted, msg = self.size_calc.enforce_minimum(
                symbol, float(level_size), price, account_id
            )

            try:
                if sl.is_trailing and sl.callback_rate:
                    # Place trailing stop
                    result = await self.tpsl_manager.place_trailing_stop(
                        symbol=symbol,
                        hold_side=config.direction,
                        size=str(final_size),
                        callback_rate=str(sl.callback_rate),
                        activate_price=sl.price,  # Add activation price
                        trigger_type=sl.trigger_type,
                    )
                else:
                    # Place regular stop loss using position TP/SL endpoint
                    result = await self.tpsl_manager.place_position_tpsl(
                        symbol=symbol,
                        hold_side=config.direction,
                        size=str(final_size),
                        stop_loss_trigger_price=str(sl.price),
                        trigger_type=sl.trigger_type,
                    )

                results.append(
                    {
                        "level": sl.level.value,
                        "type": "stop_loss",
                        "price": float(sl.price),
                        "size": float(final_size),
                        "result": result,
                        "success": True,
                    }
                )

                logger.info(
                    f"[{account_id}] SL Level {sl.level.value}: "
                    f"{symbol} @ {sl.price}, size={final_size}"
                )

            except Exception as e:
                logger.error(f"[{account_id}] Failed SL Level {sl.level.value}: {e}")
                results.append(
                    {
                        "level": sl.level.value,
                        "type": "stop_loss",
                        "price": float(sl.price),
                        "size": float(final_size),
                        "error": str(e),
                        "success": False,
                    }
                )

        return results

    async def place_multi_level_tp(
        self, symbol: str, config: MultiLevelTPSL, account_id: str = "default"
    ) -> List[Dict[str, Any]]:
        """
        Place 3-level take profit orders.

        Returns list of order results.
        """
        results = []
        total_size = config.total_size

        for tp in config.take_profits:
            # Calculate size for this level
            level_size = total_size * Decimal(str(tp.size_pct))

            # Enforce minimum
            price = float(tp.price)
            final_size, was_adjusted, msg = self.size_calc.enforce_minimum(
                symbol, float(level_size), price, account_id
            )

            try:
                result = await self.tpsl_manager.place_position_tpsl(
                    symbol=symbol,
                    hold_side=config.direction,
                    size=str(final_size),
                    take_profit_trigger_price=str(tp.price),
                    trigger_type=tp.trigger_type,
                )

                results.append(
                    {
                        "level": tp.level.value,
                        "type": "take_profit",
                        "price": float(tp.price),
                        "size": float(final_size),
                        "result": result,
                        "success": True,
                    }
                )

                logger.info(
                    f"[{account_id}] TP Level {tp.level.value}: "
                    f"{symbol} @ {tp.price}, size={final_size}"
                )

            except Exception as e:
                logger.error(f"[{account_id}] Failed TP Level {tp.level.value}: {e}")
                results.append(
                    {
                        "level": tp.level.value,
                        "type": "take_profit",
                        "price": float(tp.price),
                        "size": float(final_size),
                        "error": str(e),
                        "success": False,
                    }
                )

        return results

    async def place_trailing_stop(
        self, symbol: str, config: MultiLevelTPSL, account_id: str = "default"
    ) -> Dict[str, Any]:
        """
        Place trailing stop for remaining position after TPs hit.
        """
        if not config.enable_trailing:
            return {"skipped": True, "reason": "Trailing stop disabled"}

        try:
            # Use remaining size (25% default for trailing after TPs)
            trailing_size = config.total_size * Decimal("0.25")

            final_size, _, _ = self.size_calc.enforce_minimum(
                symbol, float(trailing_size), float(config.entry_price), account_id
            )

            result = await self.tpsl_manager.place_trailing_stop(
                symbol=symbol,
                hold_side=config.direction,
                size=str(final_size),
                callback_rate=str(config.trailing_callback_rate),
                activate_price=config.entry_price,  # Add activation price
                trigger_type="mark_price",
            )

            logger.info(
                f"[{account_id}] Trailing Stop: {symbol}, "
                f"callback={config.trailing_callback_rate}%, size={final_size}"
            )

            return {"success": True, "result": result, "size": float(final_size)}

        except Exception as e:
            logger.error(f"[{account_id}] Failed Trailing Stop: {e}")
            return {"success": False, "error": str(e)}

    async def execute_full_tpsl(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        total_size: float,
        atr: Optional[float] = None,
        risk_reward_ratio: float = 2.0,
        enable_trailing: bool = True,
        account_id: str = "default",
    ) -> Dict[str, Any]:
        """
        Execute complete 3-level TP/SL setup.

        This is the main method to call from the executor.
        """
        # Validate and enforce minimum size first
        final_size, was_adjusted, msg = self.size_calc.enforce_minimum(
            symbol, total_size, entry_price, account_id
        )

        if was_adjusted:
            logger.info(f"[{account_id}] Size adjusted: {msg}")

        # Create full configuration
        config = self.calculator.create_full_tpsl_config(
            symbol=symbol,
            direction=direction,
            entry_price=entry_price,
            total_size=float(final_size),
            atr=atr,
            risk_reward_ratio=risk_reward_ratio,
            enable_trailing=enable_trailing,
        )

        # Place all orders
        sl_results = await self.place_multi_level_sl(symbol, config, account_id)
        tp_results = await self.place_multi_level_tp(symbol, config, account_id)
        trailing_result = await self.place_trailing_stop(symbol, config, account_id)

        # Track active orders
        self.active_orders[f"{account_id}:{symbol}"] = {
            "config": config,
            "stop_losses": sl_results,
            "take_profits": tp_results,
            "trailing": trailing_result,
        }

        return {
            "symbol": symbol,
            "direction": direction,
            "total_size": float(final_size),
            "entry_price": entry_price,
            "stop_losses": sl_results,
            "take_profits": tp_results,
            "trailing_stop": trailing_result,
            "levels_placed": {
                "sl_success": sum(1 for r in sl_results if r.get("success")),
                "tp_success": sum(1 for r in tp_results if r.get("success")),
                "trailing_success": trailing_result.get("success", False),
            },
        }


# =============================================================================
# ENTRY OPTIMIZER
# =============================================================================


class EntryOptimizer:
    """
    Optimizes entry execution with:
    - Limit order laddering (DCA entry)
    - Slippage reduction
    - Time-based entry spreading
    """

    def __init__(self, size_calculator: SmartSizeCalculator = None):
        self.size_calc = size_calculator or SmartSizeCalculator()

    def calculate_optimal_entry(
        self,
        symbol: str,
        direction: str,
        target_price: float,
        total_size: float,
        num_levels: int = 3,
        spread_pct: float = 0.5,  # Total spread across levels
        account_id: str = "default",
    ) -> List[OptimizedOrder]:
        """
        Calculate optimal entry orders.

        Spreads entry across price levels to reduce slippage.
        """
        orders = []
        price = Decimal(str(target_price))
        size = Decimal(str(total_size))
        spread = Decimal(str(spread_pct)) / 100

        # Calculate size per level (decreasing as price gets worse)
        size_weights = [0.5, 0.3, 0.2][:num_levels]  # Front-loaded

        for i in range(num_levels):
            # Calculate price offset
            offset_pct = (
                (spread / (num_levels - 1) * i) if num_levels > 1 else Decimal(0)
            )

            if direction == "long":
                level_price = price * (1 - offset_pct)  # Lower is better for longs
            else:
                level_price = price * (1 + offset_pct)  # Higher is better for shorts

            # Calculate size for this level
            level_size = size * Decimal(
                str(size_weights[i] if i < len(size_weights) else size_weights[-1])
            )

            # Enforce minimum
            final_size, _, _ = self.size_calc.enforce_minimum(
                symbol, float(level_size), float(level_price), account_id
            )

            orders.append(
                OptimizedOrder(
                    symbol=symbol,
                    side="buy" if direction == "long" else "sell",
                    size=final_size,
                    price=level_price.quantize(Decimal("0.01")),
                    order_type="limit",
                    is_valid=True,
                )
            )

        return orders


# =============================================================================
# EXIT OPTIMIZER
# =============================================================================


class ExitOptimizer:
    """
    Optimizes exit execution with:
    - Partial profit taking at multiple levels
    - Trailing stops for runners
    - Dynamic adjustment based on volatility
    """

    def __init__(self, size_calculator: SmartSizeCalculator = None):
        self.size_calc = size_calculator or SmartSizeCalculator()

    def calculate_optimal_exits(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        current_price: float,
        total_size: float,
        unrealized_pnl_pct: float,
        account_id: str = "default",
    ) -> Dict[str, Any]:
        """
        Calculate optimal exit strategy based on current P&L.

        Returns recommendations for immediate and staged exits.
        """
        entry = Decimal(str(entry_price))
        current = Decimal(str(current_price))
        size = Decimal(str(total_size))

        recommendations = {
            "immediate_exit": None,
            "partial_exits": [],
            "trailing_stop": None,
            "hold": False,
        }

        # If in profit > 3%, recommend partial exit + trailing
        if unrealized_pnl_pct >= 3.0:
            # Take 40% off the table
            exit_size = size * Decimal("0.40")
            final_size, _, _ = self.size_calc.enforce_minimum(
                symbol, float(exit_size), float(current), account_id
            )

            recommendations["partial_exits"].append(
                {
                    "size": float(final_size),
                    "price": float(current),
                    "reason": f"Lock in {unrealized_pnl_pct:.1f}% profit on 40%",
                }
            )

            # Enable trailing on remainder
            recommendations["trailing_stop"] = {
                "callback_rate": 1.5,  # 1.5% trailing
                "size_pct": 0.60,  # On remaining 60%
            }

        # If in profit 1-3%, tighten stops
        elif unrealized_pnl_pct >= 1.0:
            recommendations["trailing_stop"] = {
                "callback_rate": 2.0,  # 2% trailing
                "size_pct": 1.0,  # On full position
            }
            recommendations["hold"] = True

        # If in loss > 2%, consider cutting
        elif unrealized_pnl_pct <= -2.0:
            recommendations["immediate_exit"] = {
                "reason": f"Cut loss at {unrealized_pnl_pct:.1f}%",
                "urgency": "high" if unrealized_pnl_pct <= -3.0 else "medium",
            }

        else:
            recommendations["hold"] = True

        return recommendations


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================


def create_3_level_tpsl(
    symbol: str,
    direction: str,
    entry_price: float,
    size: float,
    sl_pcts: Tuple[float, float, float] = (0.5, 1.0, 2.0),
    tp_pcts: Tuple[float, float, float] = (1.0, 2.0, 4.0),
    sl_sizes: Tuple[float, float, float] = (0.33, 0.33, 0.34),
    tp_sizes: Tuple[float, float, float] = (0.40, 0.35, 0.25),
) -> MultiLevelTPSL:
    """
    Quick helper to create 3-level TP/SL config.

    Args:
        symbol: Trading pair
        direction: "long" or "short"
        entry_price: Entry price
        size: Total position size
        sl_pcts: (SL1%, SL2%, SL3%) distance from entry
        tp_pcts: (TP1%, TP2%, TP3%) distance from entry
        sl_sizes: (SL1, SL2, SL3) size percentages (must sum to 1.0)
        tp_sizes: (TP1, TP2, TP3) size percentages (must sum to 1.0)
    """
    entry = Decimal(str(entry_price))

    stop_losses = []
    take_profits = []

    for i, (sl_pct, sl_size) in enumerate(zip(sl_pcts, sl_sizes)):
        distance = entry * Decimal(str(sl_pct)) / 100
        if direction == "long":
            price = entry - distance
        else:
            price = entry + distance

        stop_losses.append(
            StopLossLevel(
                level=TPSLLevel(i + 1),
                price=price.quantize(Decimal("0.01")),
                size_pct=sl_size,
            )
        )

    for i, (tp_pct, tp_size) in enumerate(zip(tp_pcts, tp_sizes)):
        distance = entry * Decimal(str(tp_pct)) / 100
        if direction == "long":
            price = entry + distance
        else:
            price = entry - distance

        take_profits.append(
            TakeProfitLevel(
                level=TPSLLevel(i + 1),
                price=price.quantize(Decimal("0.01")),
                size_pct=tp_size,
            )
        )

    return MultiLevelTPSL(
        symbol=symbol,
        direction=direction,
        entry_price=entry,
        total_size=Decimal(str(size)),
        stop_losses=stop_losses,
        take_profits=take_profits,
        enable_trailing=True,
        trailing_callback_rate=1.5,
    )
