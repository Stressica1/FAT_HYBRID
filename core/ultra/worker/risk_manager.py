#!/usr/bin/env python3
"""
Risk Manager Module
===================

Handles risk management, TP/SL, and position management for trading workers.
"""

import time
import os
import json
from typing import Dict, List, Optional, Any, Tuple
from decimal import Decimal

from ..utils.lightweight_debug_suite import DebugSuite
from ..position_manager.unified_position_manager import (
    UnifiedPositionManager,
    ExitReason,
    Position,
    PositionLevels,
    ExitSignal,
)

# AI Models integration
try:
    from ..strategies.ai_models import get_ai_manager

    AI_MODELS_AVAILABLE = True
except ImportError:
    AI_MODELS_AVAILABLE = False

# Debug will be passed from trading worker
debug = None


class RiskManager:
    """Handles risk management and position protection with AI training data collection"""

    def __init__(self, debug_instance=None):
        global debug
        debug = debug_instance or debug

        self.position_manager = None  # UnifiedPositionManager instance
        self.active_positions: Dict[str, Dict[str, Any]] = {}

        # AI training data collection
        self.ai_manager = None
        self.ai_data_collection_enabled = True

        # Initialize unified position manager
        self._initialize_position_manager()

        # Initialize AI manager if available
        self._initialize_ai_manager()

    def _initialize_ai_manager(self):
        """Initialize AI manager for training data collection"""
        try:
            if AI_MODELS_AVAILABLE and self.ai_data_collection_enabled:
                self.ai_manager = get_ai_manager()
                debug.info("✅ AI Manager initialized for training data collection")
            else:
                debug.info(
                    "ℹ️ AI Models not available - training data collection disabled"
                )
                self.ai_data_collection_enabled = False
        except Exception as e:
            debug.warning(f"⚠️ AI Manager initialization failed: {e}")
            self.ai_data_collection_enabled = False

    def _initialize_position_manager(self):
        """Initialize the unified position manager"""
        try:
            self.position_manager = UnifiedPositionManager(
                check_interval=15.0,
                max_drawdown_pct=0.05,
                trailing_stop_pct=0.02,
                take_profit_pct=0.05,
                stop_loss_pct=0.03,
            )
            debug.info("✅ Risk Manager initialized with UnifiedPositionManager")
        except Exception as e:
            debug.warning(f"⚠️ UnifiedPositionManager initialization failed: {e}")
            self.position_manager = None

    async def setup_position_protection(
        self, symbol: str, entry_price: float, position_size: float, position_side: str
    ) -> Optional[Dict[str, Any]]:
        """Setup TP/SL levels for a new position"""
        try:
            if not self.position_manager:
                debug.warning(f"⚠️ No position manager available for {symbol}")
                return None

            # Store position info with market data for AI training
            self.active_positions[symbol] = {
                "entry_price": entry_price,
                "size": position_size,
                "side": position_side,
                "entry_time": time.time(),
                "entry_market_data": self._capture_market_data_snapshot(symbol),
            }

            debug.info(f"🛡️ Position protection setup for {symbol} {position_side}")

            # Return None since UnifiedPositionManager handles TP/SL internally
            return None

        except Exception as e:
            debug.error(f"❌ Position protection setup failed for {symbol}: {e}")
            return None

    # TP/SL calculation and monitoring are consolidated into UnifiedPositionManager.

    async def calculate_position_risk(
        self, symbol: str, current_price: float
    ) -> Dict[str, float]:
        """Calculate risk metrics for a position"""
        try:
            position = self.active_positions.get(symbol)
            if not position:
                return {}

            entry_price = position["entry_price"]
            side = position["side"]

            # Calculate unrealized PnL
            if side.lower() == "long":
                pnl_pct = (current_price - entry_price) / entry_price
            else:
                pnl_pct = (entry_price - current_price) / entry_price

            # Risk limits and TP/SL are enforced by UnifiedPositionManager.
            # Here we only report a conservative default max loss.
            max_loss_pct = -0.03  # Default 3% loss

            # Calculate risk-adjusted return
            if abs(max_loss_pct) > 0:
                risk_adjusted_return = pnl_pct / abs(max_loss_pct)
            else:
                risk_adjusted_return = 0

            return {
                "pnl_pct": pnl_pct,
                "max_loss_pct": max_loss_pct,
                "risk_adjusted_return": risk_adjusted_return,
                "current_price": current_price,
                "entry_price": entry_price,
            }

        except Exception as e:
            debug.error(f"Position risk calculation failed for {symbol}: {e}")
            return {}

    def _capture_market_data_snapshot(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Capture market data snapshot for AI training"""
        try:
            # This would be populated by the trading worker with real market data
            # For now, return placeholder that will be filled by actual trading system
            return {
                "symbol": symbol,
                "timestamp": time.time(),
                "price": 0.0,  # To be filled by trading worker
                "volume": 0.0,  # To be filled by trading worker
                "orderbook": {},  # To be filled by trading worker
                "recent_trades": [],  # To be filled by trading worker
                "price_history": [],  # To be filled by trading worker
                "volume_history": [],  # To be filled by trading worker
            }
        except Exception as e:
            debug.error(f"Failed to capture market data snapshot: {e}")
            return None

    def record_execution_result(
        self,
        symbol: str,
        entry_price: float,
        exit_price: float,
        position_side: str,
        position_size: float,
        exit_reason: str,
        market_data: Optional[Dict[str, Any]] = None,
    ):
        """
        Record trade execution result for AI training data collection.

        Args:
            symbol: Trading symbol
            entry_price: Position entry price
            exit_price: Position exit price
            position_side: LONG or SHORT
            position_size: Position size
            exit_reason: Reason for position exit
            market_data: Market data at exit time
        """
        try:
            if not self.ai_data_collection_enabled or not self.ai_manager:
                return

            # Calculate PnL
            if position_side.lower() == "long":
                pnl_pct = (exit_price - entry_price) / entry_price
            else:  # short
                pnl_pct = (entry_price - exit_price) / entry_price

            # Get market data (use exit market data or entry snapshot)
            if market_data:
                training_market_data = market_data
            else:
                # Use entry market data as fallback
                position_info = self.active_positions.get(symbol, {})
                training_market_data = position_info.get("entry_market_data", {})
                # Update with exit price
                if training_market_data:
                    training_market_data["price"] = exit_price
                    training_market_data["prev_price"] = entry_price

            if not training_market_data:
                debug.warning(f"No market data available for AI training: {symbol}")
                return

            # Record trade execution with AI manager
            metadata = {
                "symbol": symbol,
                "side": position_side,
                "exit_reason": exit_reason,
                "leverage": 1,  # Default leverage, can be updated by trading worker
                "recorded_by": "RiskManager",
            }

            self.ai_manager.record_trade_execution(
                market_data=training_market_data,
                position_size=position_size,
                stop_loss=abs(entry_price - exit_price)
                / entry_price,  # Stop loss distance
                actual_pnl=pnl_pct,
                metadata=metadata,
            )

            debug.info(
                f"📊 AI training data recorded: {symbol} {position_side} "
                f"PnL={pnl_pct:.3%} ({exit_reason})"
            )

        except Exception as e:
            debug.error(f"Failed to record AI training data: {e}")

    def update_position_market_data(self, symbol: str, market_data: Dict[str, Any]):
        """
        Update market data for an active position.
        Called by trading worker to provide real market data.

        Args:
            symbol: Trading symbol
            market_data: Current market data
        """
        try:
            if symbol in self.active_positions:
                self.active_positions[symbol]["current_market_data"] = market_data
                debug.debug(f"📈 Market data updated for {symbol}")
        except Exception as e:
            debug.error(f"Failed to update market data for {symbol}: {e}")

    async def handle_exit_signal(self, signal: ExitSignal) -> bool:
        """Handle an exit signal by closing the position"""
        try:
            symbol = signal.metadata.get("symbol")
            if not symbol or symbol not in self.active_positions:
                debug.warning(f"Exit signal for unknown position: {symbol}")
                return False

            # Log the exit
            debug.info(
                f"🚪 Position exit signal for {symbol}: {signal.reason.value} @ {signal.exit_price}"
            )

            # Record execution result for AI training before cleanup
            position = self.active_positions.get(symbol)
            if position and self.ai_data_collection_enabled:
                entry_price = position.get("entry_price", 0)
                position_size = position.get("size", 0)
                position_side = position.get("side", "LONG")

                # Use current market data if available, otherwise entry snapshot
                market_data = position.get(
                    "current_market_data", position.get("entry_market_data")
                )

                self.record_execution_result(
                    symbol=symbol,
                    entry_price=entry_price,
                    exit_price=signal.exit_price,
                    position_side=position_side,
                    position_size=position_size,
                    exit_reason=signal.reason.value,
                    market_data=market_data,
                )

            # Remove from active positions
            if symbol in self.active_positions:
                del self.active_positions[symbol]
            if symbol in self.position_levels:
                del self.position_levels[symbol]
            if symbol in self.trailing_stops:
                del self.trailing_stops[symbol]

            return True

        except Exception as e:
            debug.error(f"Exit signal handling failed: {e}")
            return False

    def get_position_info(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Get comprehensive position information"""
        try:
            position = self.active_positions.get(symbol)
            if not position:
                return None

            levels = self.position_levels.get(symbol)
            trailing_stop = self.trailing_stops.get(symbol)
            exit_signals = self.exit_signals.get(symbol, [])

            return {
                "position": position,
                "levels": levels,
                "trailing_stop": trailing_stop,
                "exit_signals": exit_signals,
                "signal_count": len(exit_signals),
            }

        except Exception as e:
            debug.error(f"Position info retrieval failed for {symbol}: {e}")
            return None

    def get_all_positions(self) -> Dict[str, Dict[str, Any]]:
        """Get all active positions with full information"""
        all_positions = {}
        # Iterate directly over dict instead of .keys() for better performance
        for symbol in self.active_positions:
            info = self.get_position_info(symbol)
            if info:
                all_positions[symbol] = info
        return all_positions

    def clear_position(self, symbol: str):
        """Clear all data for a position"""
        try:
            for data_dict in [
                self.active_positions,
                self.position_levels,
                self.trailing_stops,
                self.exit_signals,
            ]:
                data_dict.pop(symbol, None)
            debug.info(f"🧹 Position data cleared for {symbol}")
        except Exception as e:
            debug.error(f"Position cleanup failed for {symbol}: {e}")

    def get_risk_summary(self) -> Dict[str, Any]:
        """Get overall risk summary including AI training status"""
        try:
            total_positions = len(self.active_positions)
            total_exit_signals = sum(
                len(signals) for signals in self.exit_signals.values()
            )

            # Include AI training status
            ai_status = {
                "enabled": self.ai_data_collection_enabled,
                "manager_available": self.ai_manager is not None,
            }

            if self.ai_manager:
                ai_training_summary = self.ai_manager.get_training_summary()
                ai_status.update(ai_training_summary)

            return {
                "total_positions": total_positions,
                "total_exit_signals": total_exit_signals,
                "symbols_at_risk": list(self.active_positions.keys()),
                "timestamp": time.time(),
                "ai_training": ai_status,
            }

        except Exception as e:
            debug.error(f"Risk summary generation failed: {e}")
            return {"error": str(e)}
