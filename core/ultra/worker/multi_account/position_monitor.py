#!/usr/bin/env python3
"""
POSITION MONITOR - Centralized TP/SL/TSL Management
=====================================================

This module is the SINGLE SOURCE OF TRUTH for all position exit management.
ALL TP/SL/TSL placements MUST go through this monitor.

Key Features:
- Uses reduceOnly limit orders (NOT plan orders) for TP levels
- Centralized leverage tracking and audit
- Position health monitoring
- Emergency close capability
- Strict enforcement: NO TP/SL = CLOSE POSITION

Author: FAT DOG SYSTEM
"""

import asyncio
import time
import re
import traceback
from decimal import Decimal
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime

from .logging_utils import _log, _log_verbose, VERBOSE_DEBUG
import logging

logger = logging.getLogger(__name__)


@dataclass
class PositionTPSL:
    """Tracks TP/SL status for a position."""

    symbol: str
    direction: str  # "LONG" or "SHORT"
    entry_price: Decimal
    size: Decimal
    leverage: int
    created_at: float

    # TP/SL Status
    tp1_placed: bool = False
    tp2_placed: bool = False
    tp3_placed: bool = False
    sl_placed: bool = False
    tsl_placed: bool = False

    # Order IDs for tracking
    tp1_order_id: Optional[str] = None
    tp2_order_id: Optional[str] = None
    tp3_order_id: Optional[str] = None
    sl_order_id: Optional[str] = None
    tsl_order_id: Optional[str] = None

    # Retry tracking
    tp_sl_retry_count: int = 0
    last_retry_at: float = 0

    # Loser cleanup tracking
    last_pnl_check_at: float = 0
    negative_seconds: float = 0

    # Calculated levels
    tp1_price: Optional[Decimal] = None
    tp2_price: Optional[Decimal] = None
    tp3_price: Optional[Decimal] = None
    sl_price: Optional[Decimal] = None


@dataclass
class LeverageAudit:
    """Tracks leverage usage across positions."""

    symbol: str
    requested_leverage: int
    actual_leverage: int
    max_allowed: int
    timestamp: float
    status: str  # "OK", "REDUCED", "FAILED"
    reason: str = ""


class PositionMonitor:
    """
    Centralized Position Monitor for TP/SL/TSL Management.

    CRITICAL RULES:
    1. ALL TP orders use reduceOnly=True limit orders
    2. SL uses position TPSL API (exchange-managed)
    3. TSL uses trailing stop API when available
    4. Max 3 retries for TP/SL placement
    5. Max 60 seconds without TP/SL = EMERGENCY CLOSE
    6. All leverage changes are audited
    """

    # Configuration
    MAX_TPSL_RETRIES = 3
    MAX_AGE_WITHOUT_TPSL_SEC = 60
    TPSL_RETRY_INTERVAL_SEC = 5

    LOSER_EXIT_MIN_AGE_SEC = 15 * 60
    LOSER_EXIT_NEGATIVE_SEC = 10 * 60

    # ═══════════════════════════════════════════════════════════════════════════
    # LEVERAGE-AWARE TP/SL CALCULATION
    # ═══════════════════════════════════════════════════════════════════════════
    #
    # CRITICAL MATH:
    #   Margin Loss % = Price Move % × Leverage
    #
    #   Example at 50x:
    #     2% price move = 2% × 50 = 100% margin loss = LIQUIDATION
    #     1% price move = 1% × 50 = 50% margin loss
    #     0.5% price move = 0.5% × 50 = 25% margin loss
    #
    # CORRECT FORMULA:
    #   Max Price Move = Target Margin Loss / Leverage
    #
    #   For 10% max margin loss at 50x:
    #     SL = 10% / 50 = 0.2% price distance
    #
    # ═══════════════════════════════════════════════════════════════════════════

    # TARGET MARGIN LOSS (not price move!)
    SL_MARGIN_LOSS_PCT = Decimal("0.10")  # 10% of margin = max loss per trade
    TP1_MARGIN_GAIN_PCT = Decimal("0.15")  # 15% margin gain for TP1
    TP2_MARGIN_GAIN_PCT = Decimal("0.30")  # 30% margin gain for TP2
    TP3_MARGIN_GAIN_PCT = Decimal("0.50")  # 50% margin gain for TP3

    # MINIMUM PRICE DISTANCE (to avoid instant fills from spread)
    MIN_SL_PRICE_PCT = Decimal("0.003")  # 0.3% minimum SL distance
    MIN_TP_PRICE_PCT = Decimal("0.002")  # 0.2% minimum TP distance

    # TP Size Distribution
    TP1_SIZE_PCT = Decimal("0.40")  # 40%
    TP2_SIZE_PCT = Decimal("0.35")  # 35%
    TP3_SIZE_PCT = Decimal("0.25")  # 25%

    def __init__(self, executor, account_name: str = "Unknown"):
        """
        Initialize Position Monitor.

        Args:
            executor: BitgetTradeExecutor instance
            account_name: Account identifier for logging
        """
        self.executor = executor
        self.account_name = account_name

        # Position tracking
        self.positions: Dict[str, PositionTPSL] = {}

        # Leverage audit log
        self.leverage_audits: List[LeverageAudit] = []
        self._leverage_cache: Dict[str, int] = {}  # symbol -> max leverage

        # Metrics
        self.tp_sl_placements = 0
        self.tp_sl_successes = 0
        self.tp_sl_failures = 0
        self.emergency_closes = 0
        self.leverage_reductions = 0

        # Running state
        self._running = False
        self._monitor_task: Optional[asyncio.Task] = None

        _log("info", f"📊 [{account_name}] Position Monitor initialized")

    # ═══════════════════════════════════════════════════════════════════════════
    # LEVERAGE AUDIT SYSTEM
    # ═══════════════════════════════════════════════════════════════════════════

    async def audit_and_set_leverage(
        self, symbol: str, requested_leverage: int, hold_side: Optional[str] = None
    ) -> Tuple[int, str]:
        """
        Audit and set leverage with self-healing.

        Returns:
            Tuple of (actual_leverage_set, status_message)
        """
        _log(
            "info",
            f"🔍 [{self.account_name}] LEVERAGE AUDIT: {symbol} requesting {requested_leverage}x",
        )

        # Check cache first
        cached_max = self._leverage_cache.get(symbol)
        if cached_max and requested_leverage > cached_max:
            _log(
                "warning",
                f"⚠️ [{self.account_name}] Cached max leverage for {symbol} is {cached_max}x, reducing from {requested_leverage}x",
            )
            requested_leverage = cached_max

        try:
            # Attempt to set leverage
            result = await self.executor.set_leverage(
                symbol=symbol,
                leverage=requested_leverage,
                product_type="USDT-FUTURES",
                margin_coin="USDT",
                hold_side=hold_side,
            )

            # Check for success
            if result.get("code") == "00000":
                audit = LeverageAudit(
                    symbol=symbol,
                    requested_leverage=requested_leverage,
                    actual_leverage=requested_leverage,
                    max_allowed=requested_leverage,
                    timestamp=time.time(),
                    status="OK",
                    reason="Set successfully",
                )
                self.leverage_audits.append(audit)
                _log(
                    "info",
                    f"✅ [{self.account_name}] Leverage set: {symbol} @ {requested_leverage}x",
                )
                return requested_leverage, "OK"

            # Check for leverage limit error
            error_msg = str(result.get("msg", ""))
            if "leverage" in error_msg.lower() and (
                "limit" in error_msg.lower() or "cannot be greater" in error_msg.lower()
            ):
                # Extract max leverage from error
                limit_match = re.search(r"(\d+)", error_msg)
                if limit_match:
                    max_leverage = int(limit_match.group(1))
                    self._leverage_cache[symbol] = max_leverage
                    self.leverage_reductions += 1

                    _log(
                        "warning",
                        f"⚠️ [{self.account_name}] Leverage limit for {symbol}: {max_leverage}x (requested {requested_leverage}x)",
                    )

                    # Retry with reduced leverage
                    retry_result = await self.executor.set_leverage(
                        symbol=symbol,
                        leverage=max_leverage,
                        product_type="USDT-FUTURES",
                        margin_coin="USDT",
                        hold_side=hold_side,
                    )

                    audit = LeverageAudit(
                        symbol=symbol,
                        requested_leverage=requested_leverage,
                        actual_leverage=max_leverage,
                        max_allowed=max_leverage,
                        timestamp=time.time(),
                        status="REDUCED",
                        reason=f"Exchange limit: {max_leverage}x",
                    )
                    self.leverage_audits.append(audit)

                    if retry_result.get("code") == "00000":
                        _log(
                            "info",
                            f"✅ [{self.account_name}] Leverage set (reduced): {symbol} @ {max_leverage}x",
                        )
                        return (
                            max_leverage,
                            f"REDUCED from {requested_leverage}x to {max_leverage}x",
                        )

            # Other error
            audit = LeverageAudit(
                symbol=symbol,
                requested_leverage=requested_leverage,
                actual_leverage=0,
                max_allowed=0,
                timestamp=time.time(),
                status="FAILED",
                reason=error_msg,
            )
            self.leverage_audits.append(audit)
            _log(
                "error",
                f"❌ [{self.account_name}] Leverage set failed: {symbol} - {error_msg}",
            )
            return 0, f"FAILED: {error_msg}"

        except Exception as e:
            error_str = str(e)

            # Check for leverage limit in exception
            if "leverage" in error_str.lower():
                limit_match = re.search(r"(\d+)", error_str)
                if limit_match:
                    max_leverage = int(limit_match.group(1))
                    self._leverage_cache[symbol] = max_leverage
                    self.leverage_reductions += 1

                    # Retry with reduced leverage
                    try:
                        await self.executor.set_leverage(
                            symbol=symbol,
                            leverage=max_leverage,
                            product_type="USDT-FUTURES",
                            margin_coin="USDT",
                            hold_side=hold_side,
                        )
                        _log(
                            "info",
                            f"✅ [{self.account_name}] Leverage set (self-healed): {symbol} @ {max_leverage}x",
                        )
                        return max_leverage, f"SELF-HEALED to {max_leverage}x"
                    except Exception as retry_e:
                        _log(
                            "error",
                            f"❌ [{self.account_name}] Leverage retry failed: {retry_e}",
                        )

            _log("error", f"❌ [{self.account_name}] Leverage audit error: {e}")
            return 0, f"ERROR: {e}"

    def get_leverage_audit_report(self) -> Dict[str, Any]:
        """Get leverage audit summary."""
        total = len(self.leverage_audits)
        ok_count = sum(1 for a in self.leverage_audits if a.status == "OK")
        reduced_count = sum(1 for a in self.leverage_audits if a.status == "REDUCED")
        failed_count = sum(1 for a in self.leverage_audits if a.status == "FAILED")

        return {
            "total_audits": total,
            "ok": ok_count,
            "reduced": reduced_count,
            "failed": failed_count,
            "cached_limits": dict(self._leverage_cache),
            "recent_audits": [
                {
                    "symbol": a.symbol,
                    "requested": a.requested_leverage,
                    "actual": a.actual_leverage,
                    "status": a.status,
                    "reason": a.reason,
                }
                for a in self.leverage_audits[-10:]  # Last 10
            ],
        }

    # ═══════════════════════════════════════════════════════════════════════════
    # TP/SL/TSL PLACEMENT (reduceOnly)
    # ═══════════════════════════════════════════════════════════════════════════

    def register_position(
        self,
        symbol: str,
        direction: str,
        entry_price: Decimal,
        size: Decimal,
        leverage: int,
    ) -> PositionTPSL:
        """
        Register a new position for TP/SL monitoring.

        Args:
            symbol: Trading symbol
            direction: "LONG" or "SHORT"
            entry_price: Entry price
            size: Position size
            leverage: Leverage used

        Returns:
            PositionTPSL tracking object
        """
        position = PositionTPSL(
            symbol=symbol,
            direction=direction.upper(),
            entry_price=entry_price,
            size=size,
            leverage=leverage,
            created_at=time.time(),
        )

        # ═══════════════════════════════════════════════════════════════════════
        # LEVERAGE-AWARE TP/SL CALCULATION
        # ═══════════════════════════════════════════════════════════════════════
        #
        # Formula: Price Move % = Target Margin % / Leverage
        #
        # Example at 50x leverage:
        #   10% margin loss target → 10% / 50 = 0.2% price SL
        #   15% margin gain target → 15% / 50 = 0.3% price TP1
        #
        # This ensures we lose MAX 10% of margin, not 100% (liquidation)
        # ═══════════════════════════════════════════════════════════════════════

        lev = Decimal(str(leverage))

        # Calculate price distances from margin targets
        sl_price_pct = max(self.SL_MARGIN_LOSS_PCT / lev, self.MIN_SL_PRICE_PCT)
        tp1_price_pct = max(self.TP1_MARGIN_GAIN_PCT / lev, self.MIN_TP_PRICE_PCT)
        tp2_price_pct = max(self.TP2_MARGIN_GAIN_PCT / lev, self.MIN_TP_PRICE_PCT)
        tp3_price_pct = max(self.TP3_MARGIN_GAIN_PCT / lev, self.MIN_TP_PRICE_PCT)

        # Calculate actual margin impact for logging
        sl_margin_impact = sl_price_pct * lev * 100  # As percentage
        tp1_margin_impact = tp1_price_pct * lev * 100

        if direction.upper() == "LONG":
            position.tp1_price = entry_price * (1 + tp1_price_pct)
            position.tp2_price = entry_price * (1 + tp2_price_pct)
            position.tp3_price = entry_price * (1 + tp3_price_pct)
            position.sl_price = entry_price * (1 - sl_price_pct)
        else:  # SHORT
            position.tp1_price = entry_price * (1 - tp1_price_pct)
            position.tp2_price = entry_price * (1 - tp2_price_pct)
            position.tp3_price = entry_price * (1 - tp3_price_pct)
            position.sl_price = entry_price * (1 + sl_price_pct)

        self.positions[symbol] = position

        # Calculate notional for context
        notional = float(entry_price * size)
        margin = notional / leverage

        _log(
            "info",
            f"📝 [{self.account_name}] Position registered: {direction} {symbol}",
        )
        _log("info", f"   Entry: ${entry_price} | Size: {size} | Leverage: {leverage}x")
        _log("info", f"   💰 Notional: ${notional:.2f} | Margin: ${margin:.2f}")
        _log("info", f"   📊 LEVERAGE-AWARE TP/SL (based on MARGIN impact, not price):")
        _log(
            "info",
            f"   TP1: ${position.tp1_price:.6f} ({float(tp1_price_pct)*100:.2f}% price = {float(tp1_margin_impact):.1f}% margin gain)",
        )
        _log(
            "info",
            f"   TP2: ${position.tp2_price:.6f} ({float(tp2_price_pct)*100:.2f}% price = {float(self.TP2_MARGIN_GAIN_PCT)*100:.0f}% margin gain)",
        )
        _log(
            "info",
            f"   TP3: ${position.tp3_price:.6f} ({float(tp3_price_pct)*100:.2f}% price = {float(self.TP3_MARGIN_GAIN_PCT)*100:.0f}% margin gain)",
        )
        _log(
            "info",
            f"   🛑 SL:  ${position.sl_price:.6f} ({float(sl_price_pct)*100:.2f}% price = {float(sl_margin_impact):.1f}% margin loss)",
        )

        return position

    async def place_tp_sl_for_position(
        self,
        symbol: str,
        custom_tp_levels: Optional[Dict[str, Decimal]] = None,
        custom_sl: Optional[Decimal] = None,
    ) -> bool:
        """
        Place TP/SL orders for a registered position using reduceOnly limit orders.

        Args:
            symbol: Symbol to place TP/SL for
            custom_tp_levels: Optional custom TP levels {"tp1": price, "tp2": price, "tp3": price}
            custom_sl: Optional custom SL price

        Returns:
            True if all orders placed successfully
        """
        position = self.positions.get(symbol)
        if not position:
            _log(
                "error", f"❌ [{self.account_name}] No registered position for {symbol}"
            )
            return False

        self.tp_sl_placements += 1

        # Use custom levels if provided
        tp1_price = (
            custom_tp_levels.get("tp1", position.tp1_price)
            if custom_tp_levels
            else position.tp1_price
        )
        tp2_price = (
            custom_tp_levels.get("tp2", position.tp2_price)
            if custom_tp_levels
            else position.tp2_price
        )
        tp3_price = (
            custom_tp_levels.get("tp3", position.tp3_price)
            if custom_tp_levels
            else position.tp3_price
        )
        sl_price = custom_sl or position.sl_price

        # Calculate sizes
        tp1_size = (position.size * self.TP1_SIZE_PCT).quantize(Decimal("0.0001"))
        tp2_size = (position.size * self.TP2_SIZE_PCT).quantize(Decimal("0.0001"))
        tp3_size = position.size - tp1_size - tp2_size

        # Determine exit side
        exit_side = "sell" if position.direction == "LONG" else "buy"
        hold_side = "long" if position.direction == "LONG" else "short"

        _log(
            "info",
            f"📊 [{self.account_name}] Placing TP/SL for {symbol} ({position.direction})",
        )
        _log("info", f"   TP1: ${tp1_price:.6f} (40% = {tp1_size})")
        _log("info", f"   TP2: ${tp2_price:.6f} (35% = {tp2_size})")
        _log("info", f"   TP3: ${tp3_price:.6f} (25% = {tp3_size})")
        _log("info", f"   SL:  ${sl_price:.6f} (100%)")

        success_count = 0

        # ═══════════════════════════════════════════════════════════════════════
        # TP1 - reduceOnly limit order (40%)
        # ═══════════════════════════════════════════════════════════════════════
        if not position.tp1_placed:
            try:
                result = await self.executor.place_limit_order(
                    symbol=symbol,
                    side=exit_side,
                    price=tp1_price,
                    quantity=tp1_size,
                    leverage=position.leverage,
                    reduce_only=True,
                )
                if result and result.get("data", {}).get("orderId"):
                    position.tp1_placed = True
                    position.tp1_order_id = result["data"]["orderId"]
                    success_count += 1
                    _log(
                        "info",
                        f"✅ [{self.account_name}] TP1 placed: {exit_side} {tp1_size} @ ${tp1_price:.6f}",
                    )
            except Exception as e:
                _log("warning", f"⚠️ [{self.account_name}] TP1 failed: {e}")
        else:
            success_count += 1  # Already placed

        # ═══════════════════════════════════════════════════════════════════════
        # TP2 - reduceOnly limit order (35%)
        # ═══════════════════════════════════════════════════════════════════════
        if not position.tp2_placed:
            try:
                result = await self.executor.place_limit_order(
                    symbol=symbol,
                    side=exit_side,
                    price=tp2_price,
                    quantity=tp2_size,
                    leverage=position.leverage,
                    reduce_only=True,
                )
                if result and result.get("data", {}).get("orderId"):
                    position.tp2_placed = True
                    position.tp2_order_id = result["data"]["orderId"]
                    success_count += 1
                    _log(
                        "info",
                        f"✅ [{self.account_name}] TP2 placed: {exit_side} {tp2_size} @ ${tp2_price:.6f}",
                    )
            except Exception as e:
                _log("warning", f"⚠️ [{self.account_name}] TP2 failed: {e}")
        else:
            success_count += 1

        # ═══════════════════════════════════════════════════════════════════════
        # TP3 - reduceOnly limit order (25%)
        # ═══════════════════════════════════════════════════════════════════════
        if not position.tp3_placed:
            try:
                result = await self.executor.place_limit_order(
                    symbol=symbol,
                    side=exit_side,
                    price=tp3_price,
                    quantity=tp3_size,
                    leverage=position.leverage,
                    reduce_only=True,
                )
                if result and result.get("data", {}).get("orderId"):
                    position.tp3_placed = True
                    position.tp3_order_id = result["data"]["orderId"]
                    success_count += 1
                    _log(
                        "info",
                        f"✅ [{self.account_name}] TP3 placed: {exit_side} {tp3_size} @ ${tp3_price:.6f}",
                    )
            except Exception as e:
                _log("warning", f"⚠️ [{self.account_name}] TP3 failed: {e}")
        else:
            success_count += 1

        # ═══════════════════════════════════════════════════════════════════════
        # SL - Position TPSL API (exchange-managed, protects full position)
        # ═══════════════════════════════════════════════════════════════════════
        if not position.sl_placed:
            try:
                result = await self.executor.place_pos_tpsl(
                    symbol=symbol,
                    product_type="USDT-FUTURES",
                    margin_coin="USDT",
                    hold_side=hold_side,
                    stop_loss_trigger_price=sl_price,
                    stop_loss_trigger_type="mark_price",
                    stop_loss_execute_price=Decimal("0"),  # Market execution
                )
                if result.get("code") == "00000":
                    position.sl_placed = True
                    position.sl_order_id = result.get("data", {}).get("orderId")
                    success_count += 1
                    _log("info", f"✅ [{self.account_name}] SL placed: ${sl_price:.6f}")
            except Exception as e:
                _log("warning", f"⚠️ [{self.account_name}] SL failed: {e}")
        else:
            success_count += 1

        # Update retry tracking
        position.tp_sl_retry_count += 1
        position.last_retry_at = time.time()

        # Evaluate success
        if success_count >= 4:
            self.tp_sl_successes += 1
            _log(
                "info",
                f"✅ [{self.account_name}] All TP/SL placed for {symbol} ({success_count}/4)",
            )
            return True
        elif success_count >= 3:
            _log(
                "warning",
                f"⚠️ [{self.account_name}] Partial TP/SL for {symbol} ({success_count}/4)",
            )
            return True
        else:
            self.tp_sl_failures += 1
            _log(
                "error",
                f"❌ [{self.account_name}] TP/SL placement failed for {symbol} ({success_count}/4)",
            )
            return False

    async def place_trailing_stop(
        self,
        symbol: str,
        callback_pct: Decimal = Decimal("0.02"),  # 2% trailing distance
        activation_pct: Decimal = Decimal("0.01"),  # Activate at 1% profit
    ) -> bool:
        """
        Place trailing stop for a position.

        Args:
            symbol: Symbol to place TSL for
            callback_pct: Trailing callback percentage
            activation_pct: Profit percentage to activate trailing

        Returns:
            True if placed successfully
        """
        position = self.positions.get(symbol)
        if not position:
            _log(
                "error", f"❌ [{self.account_name}] No registered position for {symbol}"
            )
            return False

        if position.tsl_placed:
            _log("debug", f"⏭️ [{self.account_name}] TSL already placed for {symbol}")
            return True

        try:
            # Calculate trigger price
            if position.direction == "LONG":
                trigger_price = position.entry_price * (1 + activation_pct)
                order_side = "sell"
            else:
                trigger_price = position.entry_price * (1 - activation_pct)
                order_side = "buy"

            _log("info", f"📊 [{self.account_name}] Placing TSL for {symbol}")
            _log(
                "info",
                f"   Trigger: ${trigger_price:.6f} | Callback: {callback_pct * 100}%",
            )

            result = await self.executor.place_trailing_stop(
                symbol=symbol,
                product_type="USDT-FUTURES",
                margin_mode="crossed",
                margin_coin="USDT",
                size=position.size,
                side=order_side,
                trigger_price=trigger_price,
                callback_ratio=str(callback_pct),
            )

            if result.get("code") == "00000":
                position.tsl_placed = True
                position.tsl_order_id = result.get("data", {}).get("orderId")
                _log("info", f"✅ [{self.account_name}] TSL placed for {symbol}")
                return True
            else:
                _log(
                    "warning",
                    f"⚠️ [{self.account_name}] TSL failed: {result.get('msg')}",
                )
                return False

        except Exception as e:
            _log("error", f"❌ [{self.account_name}] TSL error: {e}")
            return False

    # ═══════════════════════════════════════════════════════════════════════════
    # EMERGENCY CLOSE
    # ═══════════════════════════════════════════════════════════════════════════

    async def emergency_close_position(
        self,
        symbol: str,
        reason: str = "TP/SL placement failed",
    ) -> bool:
        """
        Emergency close a position when TP/SL cannot be placed.

        Uses reduceOnly limit order at aggressive price to ensure fill.

        Args:
            symbol: Symbol to close
            reason: Reason for emergency close

        Returns:
            True if close order placed
        """
        position = self.positions.get(symbol)
        if not position:
            _log(
                "error",
                f"❌ [{self.account_name}] No position to emergency close: {symbol}",
            )
            return False

        self.emergency_closes += 1

        _log("warning", f"🚨 [{self.account_name}] EMERGENCY CLOSE: {symbol}")
        _log("warning", f"   Reason: {reason}")

        try:
            # Get current price
            ticker = await self.executor.fetch_ticker(symbol)
            current_price = Decimal(str(ticker.get("last", ticker.get("lastPr", 0))))

            if current_price <= 0:
                _log(
                    "error",
                    f"❌ [{self.account_name}] Cannot get price for emergency close",
                )
                return False

            # Calculate aggressive exit price (0.2% worse to ensure fill)
            if position.direction == "LONG":
                exit_price = current_price * Decimal("0.998")  # 0.2% below
                exit_side = "sell"
            else:
                exit_price = current_price * Decimal("1.002")  # 0.2% above
                exit_side = "buy"

            _log(
                "warning", f"   Current: ${current_price:.6f} | Exit: ${exit_price:.6f}"
            )

            # Place reduceOnly close order
            result = await self.executor.place_limit_order(
                symbol=symbol,
                side=exit_side,
                price=exit_price,
                quantity=position.size,
                leverage=position.leverage,
                reduce_only=True,
            )

            if result and result.get("data", {}).get("orderId"):
                order_id = result["data"]["orderId"]
                _log(
                    "warning",
                    f"✅ [{self.account_name}] Emergency close placed: {order_id}",
                )

                # Remove from tracking
                del self.positions[symbol]
                return True
            else:
                _log(
                    "error",
                    f"❌ [{self.account_name}] Emergency close failed: {result}",
                )
                return False

        except Exception as e:
            _log("error", f"❌ [{self.account_name}] Emergency close error: {e}")
            return False

    # ═══════════════════════════════════════════════════════════════════════════
    # MONITORING LOOP
    # ═══════════════════════════════════════════════════════════════════════════

    async def start_monitoring(self):
        """Start the position monitoring loop."""
        if self._running:
            return

        self._running = True
        self._monitor_task = asyncio.create_task(self._monitoring_loop())
        _log("info", f"🔄 [{self.account_name}] Position Monitor started")

    async def stop_monitoring(self):
        """Stop the position monitoring loop."""
        self._running = False
        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass
        _log("info", f"🛑 [{self.account_name}] Position Monitor stopped")

    async def _monitoring_loop(self):
        """Main monitoring loop - checks positions and enforces TP/SL."""
        while self._running:
            try:
                await self._check_all_positions()
                await asyncio.sleep(5)  # Check every 5 seconds
            except asyncio.CancelledError:
                break
            except Exception as e:
                _log("error", f"❌ [{self.account_name}] Monitor loop error: {e}")
                await asyncio.sleep(10)

    async def _check_all_positions(self):
        """Check all positions for TP/SL status and enforce rules."""
        now = time.time()

        # Build a snapshot of current exchange PnL by symbol (best-effort)
        pnl_by_symbol: Dict[str, float] = {}
        raw_positions = []
        try:
            raw_positions = await self.executor.get_positions()
            for raw in raw_positions or []:
                try:
                    symbol = str(raw.get("symbol") or "").replace("_UMCBL", "")
                    if not symbol:
                        continue
                    unreal = raw.get("unrealized_pnl")
                    if unreal is None:
                        unreal = raw.get("unrealizedPL")
                    pnl_by_symbol[symbol] = float(unreal or 0.0)
                except Exception:
                    continue
        except Exception:
            pnl_by_symbol = {}
            raw_positions = []

        # Adopt any open exchange positions that are not yet tracked
        for raw in raw_positions or []:
            try:
                symbol = str(raw.get("symbol") or "").replace("_UMCBL", "")
                if not symbol or symbol in self.positions:
                    continue

                total = raw.get("total")
                if total is None:
                    total = raw.get("size")
                if total is None:
                    continue

                total_f = float(total)
                if total_f == 0:
                    continue

                hold_side = (raw.get("holdSide") or raw.get("side") or "").lower()
                direction = "LONG" if "long" in hold_side or total_f > 0 else "SHORT"

                entry = raw.get("openPriceAvg")
                if entry is None:
                    entry = raw.get("avrgPrice")
                if entry is None:
                    entry = raw.get("entryPrice")
                entry_price = Decimal(str(entry or "0"))
                if entry_price <= 0:
                    continue

                lev = raw.get("leverage")
                leverage = int(float(lev or 1))

                created_at = now
                ctime = raw.get("cTime")
                if ctime is None:
                    ctime = raw.get("openTime")
                if ctime is not None:
                    try:
                        created_at = float(ctime) / 1000.0
                    except Exception:
                        created_at = now

                size = Decimal(str(abs(total_f)))
                adopted = PositionTPSL(
                    symbol=symbol,
                    direction=direction,
                    entry_price=entry_price,
                    size=size,
                    leverage=leverage,
                    created_at=created_at,
                )
                self.positions[symbol] = adopted
                _log(
                    "info",
                    f"🔄 [{self.account_name}] Adopted existing position for monitoring: {symbol} {direction} size={size} entry={entry_price} created_at={created_at}",
                )
            except Exception:
                continue

        for symbol, position in list(self.positions.items()):
            # LOSER CLEANUP RULE
            age_sec = now - position.created_at
            if age_sec >= self.LOSER_EXIT_MIN_AGE_SEC:
                dt = now - (position.last_pnl_check_at or now)
                if dt < 0:
                    dt = 0
                position.last_pnl_check_at = now

                pnl = pnl_by_symbol.get(symbol)
                if pnl is not None and pnl < 0:
                    position.negative_seconds += dt

                if position.negative_seconds >= self.LOSER_EXIT_NEGATIVE_SEC:
                    _log(
                        "warning",
                        f"⏱️ [{self.account_name}] Loser cleanup triggered for {symbol}: age={age_sec:.0f}s negative={position.negative_seconds:.0f}s pnl={pnl}",
                    )
                    try:
                        await self.executor.position_manager.close_position(
                            symbol=symbol,
                            margin_coin="USDT",
                            order_type="market",
                        )
                        del self.positions[symbol]
                    except Exception as e:
                        _log(
                            "warning",
                            f"⚠️ [{self.account_name}] Loser cleanup close failed for {symbol}, attempting emergency close: {e}",
                        )
                        await self.emergency_close_position(symbol, "Loser cleanup")
                    continue

            # Check if TP/SL is complete
            tp_sl_complete = (
                position.tp1_placed
                and position.tp2_placed
                and position.tp3_placed
                and position.sl_placed
            )

            if tp_sl_complete:
                continue

            # Check age without TP/SL
            age = now - position.created_at

            # Check if we should retry
            time_since_retry = now - position.last_retry_at
            should_retry = time_since_retry >= self.TPSL_RETRY_INTERVAL_SEC

            # STRICT ENFORCEMENT: Emergency close if too many retries or too old
            if position.tp_sl_retry_count >= self.MAX_TPSL_RETRIES:
                _log(
                    "warning",
                    f"🚨 [{self.account_name}] Max TP/SL retries reached for {symbol}",
                )
                await self.emergency_close_position(
                    symbol, f"Max retries ({self.MAX_TPSL_RETRIES}) exceeded"
                )
                continue

            if age > self.MAX_AGE_WITHOUT_TPSL_SEC:
                _log(
                    "warning",
                    f"🚨 [{self.account_name}] Position {symbol} too old without TP/SL ({age:.0f}s)",
                )
                await self.emergency_close_position(
                    symbol, f"Max age ({self.MAX_AGE_WITHOUT_TPSL_SEC}s) exceeded"
                )
                continue

            # Retry TP/SL placement
            if should_retry:
                _log(
                    "info",
                    f"🔄 [{self.account_name}] Retrying TP/SL for {symbol} (attempt {position.tp_sl_retry_count + 1})",
                )
                await self.place_tp_sl_for_position(symbol)

    def get_status(self) -> Dict[str, Any]:
        """Get monitor status summary."""
        return {
            "account_name": self.account_name,
            "running": self._running,
            "positions_tracked": len(self.positions),
            "tp_sl_placements": self.tp_sl_placements,
            "tp_sl_successes": self.tp_sl_successes,
            "tp_sl_failures": self.tp_sl_failures,
            "emergency_closes": self.emergency_closes,
            "leverage_reductions": self.leverage_reductions,
            "positions": {
                symbol: {
                    "direction": p.direction,
                    "entry_price": float(p.entry_price),
                    "size": float(p.size),
                    "leverage": p.leverage,
                    "tp1_placed": p.tp1_placed,
                    "tp2_placed": p.tp2_placed,
                    "tp3_placed": p.tp3_placed,
                    "sl_placed": p.sl_placed,
                    "tsl_placed": p.tsl_placed,
                    "retry_count": p.tp_sl_retry_count,
                    "age_sec": time.time() - p.created_at,
                }
                for symbol, p in self.positions.items()
            },
        }


# Singleton instance per account
_monitors: Dict[str, "PositionMonitor"] = {}


def get_position_monitor(executor, account_name: str = "Default") -> PositionMonitor:
    """Get or create a PositionMonitor for an account."""
    if account_name not in _monitors:
        _monitors[account_name] = PositionMonitor(executor, account_name)
    return _monitors[account_name]
