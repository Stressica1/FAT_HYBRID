#!/usr/bin/env python3
"""
TP/SL/TSL Manager Module
Take Profit, Stop Loss, and Trailing Stop Loss management for institutional trading
"""

from typing import Optional, Dict, Any, List
from enum import Enum
from dataclasses import dataclass
import time

# UTF-8 encoding enforcement for cross-platform compatibility
import os
import sys

os.environ['PYTHONIOENCODING'] = 'utf-8'
os.environ['PYTHONUTF8'] = '1'

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

class ExitReason(Enum):
    """Reasons for position exit"""
    TAKE_PROFIT = "take_profit"
    STOP_LOSS = "stop_loss"
    TRAILING_STOP = "trailing_stop"
    MANUAL = "manual"
    LIQUIDATION = "liquidation"
    TIMEOUT = "timeout"

@dataclass
class TPSLLevels:
    """TP/SL levels for a position"""
    stop_loss: float
    take_profit_1: float
    take_profit_2: float
    take_profit_3: float
    trailing_stop_initial: float

@dataclass
class ExitSignal:
    """Signal to exit a position"""
    reason: ExitReason
    exit_price: Optional[float] = None
    exit_size: Optional[float] = None
    metadata: Optional[Dict[str, Any]] = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}

class TPSLTslManager:
    """
    Institutional-grade Take Profit, Stop Loss, and Trailing Stop Loss manager
    """

    def __init__(self,
                 max_drawdown_pct: float = 0.05,
                 trailing_stop_pct: float = 0.02,
                 take_profit_pct: float = 0.05,
                 stop_loss_pct: float = 0.03):

        self.max_drawdown_pct = max_drawdown_pct
        self.trailing_stop_pct = trailing_stop_pct
        self.take_profit_pct = take_profit_pct
        self.stop_loss_pct = stop_loss_pct

        # Position tracking
        self.positions: Dict[str, Dict[str, Any]] = {}
        self.trailing_stops: Dict[str, float] = {}
        self.position_levels: Dict[str, TPSLLevels] = {}

    def calculate_tp_sl_levels(self, symbol: str, direction: str, entry_price: float,
                              confidence_score: float, volatility_score: float, leverage: float) -> TPSLLevels:
        """
        Calculate optimal TP/SL levels based on confidence, volatility, and leverage

        Args:
            symbol: Trading symbol
            direction: 'long' or 'short'
            entry_price: Entry price
            confidence_score: Confidence score (0-1)
            volatility_score: Volatility score (0-1)
            leverage: Leverage multiplier

        Returns:
            TPSLLevels with calculated levels
        """
        # Dynamic stop loss based on confidence and volatility
        # Higher confidence = tighter stops, Higher volatility = wider stops
        base_sl_pct = self.stop_loss_pct
        confidence_multiplier = 0.5 + (confidence_score * 0.5)  # 0.5 to 1.0
        volatility_multiplier = 1.0 + (volatility_score * 0.5)   # 1.0 to 1.5

        stop_loss_pct = base_sl_pct * confidence_multiplier * volatility_multiplier / leverage

        # Dynamic take profit based on confidence and leverage
        # Higher confidence = higher targets, Higher leverage = lower targets (more conservative)
        base_tp_pct = self.take_profit_pct
        confidence_tp_multiplier = 1.0 + (confidence_score * 2.0)  # 1.0 to 3.0
        leverage_tp_multiplier = max(0.3, 1.0 / leverage)         # Higher leverage = lower TP targets

        take_profit_pct = base_tp_pct * confidence_tp_multiplier * leverage_tp_multiplier

        # Calculate actual price levels
        if direction == 'long':
            stop_loss = entry_price * (1 - stop_loss_pct)
            take_profit_1 = entry_price * (1 + take_profit_pct * 0.5)    # 50% of TP
            take_profit_2 = entry_price * (1 + take_profit_pct * 0.8)    # 80% of TP
            take_profit_3 = entry_price * (1 + take_profit_pct)          # Full TP
            trailing_stop_initial = entry_price * (1 + take_profit_pct * 0.3)  # Start trailing after 30% profit
        else:
            stop_loss = entry_price * (1 + stop_loss_pct)
            take_profit_1 = entry_price * (1 - take_profit_pct * 0.5)
            take_profit_2 = entry_price * (1 - take_profit_pct * 0.8)
            take_profit_3 = entry_price * (1 - take_profit_pct)
            trailing_stop_initial = entry_price * (1 - take_profit_pct * 0.3)

        return TPSLLevels(
            stop_loss=stop_loss,
            take_profit_1=take_profit_1,
            take_profit_2=take_profit_2,
            take_profit_3=take_profit_3,
            trailing_stop_initial=trailing_stop_initial
        )

    def add_position(self, symbol: str, quantity: float, tp_sl_levels: TPSLLevels) -> bool:
        """
        Add a position with calculated TP/SL levels

        Args:
            symbol: Trading symbol
            quantity: Position size
            tp_sl_levels: Pre-calculated TP/SL levels

        Returns:
            True if added successfully
        """
        try:
            # Determine direction from levels (if TP3 > entry, assume long)
            # This is a simplification - in practice you'd track direction separately
            direction = 'long' if tp_sl_levels.take_profit_3 > tp_sl_levels.stop_loss else 'short'
            entry_price = (tp_sl_levels.stop_loss + tp_sl_levels.take_profit_3) / 2  # Approximate

            self.positions[symbol] = {
                'entry_price': entry_price,
                'quantity': quantity,
                'direction': direction,
                'highest_price': entry_price if direction == 'long' else float('-inf'),
                'lowest_price': entry_price if direction == 'short' else float('inf'),
                'entry_time': time.time(),
                'current_trailing_stop': tp_sl_levels.trailing_stop_initial
            }

            self.position_levels[symbol] = tp_sl_levels
            self.trailing_stops[symbol] = tp_sl_levels.trailing_stop_initial

            return True
        except Exception:
            return False

    def add_position_old(self,
                    position_id: str,
                    entry_price: float,
                    quantity: float,
                    direction: str,
                    leverage: float = 1.0) -> None:
        """
        Add a position to track for TP/SL/TSL management (legacy method)

        Args:
            position_id: Unique position identifier
            entry_price: Entry price
            quantity: Position size
            direction: 'long' or 'short'
            leverage: Leverage multiplier
        """
        self.positions[position_id] = {
            'entry_price': entry_price,
            'quantity': quantity,
            'direction': direction,
            'leverage': leverage,
            'highest_price': entry_price if direction == 'long' else float('-inf'),
            'lowest_price': entry_price if direction == 'short' else float('inf'),
            'entry_time': time.time(),
            'trailing_stop_price': None
        }

        # Initialize trailing stop
        if direction == 'long':
            self.trailing_stops[position_id] = entry_price * (1 - self.trailing_stop_pct)
        else:
            self.trailing_stops[position_id] = entry_price * (1 + self.trailing_stop_pct)

    def update_position_price(self, symbol: str, current_price: float) -> List[ExitSignal]:
        """
        Update position with current price and check for exit signals

        Args:
            symbol: Trading symbol
            current_price: Current market price

        Returns:
            List of ExitSignals (empty if no exits needed)
        """
        if symbol not in self.positions:
            return []

        position = self.positions[symbol]
        direction = position['direction']

        # Update price extremes for trailing stop calculation
        if direction == 'long':
            position['highest_price'] = max(position['highest_price'], current_price)
            # Update trailing stop for long position - trail upward
            if current_price > position['entry_price']:  # Only trail if in profit
                potential_trailing_stop = current_price * (1 - self.trailing_stop_pct)
                if potential_trailing_stop > self.trailing_stops[symbol]:
                    self.trailing_stops[symbol] = potential_trailing_stop
                    position['current_trailing_stop'] = potential_trailing_stop
        else:
            position['lowest_price'] = min(position['lowest_price'], current_price)
            # Update trailing stop for short position - trail downward
            if current_price < position['entry_price']:  # Only trail if in profit
                potential_trailing_stop = current_price * (1 + self.trailing_stop_pct)
                if potential_trailing_stop < self.trailing_stops[symbol]:
                    self.trailing_stops[symbol] = potential_trailing_stop
                    position['current_trailing_stop'] = potential_trailing_stop

        # Check exit conditions
        exit_signals = self._check_exit_conditions_new(symbol, current_price)
        return exit_signals

    def update_position(self, position_id: str, current_price: float) -> ExitSignal:
        """
        Update position with current price and check for exit signals (legacy method)

        Args:
            position_id: Position identifier
            current_price: Current market price

        Returns:
            ExitSignal indicating whether to exit and why
        """
        if position_id not in self.positions:
            return ExitSignal(False, ExitReason.MANUAL)

        position = self.positions[position_id]

        # Update price extremes for trailing stop calculation
        if position['direction'] == 'long':
            position['highest_price'] = max(position['highest_price'], current_price)
            # Update trailing stop for long position
            potential_trailing_stop = position['highest_price'] * (1 - self.trailing_stop_pct)
            if potential_trailing_stop > self.trailing_stops[position_id]:
                self.trailing_stops[position_id] = potential_trailing_stop
        else:
            position['lowest_price'] = min(position['lowest_price'], current_price)
            # Update trailing stop for short position
            potential_trailing_stop = position['lowest_price'] * (1 + self.trailing_stop_pct)
            if potential_trailing_stop < self.trailing_stops[position_id]:
                self.trailing_stops[position_id] = potential_trailing_stop

        # Check exit conditions
        exit_signal = self._check_exit_conditions(position_id, current_price)
        return exit_signal

    def _check_exit_conditions_new(self, symbol: str, current_price: float) -> List[ExitSignal]:
        """Check if position should be exited based on TP/SL/TSL rules (new method)"""
        if symbol not in self.positions or symbol not in self.position_levels:
            return []

        position = self.positions[symbol]
        levels = self.position_levels[symbol]
        entry_price = position['entry_price']
        direction = position['direction']

        exit_signals = []

        # Calculate profit/loss percentage
        if direction == 'long':
            pnl_pct = (current_price - entry_price) / entry_price
        else:
            pnl_pct = (entry_price - current_price) / entry_price

        # Check take profit levels (partial exits)
        if direction == 'long':
            if current_price >= levels.take_profit_3:
                exit_signals.append(ExitSignal(
                    ExitReason.TAKE_PROFIT,
                    exit_price=current_price,
                    exit_size=position['quantity'],
                    metadata={'pnl_pct': pnl_pct, 'level': 3, 'target_price': levels.take_profit_3}
                ))
            elif current_price >= levels.take_profit_2:
                exit_signals.append(ExitSignal(
                    ExitReason.TAKE_PROFIT,
                    exit_price=current_price,
                    exit_size=position['quantity'] * 0.5,  # Partial exit
                    metadata={'pnl_pct': pnl_pct, 'level': 2, 'target_price': levels.take_profit_2}
                ))
            elif current_price >= levels.take_profit_1:
                exit_signals.append(ExitSignal(
                    ExitReason.TAKE_PROFIT,
                    exit_price=current_price,
                    exit_size=position['quantity'] * 0.3,  # Smaller partial exit
                    metadata={'pnl_pct': pnl_pct, 'level': 1, 'target_price': levels.take_profit_1}
                ))
        else:  # short
            if current_price <= levels.take_profit_3:
                exit_signals.append(ExitSignal(
                    ExitReason.TAKE_PROFIT,
                    exit_price=current_price,
                    exit_size=position['quantity'],
                    metadata={'pnl_pct': pnl_pct, 'level': 3, 'target_price': levels.take_profit_3}
                ))
            elif current_price <= levels.take_profit_2:
                exit_signals.append(ExitSignal(
                    ExitReason.TAKE_PROFIT,
                    exit_price=current_price,
                    exit_size=position['quantity'] * 0.5,
                    metadata={'pnl_pct': pnl_pct, 'level': 2, 'target_price': levels.take_profit_2}
                ))
            elif current_price <= levels.take_profit_1:
                exit_signals.append(ExitSignal(
                    ExitReason.TAKE_PROFIT,
                    exit_price=current_price,
                    exit_size=position['quantity'] * 0.3,
                    metadata={'pnl_pct': pnl_pct, 'level': 1, 'target_price': levels.take_profit_1}
                ))

        # Check stop loss
        if direction == 'long' and current_price <= levels.stop_loss:
            exit_signals.append(ExitSignal(
                ExitReason.STOP_LOSS,
                exit_price=current_price,
                exit_size=position['quantity'],
                metadata={'pnl_pct': pnl_pct, 'target_price': levels.stop_loss}
            ))
        elif direction == 'short' and current_price >= levels.stop_loss:
            exit_signals.append(ExitSignal(
                ExitReason.STOP_LOSS,
                exit_price=current_price,
                exit_size=position['quantity'],
                metadata={'pnl_pct': pnl_pct, 'target_price': levels.stop_loss}
            ))

        # Check trailing stop
        trailing_stop = self.trailing_stops[symbol]
        if direction == 'long' and current_price <= trailing_stop:
            exit_signals.append(ExitSignal(
                ExitReason.TRAILING_STOP,
                exit_price=current_price,
                exit_size=position['quantity'],
                metadata={'pnl_pct': pnl_pct, 'trailing_stop': trailing_stop}
            ))
        elif direction == 'short' and current_price >= trailing_stop:
            exit_signals.append(ExitSignal(
                ExitReason.TRAILING_STOP,
                exit_price=current_price,
                exit_size=position['quantity'],
                metadata={'pnl_pct': pnl_pct, 'trailing_stop': trailing_stop}
            ))

        # Check max drawdown
        if pnl_pct <= -self.max_drawdown_pct:
            exit_signals.append(ExitSignal(
                ExitReason.LIQUIDATION,
                exit_price=current_price,
                exit_size=position['quantity'],
                metadata={'pnl_pct': pnl_pct, 'max_drawdown': self.max_drawdown_pct}
            ))

        return exit_signals

    def _check_exit_conditions(self, position_id: str, current_price: float) -> ExitSignal:
        """Check if position should be exited based on TP/SL/TSL rules (legacy method)"""
        position = self.positions[position_id]
        entry_price = position['entry_price']
        direction = position['direction']

        # Calculate profit/loss percentage
        if direction == 'long':
            pnl_pct = (current_price - entry_price) / entry_price
            take_profit_price = entry_price * (1 + self.take_profit_pct)
            stop_loss_price = entry_price * (1 - self.stop_loss_pct)
        else:
            pnl_pct = (entry_price - current_price) / entry_price
            take_profit_price = entry_price * (1 - self.take_profit_pct)
            stop_loss_price = entry_price * (1 + self.stop_loss_pct)

        # Check take profit
        if direction == 'long' and current_price >= take_profit_price:
            exit_price = current_price
            exit_size = position['quantity']
            return ExitSignal(True, ExitReason.TAKE_PROFIT, exit_price, exit_size,
                            {'pnl_pct': pnl_pct, 'target_price': take_profit_price})
        elif direction == 'short' and current_price <= take_profit_price:
            exit_price = current_price
            exit_size = position['quantity']
            return ExitSignal(True, ExitReason.TAKE_PROFIT, exit_price, exit_size,
                            {'pnl_pct': pnl_pct, 'target_price': take_profit_price})

        # Check stop loss
        if direction == 'long' and current_price <= stop_loss_price:
            exit_price = current_price
            exit_size = position['quantity']
            return ExitSignal(True, ExitReason.STOP_LOSS, exit_price, exit_size,
                            {'pnl_pct': pnl_pct, 'target_price': stop_loss_price})
        elif direction == 'short' and current_price >= stop_loss_price:
            exit_price = current_price
            exit_size = position['quantity']
            return ExitSignal(True, ExitReason.STOP_LOSS, exit_price, exit_size,
                            {'pnl_pct': pnl_pct, 'target_price': stop_loss_price})

        # Check trailing stop
        trailing_stop = self.trailing_stops[position_id]
        if direction == 'long' and current_price <= trailing_stop:
            exit_price = current_price
            exit_size = position['quantity']
            return ExitSignal(True, ExitReason.TRAILING_STOP, exit_price, exit_size,
                            {'pnl_pct': pnl_pct, 'trailing_stop': trailing_stop})
        elif direction == 'short' and current_price >= trailing_stop:
            exit_price = current_price
            exit_size = position['quantity']
            return ExitSignal(True, ExitReason.TRAILING_STOP, exit_price, exit_size,
                            {'pnl_pct': pnl_pct, 'trailing_stop': trailing_stop})

        # Check max drawdown
        if pnl_pct <= -self.max_drawdown_pct:
            exit_price = current_price
            exit_size = position['quantity']
            return ExitSignal(True, ExitReason.LIQUIDATION, exit_price, exit_size,
                            {'pnl_pct': pnl_pct, 'max_drawdown': self.max_drawdown_pct})

        # No exit signal
        return ExitSignal(False, ExitReason.MANUAL)

    def remove_position(self, position_id: str) -> None:
        """Remove a position from tracking"""
        if position_id in self.positions:
            del self.positions[position_id]
        if position_id in self.trailing_stops:
            del self.trailing_stops[position_id]

    def get_position_status(self, position_id: str) -> Optional[Dict[str, Any]]:
        """Get current status of a position"""
        return self.positions.get(position_id)

    def get_all_positions(self) -> Dict[str, Dict[str, Any]]:
        """Get all tracked positions"""
        return self.positions.copy()

    def update_settings(self,
                       max_drawdown_pct: Optional[float] = None,
                       trailing_stop_pct: Optional[float] = None,
                       take_profit_pct: Optional[float] = None,
                       stop_loss_pct: Optional[float] = None) -> None:
        """Update risk management settings"""
        if max_drawdown_pct is not None:
            self.max_drawdown_pct = max_drawdown_pct
        if trailing_stop_pct is not None:
            self.trailing_stop_pct = trailing_stop_pct
        if take_profit_pct is not None:
            self.take_profit_pct = take_profit_pct
        if stop_loss_pct is not None:
            self.stop_loss_pct = stop_loss_pct
