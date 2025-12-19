#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
                    UNIFIED POSITION MANAGER - FATDOG V2
                      SINGLE SOURCE OF TRUTH FOR POSITIONS
═══════════════════════════════════════════════════════════════════════════════

RULE #5 COMPLIANCE: ONE MODULE ONLY - NO SCATTERED FUNCTIONALITY

This module consolidates ALL position-related functionality:
✓ Position tracking and monitoring
✓ TP/SL/TSL calculation and placement
✓ AI/ML-based scoring optimization
✓ Real-time position checking (15-second loops)
✓ Risk management and enforcement
✓ Integration with Bitget API
✓ Weights system integration

REPLACES ALL SCATTERED FILES:
- utilities/tp_sl_tsl_module/tp_sl_tsl_manager.py
- utilities/tp_sl_tsl_module/institutional_tp_sl_scorer.py
- tools/ENFORCE_TPSL.py
- tools/check_positions.py
- FATDOG.py position checking logic

USAGE:
    from src.ultra.position_manager.unified_position_manager import UnifiedPositionManager

    manager = UnifiedPositionManager()
    await manager.initialize()
    await manager.start_monitoring()
"""

import asyncio
import time
import logging
from decimal import Decimal
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import json
from datetime import datetime

# UTF-8 encoding enforcement
import os
import sys

os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Import dependencies
from src.ultra.worker.trade_executor.executor import BitgetTradeExecutor
from src.ultra.weights.bulletproof_weights_system import BulletproofWeightsSystem

# Configure logging
logger = logging.getLogger(__name__)


class ExitReason(Enum):
    """Reasons for position exit"""

    TAKE_PROFIT = "take_profit"
    STOP_LOSS = "stop_loss"
    TRAILING_STOP = "trailing_stop"
    MANUAL = "manual"
    LIQUIDATION = "liquidation"
    TIMEOUT = "timeout"
    RISK_LIMIT = "risk_limit"


@dataclass
class PositionLevels:
    """TP/SL levels for a position"""

    stop_loss: Decimal
    take_profit_1: Decimal
    take_profit_2: Decimal
    take_profit_3: Decimal
    trailing_stop_initial: Decimal
    trailing_stop_current: Decimal

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization"""
        return {
            "stop_loss": float(self.stop_loss),
            "take_profit_1": float(self.take_profit_1),
            "take_profit_2": float(self.take_profit_2),
            "take_profit_3": float(self.take_profit_3),
            "trailing_stop_initial": float(self.trailing_stop_initial),
            "trailing_stop_current": float(self.trailing_stop_current),
        }


@dataclass
class Position:
    """Complete position data"""

    symbol: str
    side: str  # "long" or "short"
    size: Decimal
    entry_price: Decimal
    mark_price: Decimal
    unrealized_pnl: Decimal
    margin: Decimal
    leverage: int

    # TP/SL levels
    levels: PositionLevels

    # Tracking data
    entry_time: float
    last_update: float
    highest_price: float = field(default=0.0)
    lowest_price: float = field(default=float("inf"))

    # Status flags
    has_tp_sl: bool = field(default=False)
    is_trailing: bool = field(default=False)
    exit_reason: Optional[ExitReason] = field(default=None)

    # AI/ML scores
    confidence_score: float = field(default=0.0)
    volatility_score: float = field(default=0.0)
    overall_score: float = field(default=0.0)

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization"""
        return {
            "symbol": self.symbol,
            "side": self.side,
            "size": float(self.size),
            "entry_price": float(self.entry_price),
            "mark_price": float(self.mark_price),
            "unrealized_pnl": float(self.unrealized_pnl),
            "margin": float(self.margin),
            "leverage": self.leverage,
            "levels": self.levels.to_dict(),
            "entry_time": self.entry_time,
            "last_update": self.last_update,
            "highest_price": self.highest_price,
            "lowest_price": self.lowest_price,
            "has_tp_sl": self.has_tp_sl,
            "is_trailing": self.is_trailing,
            "exit_reason": self.exit_reason.value if self.exit_reason else None,
            "confidence_score": self.confidence_score,
            "volatility_score": self.volatility_score,
            "overall_score": self.overall_score,
        }


@dataclass
class ExitSignal:
    """Signal to exit a position"""

    position_id: str
    reason: ExitReason
    exit_price: Optional[float] = None
    exit_size: Optional[float] = None
    metadata: Optional[Dict[str, Any]] = field(default_factory=dict)


class UnifiedPositionManager:
    """
    UNIFIED POSITION MANAGER - SINGLE SOURCE OF TRUTH

    This class consolidates ALL position management functionality:
    - Real-time position monitoring (15-second loops)
    - TP/SL/TSL calculation and placement
    - AI/ML-based optimization
    - Risk management and enforcement
    - Weights system integration
    """

    def __init__(
        self,
        check_interval: float = 15.0,  # 15-second monitoring
        max_drawdown_pct: float = 0.05,
        trailing_stop_pct: float = 0.02,
        take_profit_pct: float = 0.05,
        stop_loss_pct: float = 0.03,
    ):
        """Initialize unified position manager"""
        self.check_interval = check_interval
        self.max_drawdown_pct = max_drawdown_pct
        self.trailing_stop_pct = trailing_stop_pct
        self.take_profit_pct = take_profit_pct
        self.stop_loss_pct = stop_loss_pct

        # Core components
        self.executor: Optional[BitgetTradeExecutor] = None
        self.weights_system: Optional[BulletproofWeightsSystem] = None

        # Position tracking
        self.positions: Dict[str, Position] = {}
        self.position_history: List[Position] = []

        # Monitoring state
        self.monitoring_task: Optional[asyncio.Task] = None
        self.is_monitoring = False
        self.last_check_time = 0.0

        # Statistics
        self.stats = {
            "total_positions": 0,
            "active_positions": 0,
            "tp_hits": 0,
            "sl_hits": 0,
            "trailing_hits": 0,
            "risk_closures": 0,
            "total_pnl": 0.0,
        }

        logger.info("🎯 Unified Position Manager initialized")

    async def initialize(self) -> bool:
        """Initialize all components"""
        try:
            # Initialize trade executor
            self.executor = BitgetTradeExecutor()
            await self.executor.initialize_session()

            # Initialize weights system
            self.weights_system = BulletproofWeightsSystem()

            logger.info("✅ Unified Position Manager components initialized")
            return True

        except Exception as e:
            logger.error(f"❌ Failed to initialize: {e}")
            return False

    async def start_monitoring(self) -> None:
        """Start the autonomous position monitoring loop"""
        if self.is_monitoring:
            logger.warning("⚠️ Monitoring already started")
            return

        self.is_monitoring = True
        self.monitoring_task = asyncio.create_task(self._monitoring_loop())
        logger.info("🚀 Position monitoring started")

    async def stop_monitoring(self) -> None:
        """Stop the autonomous position monitoring loop"""
        if not self.is_monitoring:
            return

        self.is_monitoring = False
        if self.monitoring_task:
            self.monitoring_task.cancel()
            try:
                await self.monitoring_task
            except asyncio.CancelledError:
                pass

        logger.info("⏹️ Position monitoring stopped")

    async def _monitoring_loop(self) -> None:
        """Main monitoring loop - runs every 15 seconds"""
        logger.info("📍 Starting 15-second position monitoring loop")

        while self.is_monitoring:
            try:
                await self._check_all_positions()
                await asyncio.sleep(self.check_interval)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"❌ Error in monitoring loop: {e}")
                await asyncio.sleep(5)  # Brief pause on error

    async def _check_all_positions(self) -> None:
        """Check all positions and update tracking"""
        try:
            # Get current positions from exchange
            raw_positions = await self.executor.get_all_positions()

            # Process each position
            for raw_pos in raw_positions:
                await self._process_position_update(raw_pos)

            # Check for exit signals
            await self._check_exit_signals()

            # Enforce TP/SL on new positions
            await self._enforce_tp_sl()

            self.last_check_time = time.time()

        except Exception as e:
            logger.error(f"❌ Error checking positions: {e}")

    async def _process_position_update(self, raw_pos: dict) -> None:
        """Process a single position update"""
        try:
            symbol = raw_pos.get("symbol", "")
            size = float(raw_pos.get("size", 0))

            if size == 0:
                # Position closed - remove from tracking
                if symbol in self.positions:
                    await self._close_position(symbol, ExitReason.MANUAL)
                return

            # Extract position data
            mark_price = Decimal(str(raw_pos.get("markPrice", 0)))
            entry_price = Decimal(str(raw_pos.get("entryPrice", mark_price)))
            unrealized_pnl = Decimal(str(raw_pos.get("unrealizedPL", 0)))
            margin = Decimal(str(raw_pos.get("margin", 0)))
            leverage = int(raw_pos.get("leverage", 1))
            side = "long" if size > 0 else "short"

            # Check if this is a new position
            if symbol not in self.positions:
                # Calculate initial TP/SL levels using weights system
                levels = await self._calculate_tp_sl_levels(
                    symbol, side, entry_price, leverage
                )

                # Create new position
                position = Position(
                    symbol=symbol,
                    side=side,
                    size=Decimal(str(abs(size))),
                    entry_price=entry_price,
                    mark_price=mark_price,
                    unrealized_pnl=unrealized_pnl,
                    margin=margin,
                    leverage=leverage,
                    levels=levels,
                    entry_time=time.time(),
                    last_update=time.time(),
                    highest_price=float(mark_price) if side == "long" else 0.0,
                    lowest_price=float(mark_price) if side == "short" else float("inf"),
                )

                self.positions[symbol] = position
                self.stats["total_positions"] += 1
                self.stats["active_positions"] += 1

                logger.info(f"📈 New position: {symbol} {side} size={size}")

            else:
                # Update existing position
                position = self.positions[symbol]
                position.mark_price = mark_price
                position.unrealized_pnl = unrealized_pnl
                position.last_update = time.time()

                # Update trailing stops
                await self._update_trailing_stop(position)

        except Exception as e:
            logger.error(f"❌ Error processing position update: {e}")

    async def _calculate_tp_sl_levels(
        self, symbol: str, side: str, entry_price: Decimal, leverage: int
    ) -> PositionLevels:
        """Calculate TP/SL levels using integrated weights system"""
        try:
            # Get market data and scores from weights system
            scores = await self.weights_system.calculate_comprehensive_score(symbol)

            confidence = scores.get("confidence_score", 0.5)
            volatility = scores.get("volatility_score", 0.5)

            # Dynamic TP/SL calculation based on scores and leverage
            # Higher confidence = tighter stops, higher targets
            # Higher volatility = wider stops
            # Higher leverage = more conservative

            base_sl_pct = self.stop_loss_pct
            confidence_multiplier = 0.5 + (confidence * 0.5)  # 0.5 to 1.0
            volatility_multiplier = 1.0 + (volatility * 0.5)  # 1.0 to 1.5
            leverage_multiplier = max(
                0.3, 1.0 / leverage
            )  # Higher leverage = smaller stops

            stop_loss_pct = (
                base_sl_pct
                * confidence_multiplier
                * volatility_multiplier
                * leverage_multiplier
            )

            base_tp_pct = self.take_profit_pct
            confidence_tp_multiplier = 1.0 + (confidence * 2.0)  # 1.0 to 3.0
            leverage_tp_multiplier = max(0.3, 1.0 / leverage)

            take_profit_pct = (
                base_tp_pct * confidence_tp_multiplier * leverage_tp_multiplier
            )

            # Calculate actual price levels
            if side == "long":
                stop_loss = entry_price * (1 - Decimal(str(stop_loss_pct)))
                take_profit_1 = entry_price * (1 + Decimal(str(take_profit_pct * 0.5)))
                take_profit_2 = entry_price * (1 + Decimal(str(take_profit_pct * 0.8)))
                take_profit_3 = entry_price * (1 + Decimal(str(take_profit_pct)))
                trailing_initial = entry_price * (
                    1 + Decimal(str(take_profit_pct * 0.3))
                )
                trailing_current = trailing_initial
            else:
                stop_loss = entry_price * (1 + Decimal(str(stop_loss_pct)))
                take_profit_1 = entry_price * (1 - Decimal(str(take_profit_pct * 0.5)))
                take_profit_2 = entry_price * (1 - Decimal(str(take_profit_pct * 0.8)))
                take_profit_3 = entry_price * (1 - Decimal(str(take_profit_pct)))
                trailing_initial = entry_price * (
                    1 - Decimal(str(take_profit_pct * 0.3))
                )
                trailing_current = trailing_initial

            return PositionLevels(
                stop_loss=stop_loss,
                take_profit_1=take_profit_1,
                take_profit_2=take_profit_2,
                take_profit_3=take_profit_3,
                trailing_stop_initial=trailing_initial,
                trailing_stop_current=trailing_current,
            )

        except Exception as e:
            logger.error(f"❌ Error calculating TP/SL levels: {e}")
            # Return conservative defaults
            if side == "long":
                return PositionLevels(
                    stop_loss=entry_price * Decimal("0.97"),
                    take_profit_1=entry_price * Decimal("1.015"),
                    take_profit_2=entry_price * Decimal("1.024"),
                    take_profit_3=entry_price * Decimal("1.03"),
                    trailing_stop_initial=entry_price * Decimal("1.009"),
                    trailing_stop_current=entry_price * Decimal("1.009"),
                )
            else:
                return PositionLevels(
                    stop_loss=entry_price * Decimal("1.03"),
                    take_profit_1=entry_price * Decimal("0.985"),
                    take_profit_2=entry_price * Decimal("0.976"),
                    take_profit_3=entry_price * Decimal("0.97"),
                    trailing_stop_initial=entry_price * Decimal("0.991"),
                    trailing_stop_current=entry_price * Decimal("0.991"),
                )

    async def _update_trailing_stop(self, position: Position) -> None:
        """Update trailing stop based on price movement"""
        try:
            current_price = float(position.mark_price)

            if position.side == "long":
                # Update highest price
                position.highest_price = max(position.highest_price, current_price)

                # Only trail if in profit
                if current_price > float(position.entry_price):
                    potential_trailing = current_price * (1 - self.trailing_stop_pct)
                    if potential_trailing > float(
                        position.levels.trailing_stop_current
                    ):
                        position.levels.trailing_stop_current = Decimal(
                            str(potential_trailing)
                        )
                        position.is_trailing = True
                        logger.debug(
                            f"📈 Updated trailing stop for {position.symbol}: {potential_trailing}"
                        )

            else:
                # Update lowest price
                position.lowest_price = min(position.lowest_price, current_price)

                # Only trail if in profit
                if current_price < float(position.entry_price):
                    potential_trailing = current_price * (1 + self.trailing_stop_pct)
                    if potential_trailing < float(
                        position.levels.trailing_stop_current
                    ):
                        position.levels.trailing_stop_current = Decimal(
                            str(potential_trailing)
                        )
                        position.is_trailing = True
                        logger.debug(
                            f"📉 Updated trailing stop for {position.symbol}: {potential_trailing}"
                        )

        except Exception as e:
            logger.error(f"❌ Error updating trailing stop: {e}")

    async def _check_exit_signals(self) -> None:
        """Check all positions for exit signals"""
        exit_signals = []

        for symbol, position in self.positions.items():
            signals = await self._check_position_exit_conditions(position)
            exit_signals.extend(signals)

        # Process exit signals
        for signal in exit_signals:
            await self._execute_exit(signal)

    async def _check_position_exit_conditions(
        self, position: Position
    ) -> List[ExitSignal]:
        """Check if a position should be exited"""
        signals = []
        current_price = float(position.mark_price)

        # Calculate PnL percentage
        if position.side == "long":
            pnl_pct = (current_price - float(position.entry_price)) / float(
                position.entry_price
            )
        else:
            pnl_pct = (float(position.entry_price) - current_price) / float(
                position.entry_price
            )

        # Check take profit levels
        if position.side == "long":
            if current_price >= float(position.levels.take_profit_3):
                signals.append(
                    ExitSignal(
                        position_id=position.symbol,
                        reason=ExitReason.TAKE_PROFIT,
                        exit_price=current_price,
                        exit_size=float(position.size),
                        metadata={"level": 3, "pnl_pct": pnl_pct},
                    )
                )
            elif current_price >= float(position.levels.take_profit_2):
                signals.append(
                    ExitSignal(
                        position_id=position.symbol,
                        reason=ExitReason.TAKE_PROFIT,
                        exit_price=current_price,
                        exit_size=float(position.size) * 0.5,  # Partial exit
                        metadata={"level": 2, "pnl_pct": pnl_pct},
                    )
                )
            elif current_price >= float(position.levels.take_profit_1):
                signals.append(
                    ExitSignal(
                        position_id=position.symbol,
                        reason=ExitReason.TAKE_PROFIT,
                        exit_price=current_price,
                        exit_size=float(position.size) * 0.3,  # Smaller partial exit
                        metadata={"level": 1, "pnl_pct": pnl_pct},
                    )
                )
        else:
            if current_price <= float(position.levels.take_profit_3):
                signals.append(
                    ExitSignal(
                        position_id=position.symbol,
                        reason=ExitReason.TAKE_PROFIT,
                        exit_price=current_price,
                        exit_size=float(position.size),
                        metadata={"level": 3, "pnl_pct": pnl_pct},
                    )
                )
            elif current_price <= float(position.levels.take_profit_2):
                signals.append(
                    ExitSignal(
                        position_id=position.symbol,
                        reason=ExitReason.TAKE_PROFIT,
                        exit_price=current_price,
                        exit_size=float(position.size) * 0.5,
                        metadata={"level": 2, "pnl_pct": pnl_pct},
                    )
                )
            elif current_price <= float(position.levels.take_profit_1):
                signals.append(
                    ExitSignal(
                        position_id=position.symbol,
                        reason=ExitReason.TAKE_PROFIT,
                        exit_price=current_price,
                        exit_size=float(position.size) * 0.3,
                        metadata={"level": 1, "pnl_pct": pnl_pct},
                    )
                )

        # Check stop loss
        if position.side == "long" and current_price <= float(
            position.levels.stop_loss
        ):
            signals.append(
                ExitSignal(
                    position_id=position.symbol,
                    reason=ExitReason.STOP_LOSS,
                    exit_price=current_price,
                    exit_size=float(position.size),
                    metadata={"pnl_pct": pnl_pct},
                )
            )
        elif position.side == "short" and current_price >= float(
            position.levels.stop_loss
        ):
            signals.append(
                ExitSignal(
                    position_id=position.symbol,
                    reason=ExitReason.STOP_LOSS,
                    exit_price=current_price,
                    exit_size=float(position.size),
                    metadata={"pnl_pct": pnl_pct},
                )
            )

        # Check trailing stop
        if position.side == "long" and current_price <= float(
            position.levels.trailing_stop_current
        ):
            signals.append(
                ExitSignal(
                    position_id=position.symbol,
                    reason=ExitReason.TRAILING_STOP,
                    exit_price=current_price,
                    exit_size=float(position.size),
                    metadata={
                        "pnl_pct": pnl_pct,
                        "trailing_stop": float(position.levels.trailing_stop_current),
                    },
                )
            )
        elif position.side == "short" and current_price >= float(
            position.levels.trailing_stop_current
        ):
            signals.append(
                ExitSignal(
                    position_id=position.symbol,
                    reason=ExitReason.TRAILING_STOP,
                    exit_price=current_price,
                    exit_size=float(position.size),
                    metadata={
                        "pnl_pct": pnl_pct,
                        "trailing_stop": float(position.levels.trailing_stop_current),
                    },
                )
            )

        # Check max drawdown
        if pnl_pct <= -self.max_drawdown_pct:
            signals.append(
                ExitSignal(
                    position_id=position.symbol,
                    reason=ExitReason.RISK_LIMIT,
                    exit_price=current_price,
                    exit_size=float(position.size),
                    metadata={
                        "pnl_pct": pnl_pct,
                        "max_drawdown": self.max_drawdown_pct,
                    },
                )
            )

        return signals

    async def _execute_exit(self, signal: ExitSignal) -> None:
        """Execute position exit based on signal"""
        try:
            symbol = signal.position_id

            if symbol not in self.positions:
                return

            position = self.positions[symbol]

            # Place exit order
            side = "sell" if position.side == "long" else "buy"

            result = await self.executor.place_order(
                symbol=symbol,
                side=side,
                order_type="market",
                size=Decimal(str(signal.exit_size)),
                product_type="USDT-FUTURES",
            )

            if result and result.get("code") == "00000":
                logger.info(f"✅ Executed exit for {symbol}: {signal.reason.value}")
                await self._close_position(symbol, signal.reason)

                # Update statistics
                if signal.reason == ExitReason.TAKE_PROFIT:
                    self.stats["tp_hits"] += 1
                elif signal.reason == ExitReason.STOP_LOSS:
                    self.stats["sl_hits"] += 1
                elif signal.reason == ExitReason.TRAILING_STOP:
                    self.stats["trailing_hits"] += 1
                elif signal.reason == ExitReason.RISK_LIMIT:
                    self.stats["risk_closures"] += 1

                if signal.metadata:
                    pnl = signal.metadata.get("pnl_pct", 0)
                    self.stats["total_pnl"] += pnl
            else:
                logger.error(f"❌ Failed to execute exit for {symbol}: {result}")

        except Exception as e:
            logger.error(f"❌ Error executing exit: {e}")

    async def _close_position(self, symbol: str, reason: ExitReason) -> None:
        """Close position in tracking"""
        if symbol in self.positions:
            position = self.positions[symbol]
            position.exit_reason = reason
            self.position_history.append(position)
            del self.positions[symbol]
            self.stats["active_positions"] = max(0, self.stats["active_positions"] - 1)

    async def _enforce_tp_sl(self) -> None:
        """Ensure all positions have TP/SL orders attached"""
        for symbol, position in self.positions.items():
            if not position.has_tp_sl:
                try:
                    # Place TP/SL orders
                    result = await self.executor.place_pos_tpsl(
                        symbol=symbol,
                        product_type="USDT-FUTURES",
                        margin_coin="USDT",
                        hold_side=position.side,
                        stop_surplus_trigger_price=position.levels.take_profit_3,
                        stop_loss_trigger_price=position.levels.stop_loss,
                    )

                    if result and result.get("code") == "00000":
                        position.has_tp_sl = True
                        logger.info(f"✅ Attached TP/SL for {symbol}")
                    else:
                        logger.error(
                            f"❌ Failed to attach TP/SL for {symbol}: {result}"
                        )

                except Exception as e:
                    logger.error(f"❌ Error enforcing TP/SL for {symbol}: {e}")

    # Public API methods

    def get_position(self, symbol: str) -> Optional[Position]:
        """Get position by symbol"""
        return self.positions.get(symbol)

    def get_all_positions(self) -> Dict[str, Position]:
        """Get all active positions"""
        return self.positions.copy()

    def get_statistics(self) -> dict:
        """Get position management statistics"""
        return {
            **self.stats,
            "last_check_time": self.last_check_time,
            "is_monitoring": self.is_monitoring,
            "check_interval": self.check_interval,
        }

    def get_position_history(self, limit: int = 100) -> List[Position]:
        """Get position history"""
        return self.position_history[-limit:]

    async def manual_close_position(self, symbol: str) -> bool:
        """Manually close a position"""
        if symbol not in self.positions:
            logger.warning(f"⚠️ Position {symbol} not found")
            return False

        try:
            position = self.positions[symbol]
            side = "sell" if position.side == "long" else "buy"

            result = await self.executor.place_order(
                symbol=symbol,
                side=side,
                order_type="market",
                size=position.size,
                product_type="USDT-FUTURES",
            )

            if result and result.get("code") == "00000":
                await self._close_position(symbol, ExitReason.MANUAL)
                logger.info(f"✅ Manually closed position {symbol}")
                return True
            else:
                logger.error(f"❌ Failed to close position {symbol}: {result}")
                return False

        except Exception as e:
            logger.error(f"❌ Error manually closing position: {e}")
            return False

    async def update_settings(
        self,
        check_interval: Optional[float] = None,
        max_drawdown_pct: Optional[float] = None,
        trailing_stop_pct: Optional[float] = None,
        take_profit_pct: Optional[float] = None,
        stop_loss_pct: Optional[float] = None,
    ) -> None:
        """Update position manager settings"""
        if check_interval is not None:
            self.check_interval = check_interval
        if max_drawdown_pct is not None:
            self.max_drawdown_pct = max_drawdown_pct
        if trailing_stop_pct is not None:
            self.trailing_stop_pct = trailing_stop_pct
        if take_profit_pct is not None:
            self.take_profit_pct = take_profit_pct
        if stop_loss_pct is not None:
            self.stop_loss_pct = stop_loss_pct

        logger.info("🔧 Position manager settings updated")

    async def cleanup(self) -> None:
        """Cleanup resources"""
        await self.stop_monitoring()
        if self.executor:
            await self.executor.close_session()
        logger.info("🧹 Unified Position Manager cleaned up")


# Global instance
_unified_manager: Optional[UnifiedPositionManager] = None


def get_unified_position_manager() -> UnifiedPositionManager:
    """Get or create global unified position manager"""
    global _unified_manager
    if _unified_manager is None:
        _unified_manager = UnifiedPositionManager()
    return _unified_manager


# Export main class
__all__ = [
    "UnifiedPositionManager",
    "Position",
    "PositionLevels",
    "ExitSignal",
    "ExitReason",
    "get_unified_position_manager",
]
